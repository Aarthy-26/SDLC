"""
User Story     : 104898 - Fix - Critical Issue - After Logout the Token should expire
Version        : 104898 (CODE/Code_Output_New/104898/token_logout_service.py)
File           : token_logout_service.py - Standalone backend reference implementation for token revocation on logout
Requirements Covered :
  - R1 [WI] Invalidate or revoke the authentication token when a user logs out -> AuthService.logout, TokenStore.revoke_session
  - R2 [WI] Reject subsequent API requests made using the logged-out token -> TokenStore.validate_access_token, AuthService.access_protected_resource
  - R3 [WI] Prevent access to protected pages/APIs using expired or invalidated token -> TokenStore.validate_access_token, AuthService.access_protected_resource
  - R4 [WI] Allow user to log in again and receive a new authentication token -> AuthService.login
  - AC1 [WI] Logged-out token can no longer access protected resources -> AuthService.logout
  - AC2 [WI] Subsequent API requests using logged-out token are rejected -> AuthService.access_protected_resource
  - AC3 [WI] Direct API requests/browser navigation using invalid token are blocked -> AuthService.access_protected_resource
  - AC4 [WI] Re-login issues a new valid token -> AuthService.login
Where To Put This File : Place in the backend authentication/service layer of the target project because it contains the logout revocation logic and protected-resource token validation flow.
Before You Run :
  1. Use Python 3.10 or newer.
  2. No package installation is needed because this file uses only the Python standard library.
  3. Optional environment variables: AUTH_ACCESS_TOKEN_TTL_SECONDS, AUTH_REFRESH_TOKEN_TTL_SECONDS.
  4. No SQL is required for this standalone reference implementation.
  5. For real project integration, replace the in-memory TokenStore with the repository/service used by the backend auth module.
How To Run     : python token_logout_service.py
Expected Result: The script demonstrates successful login, successful access before logout, denied access after logout with the same token, and successful re-login with fresh tokens.
Next Steps     :
  1. Wire AuthService.logout into the real logout API endpoint.
  2. Call TokenStore.validate_access_token from authentication middleware/filter/interceptor on every protected API request.
  3. Replace demo credential validation and in-memory storage with the application's production auth and persistence layers.
  4. If JWTs are used in the target system, store token identifiers or session IDs and validate them server-side after logout.
Assumptions    :
  - ASSUMPTION: not found in repo because the Azure DevOps repository could not be read with the provided PAT.
  - ASSUMPTION: Both access and refresh tokens should be revoked at logout to fully terminate the session.
  - ASSUMPTION: This file is a standalone reference implementation because no readable repo inventory was available.
  - ASSUMPTION: The work item is backend-focused, based on the latest work item comments.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional


# -----------------------------------------------------------------------------
# Step 1: define clear, typed exception classes for auth-related failures.
# These make it easy for API layers to translate backend errors into HTTP codes.
# -----------------------------------------------------------------------------


class AuthenticationError(Exception):
    """
    Raised when login credentials are invalid.

    Why this exists:
        Supports R4/AC4 by clearly separating failed authentication from token
        lifecycle problems.

    Inputs:
        A message describing the auth failure.

    Output:
        Exception propagated to the caller.
    """


class AuthorizationError(Exception):
    """
    Raised when a token is missing, expired, revoked, or otherwise unusable.

    Why this exists:
        Supports R2, R3, AC2 and AC3 by enforcing rejection of invalid or
        logged-out tokens.

    Inputs:
        A message describing the authorization failure.

    Output:
        Exception propagated to the caller.
    """


# -----------------------------------------------------------------------------
# Step 2: create data models to represent token state and login responses.
# Keeping these explicit improves traceability from requirement to code.
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class LoginResponse:
    """
    Carries the tokens returned after a successful login.

    Why this exists:
        Supports R4/AC4 by returning a fresh access token and refresh token.

    Inputs:
        access_token: New token for protected-resource access.
        refresh_token: New token that would normally be used to refresh access.
        expires_at_utc: Expiration timestamp for the access token.

    Output:
        Immutable response object for callers or API serializers.
    """

    access_token: str
    refresh_token: str
    expires_at_utc: datetime


@dataclass
class TokenRecord:
    """
    Stores server-side state for an issued token.

    Why this exists:
        Supports R1, R2 and R3 because token revocation only works reliably when
        the backend can check whether a token is active, revoked, and unexpired.

    Inputs:
        token_hash: Hash of the raw token to avoid storing tokens in plain text.
        user_id: Application user identifier associated with the token.
        session_id: Shared session identifier that links access and refresh tokens.
        token_type: Either 'access' or 'refresh'.
        issued_at_utc: Time the token was created.
        expires_at_utc: Time the token expires.
        revoked: Whether logout has invalidated this token.

    Output:
        Mutable token state used by TokenStore.
    """

    token_hash: str
    user_id: str
    session_id: str
    token_type: str
    issued_at_utc: datetime
    expires_at_utc: datetime
    revoked: bool = False


# -----------------------------------------------------------------------------
# Step 3: implement a small token registry. In production, replace this with the
# application's persistent session store, token table, cache, or auth service.
# -----------------------------------------------------------------------------


class TokenStore:
    """
    Manages issued tokens, validation, and logout-driven session revocation.

    Why this exists:
        Implements R1, R2, R3, AC1, AC2 and AC3 by tracking token status and
        rejecting any revoked or expired token after logout.

    Inputs:
        access_ttl_seconds: Lifetime for access tokens.
        refresh_ttl_seconds: Lifetime for refresh tokens.

    Output:
        A reusable service object for token issuance and validation.

    Errors Raised:
        AuthorizationError when a token is unknown, expired, or revoked.
    """

    def __init__(self, access_ttl_seconds: int, refresh_ttl_seconds: int) -> None:
        self._access_ttl = timedelta(seconds=access_ttl_seconds)
        self._refresh_ttl = timedelta(seconds=refresh_ttl_seconds)
        self._tokens_by_hash: Dict[str, TokenRecord] = {}

    def issue_session_tokens(self, user_id: str) -> LoginResponse:
        """
        Creates a new access/refresh token pair for a login session.

        Why this exists:
            Implements R4/AC4 by issuing fresh tokens after successful login.

        Inputs:
            user_id: Authenticated user identifier.

        Output:
            LoginResponse with the newly issued token pair.
        """

        # AC4: successful re-login must provide a fresh new token pair.
        session_id = secrets.token_urlsafe(18)
        access_token = secrets.token_urlsafe(32)
        refresh_token = secrets.token_urlsafe(40)
        now_utc = _utc_now()
        access_expiry = now_utc + self._access_ttl
        refresh_expiry = now_utc + self._refresh_ttl

        # Store hashed versions so this sample also models a safer server-side
        # approach for token persistence.
        self._tokens_by_hash[_hash_token(access_token)] = TokenRecord(
            token_hash=_hash_token(access_token),
            user_id=user_id,
            session_id=session_id,
            token_type="access",
            issued_at_utc=now_utc,
            expires_at_utc=access_expiry,
        )
        self._tokens_by_hash[_hash_token(refresh_token)] = TokenRecord(
            token_hash=_hash_token(refresh_token),
            user_id=user_id,
            session_id=session_id,
            token_type="refresh",
            issued_at_utc=now_utc,
            expires_at_utc=refresh_expiry,
        )

        return LoginResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at_utc=access_expiry,
        )

    def validate_access_token(self, access_token: str) -> TokenRecord:
        """
        Verifies that an access token exists, is not expired, and is not revoked.

        Why this exists:
            Implements R2, R3, AC2 and AC3 by forcing the backend to reject
            tokens that were logged out or naturally expired.

        Inputs:
            access_token: Raw access token presented by the client.

        Output:
            TokenRecord for the validated access token.

        Errors Raised:
            AuthorizationError if the token is missing, expired, revoked, or not
            an access token.
        """

        # AC2/AC3: every protected request must fail if the token was logged out.
        record = self._get_required_record(access_token)
        if record.token_type != "access":
            raise AuthorizationError("The provided token is not an access token.")
        self._ensure_active(record)
        return record

    def revoke_session(self, token_value: str) -> None:
        """
        Revokes the entire session associated with a token.

        Why this exists:
            Implements R1/AC1 by ensuring logout invalidates the issued auth
            tokens, not just the current request context.

        Inputs:
            token_value: Either an access token or refresh token from the session.

        Output:
            None. Matching tokens are marked as revoked.

        Errors Raised:
            AuthorizationError if the supplied token does not map to a known
            session.
        """

        # R1/AC1: logout must invalidate the token so it cannot be used again.
        record = self._get_required_record(token_value)
        session_id = record.session_id

        # Revoke both access and refresh tokens tied to the same session so the
        # session is fully terminated server-side.
        for stored_record in self._tokens_by_hash.values():
            if stored_record.session_id == session_id:
                stored_record.revoked = True

    def _get_required_record(self, token_value: str) -> TokenRecord:
        """
        Resolves a raw token string into a stored token record.

        Why this exists:
            Centralizes token lookup and consistent failure behavior.

        Inputs:
            token_value: Raw token from the caller.

        Output:
            TokenRecord if found.

        Errors Raised:
            AuthorizationError if token is blank or unknown.
        """

        if not token_value or not token_value.strip():
            raise AuthorizationError("A token must be provided.")

        token_hash = _hash_token(token_value)
        record = self._tokens_by_hash.get(token_hash)
        if record is None:
            raise AuthorizationError("Token is invalid or no longer recognized.")
        return record

    def _ensure_active(self, record: TokenRecord) -> None:
        """
        Checks whether a token record is still usable.

        Why this exists:
            Enforces the backend rule that revoked or expired tokens cannot access
            protected resources after logout.

        Inputs:
            record: TokenRecord to validate.

        Output:
            None if the token is active.

        Errors Raised:
            AuthorizationError if token is revoked or expired.
        """

        # AC1/AC2/AC3: revoked tokens must be denied after logout.
        if record.revoked:
            raise AuthorizationError("Token has been revoked. Please log in again.")

        # R3: naturally expired tokens must also be blocked from protected APIs.
        if record.expires_at_utc <= _utc_now():
            raise AuthorizationError("Token has expired. Please log in again.")


# -----------------------------------------------------------------------------
# Step 4: implement the auth service that a controller or API endpoint would use.
# This keeps endpoint logic thin and business logic centralized.
# -----------------------------------------------------------------------------


class AuthService:
    """
    High-level authentication service for login, logout, and protected access.

    Why this exists:
        Consolidates the core backend behavior required by the work item.
        It directly implements R1 through R4 and AC1 through AC4.

    Inputs:
        token_store: Backend token registry or persistence abstraction.
        user_credentials: Demo credential store for validating logins.

    Output:
        Service object that can be wired into API handlers.

    Errors Raised:
        AuthenticationError for invalid credentials.
        AuthorizationError for invalid or revoked tokens.
    """

    def __init__(self, token_store: TokenStore, user_credentials: Dict[str, str]) -> None:
        self._token_store = token_store
        self._user_credentials = user_credentials

    def login(self, username: str, password: str) -> LoginResponse:
        """
        Authenticates a user and issues a new token pair.

        Why this exists:
            Implements R4/AC4 by allowing a user to log in again and receive new
            valid tokens after logout.

        Inputs:
            username: User login name.
            password: User password.

        Output:
            LoginResponse containing new access and refresh tokens.

        Errors Raised:
            AuthenticationError if credentials are invalid.
        """

        # AC4: the user must be able to authenticate again after logout.
        stored_password = self._user_credentials.get(username)
        if stored_password is None:
            raise AuthenticationError("Unknown username.")

        # Use constant-time comparison as a good server-side practice.
        if not hmac.compare_digest(stored_password, password):
            raise AuthenticationError("Invalid password.")

        return self._token_store.issue_session_tokens(user_id=username)

    def logout(self, token_value: str) -> str:
        """
        Logs out a user by revoking the full session represented by a token.

        Why this exists:
            Implements R1/AC1 by ensuring the backend invalidates the token once
            logout is requested.

        Inputs:
            token_value: Access token or refresh token associated with the session.

        Output:
            Human-readable confirmation message.

        Errors Raised:
            AuthorizationError if the token is missing or unknown.
        """

        # R1/AC1: backend-driven revocation is the core behavior in this story.
        self._token_store.revoke_session(token_value)
        return "Logout successful. Session tokens have been revoked."

    def access_protected_resource(self, access_token: str) -> str:
        """
        Simulates access to a protected backend resource.

        Why this exists:
            Implements R2, R3, AC2 and AC3 by proving invalid or revoked tokens
            are rejected for protected operations.

        Inputs:
            access_token: Token presented by the caller.

        Output:
            Demo protected-resource message when authorization succeeds.

        Errors Raised:
            AuthorizationError if the token is invalid, revoked, or expired.
        """

        # AC2/AC3: every protected request must validate the token server-side.
        record = self._token_store.validate_access_token(access_token)
        return (
            f"Protected resource access granted for user '{record.user_id}' "
            f"with session '{record.session_id}'."
        )


# -----------------------------------------------------------------------------
# Step 5: helper functions keep utility behavior isolated and easy to replace.
# -----------------------------------------------------------------------------


def _hash_token(token_value: str) -> str:
    """
    Produces a SHA-256 hash for server-side token storage.

    Why this exists:
        Avoids storing raw token values in the in-memory registry, which models
        a safer backend pattern.

    Inputs:
        token_value: Raw token string.

    Output:
        Stable hexadecimal hash string.
    """

    return hashlib.sha256(token_value.encode("utf-8")).hexdigest()


def _utc_now() -> datetime:
    """
    Returns the current UTC timestamp.

    Why this exists:
        Provides a single place to source current time for expiry checks.

    Inputs:
        None.

    Output:
        Timezone-aware UTC datetime.
    """

    return datetime.now(timezone.utc)


def _read_ttl_seconds(env_name: str, default_value: int) -> int:
    """
    Reads a positive integer TTL from an environment variable.

    Why this exists:
        Keeps runtime configuration outside code, which is required for safe
        environment-specific configuration.

    Inputs:
        env_name: Environment variable name to read.
        default_value: Fallback value when variable is unset.

    Output:
        Positive integer TTL in seconds.

    Errors Raised:
        ValueError if the environment variable is not a positive integer.
    """

    raw_value = os.getenv(env_name)
    if raw_value is None or raw_value.strip() == "":
        return default_value

    parsed_value = int(raw_value)
    if parsed_value <= 0:
        raise ValueError(f"{env_name} must be a positive integer.")
    return parsed_value


# -----------------------------------------------------------------------------
# Step 6: standalone walkthrough. This is intentionally verbose so a reviewer or
# integrator can see the requirement behavior end to end without extra tooling.
# -----------------------------------------------------------------------------


def run_demo() -> None:
    """
    Demonstrates login, protected access, logout revocation, rejection, and re-login.

    Why this exists:
        Gives a deterministic walkthrough for R1-R4 and AC1-AC4 in a standalone
        script, which is useful when no runnable repo context was available.

    Inputs:
        None.

    Output:
        Prints the end-to-end flow to standard output.

    Errors Raised:
        Propagates configuration errors if TTL environment variables are invalid.
    """

    # Configure token lifetimes from environment to avoid hardcoded deployment
    # settings while still giving sensible demo defaults.
    access_ttl_seconds = _read_ttl_seconds("AUTH_ACCESS_TOKEN_TTL_SECONDS", 900)
    refresh_ttl_seconds = _read_ttl_seconds("AUTH_REFRESH_TOKEN_TTL_SECONDS", 3600)

    # Demo user store uses obviously fake credentials only, never real data.
    auth_service = AuthService(
        token_store=TokenStore(
            access_ttl_seconds=access_ttl_seconds,
            refresh_ttl_seconds=refresh_ttl_seconds,
        ),
        user_credentials={
            "demo.user@example.test": "Password@123",
        },
    )

    print("---- Step 1: log in and receive fresh tokens ----")
    first_login = auth_service.login("demo.user@example.test", "Password@123")
    print(f"Access token issued: {first_login.access_token[:18]}...")
    print(f"Refresh token issued: {first_login.refresh_token[:18]}...")
    print(f"Access token expires at: {first_login.expires_at_utc.isoformat()}")

    print("\n---- Step 2: use the access token before logout ----")
    protected_message_before_logout = auth_service.access_protected_resource(
        first_login.access_token
    )
    print(protected_message_before_logout)

    print("\n---- Step 3: log out and revoke the session ----")
    logout_message = auth_service.logout(first_login.access_token)
    print(logout_message)

    print("\n---- Step 4: verify the same token is rejected after logout ----")
    try:
        auth_service.access_protected_resource(first_login.access_token)
    except AuthorizationError as exc:
        # AC2/AC3: this is the required backend rejection behavior.
        print(f"Access denied after logout as expected: {exc}")

    print("\n---- Step 5: log in again and receive a brand-new token pair ----")
    second_login = auth_service.login("demo.user@example.test", "Password@123")
    print(f"New access token issued: {second_login.access_token[:18]}...")
    print(f"New refresh token issued: {second_login.refresh_token[:18]}...")

    print("\n---- Step 6: verify the new token works ----")
    protected_message_after_relogin = auth_service.access_protected_resource(
        second_login.access_token
    )
    print(protected_message_after_relogin)


if __name__ == "__main__":
    run_demo()

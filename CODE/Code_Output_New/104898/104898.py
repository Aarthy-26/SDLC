# User Story : 104898 - Fix - Critical Issue - After Logout the Token should expire
# Version : 104898 (CODE/Code_Output_New/104898/104898.py)
# File : 104898.py - Standalone token revocation service and demo API implementing logout token invalidation
# Requirements Covered :
#   - R1 [WI] Invalidate authentication/refresh token on logout -> TokenRevocationService.logout, AuthSessionManager.logout
#   - R2 [WI] Reject subsequent API requests made using logged-out token -> AuthSessionManager.authenticate_request
#   - R3 [WI] Prevent access to protected pages/APIs after logout even by browser navigation or direct API requests -> DemoApi.get_protected_resource
#   - R4 [WI] Allow user to log in again and receive a new token -> AuthSessionManager.login
#   - AC1 [WI] Logged-out token can no longer be used -> TokenRevocationService.is_token_active
#   - AC2 [WI] Backend rejects invalidated token -> AuthSessionManager.authenticate_request
#   - AC3 [WI] Protected resources remain inaccessible after logout -> DemoApi.get_protected_resource
#   - AC4 [WI] Re-login returns a fresh valid token -> AuthSessionManager.login
# Where To Put This File : CODE/Code_Output_New/104898 inside the SDLC output repository as a standalone Python implementation because the Azure DevOps repo could not be read.
# Before You Run :
#   1. Use Python 3.10 or higher.
#   2. No package installation is required; this file uses only the Python standard library.
#   3. Optional environment variable TOKEN_TTL_SECONDS can be set to control token lifetime for the demo.
#   4. No SQL setup is required because this standalone implementation uses in-memory storage.
# How To Run : python CODE/Code_Output_New/104898/104898.py
# Expected Result: The script prints a walkthrough showing login success, protected resource access, logout token revocation, rejection of the old token, and successful re-login with a new token.
# Next Steps : Wire the TokenRevocationService and AuthSessionManager patterns into the backend auth/logout endpoints, replace the in-memory stores with the application's persistence layer, and register the token validation check in every protected API filter/middleware.
# Assumptions :
#   - ASSUMPTION: backend repository could not be read due to Azure DevOps authentication failure, so this is a standalone Python solution.
#   - ASSUMPTION: token invalidation applies to bearer access tokens and tracked refresh/session tokens at the backend boundary.
#   - ASSUMPTION: in-memory stores are acceptable for demonstration only and should be replaced with persistent shared storage in production.

"""Standalone guided implementation for logout-driven token invalidation.

This file demonstrates the server-side rules required by the user story:
1. A user can log in and receive a token.
2. Protected APIs accept only active, non-revoked, non-expired tokens.
3. Logout revokes the current token immediately.
4. Any later use of that token is rejected.
5. The same user can log in again and receive a fresh token.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import time
from dataclasses import dataclass
from typing import Dict, Optional


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UserAccount:
    """Represents a demo user account.

    Why it exists:
        Supports R4/AC4 by providing a user identity that can log in again.

    Inputs:
        username: Login identifier.
        password_hash: Hashed password for validation.
        display_name: Friendly name returned by the protected resource.

    Output:
        Immutable user account record.

    Errors raised:
        None directly; validation occurs in AuthSessionManager.
    """

    username: str
    password_hash: str
    display_name: str


@dataclass
class TokenRecord:
    """Represents one issued authentication token.

    Why it exists:
        Supports R1/R2/R3 by tracking issue time, expiry and revocation state.

    Inputs:
        token: Raw bearer token value.
        username: Owning user.
        issued_at_epoch: Issue time in epoch seconds.
        expires_at_epoch: Expiry time in epoch seconds.
        revoked: Whether logout has invalidated the token.
        revoked_reason: Human-readable revocation reason.

    Output:
        Mutable token record used by the revocation service.

    Errors raised:
        None directly.
    """

    token: str
    username: str
    issued_at_epoch: int
    expires_at_epoch: int
    revoked: bool = False
    revoked_reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Core services
# ---------------------------------------------------------------------------


class TokenRevocationService:
    """Issues, revokes and validates tokens.

    Why it exists:
        Implements R1, R2, R3 and AC1-AC3 by centralizing token lifecycle rules.

    Inputs:
        ttl_seconds: Lifetime for newly issued tokens.

    Output:
        Service object with in-memory token tracking.

    Errors raised:
        ValueError when token input is missing or invalid.
    """

    def __init__(self, ttl_seconds: int) -> None:
        # R1 support: keep all issued tokens in a backend-controlled store.
        self._ttl_seconds = ttl_seconds
        self._tokens: Dict[str, TokenRecord] = {}

    def issue_token(self, username: str) -> TokenRecord:
        """Creates a fresh token for a successful login.

        Why it exists:
            Implements R4/AC4 so the user receives a new valid token after login.

        Inputs:
            username: Authenticated user name.

        Output:
            TokenRecord for the newly issued token.

        Errors raised:
            ValueError if username is blank.
        """
        if not username or not username.strip():
            raise ValueError("Username is required to issue a token.")

        # AC4: every login returns a new random token rather than reusing a revoked one.
        issued_at = int(time.time())
        token_value = secrets.token_urlsafe(32)
        record = TokenRecord(
            token=token_value,
            username=username.strip(),
            issued_at_epoch=issued_at,
            expires_at_epoch=issued_at + self._ttl_seconds,
        )
        self._tokens[token_value] = record
        return record

    def revoke_token(self, token: str, reason: str = "logout") -> None:
        """Marks a token as revoked so it cannot be used again.

        Why it exists:
            Implements R1/AC1 by invalidating the token during logout.

        Inputs:
            token: Bearer token to revoke.
            reason: Reason stored for diagnostics.

        Output:
            None.

        Errors raised:
            ValueError if the token is blank.
        """
        if not token or not token.strip():
            raise ValueError("Token is required for revocation.")

        # R1: backend-controlled invalidation happens immediately at logout.
        record = self._tokens.get(token)
        if record is not None:
            record.revoked = True
            record.revoked_reason = reason

    def is_token_active(self, token: str) -> bool:
        """Checks whether a token is present, unrevoked and unexpired.

        Why it exists:
            Implements AC1/AC2/AC3 for all protected API access checks.

        Inputs:
            token: Bearer token supplied by a caller.

        Output:
            True when the token can still access protected resources; otherwise False.

        Errors raised:
            None; invalid tokens simply return False.
        """
        if not token or not token.strip():
            return False

        record = self._tokens.get(token)
        if record is None:
            # AC2: unknown tokens are rejected by the backend.
            return False

        # AC1: a logged-out token must no longer be accepted.
        if record.revoked:
            return False

        # Standard auth safety: expired tokens are also inactive.
        if int(time.time()) >= record.expires_at_epoch:
            return False

        return True

    def get_username_for_active_token(self, token: str) -> Optional[str]:
        """Returns the username only for an active token.

        Why it exists:
            Supports R2/R3 by gating protected resource access on active token status.

        Inputs:
            token: Bearer token supplied by the caller.

        Output:
            Username when active; otherwise None.

        Errors raised:
            None.
        """
        if not self.is_token_active(token):
            return None
        record = self._tokens[token]
        return record.username


class AuthSessionManager:
    """Handles login, logout and protected request authentication.

    Why it exists:
        Implements the end-to-end session rules for R1-R4 and AC1-AC4.

    Inputs:
        user_store: Backend user data keyed by username.
        token_service: TokenRevocationService instance.

    Output:
        AuthSessionManager service object.

    Errors raised:
        PermissionError for failed authentication or unauthorized access.
        ValueError for invalid inputs.
    """

    def __init__(self, user_store: Dict[str, UserAccount], token_service: TokenRevocationService) -> None:
        self._user_store = user_store
        self._token_service = token_service

    def login(self, username: str, password: str) -> str:
        """Authenticates a user and issues a new token.

        Why it exists:
            Implements R4/AC4 so the user can log in again after logout.

        Inputs:
            username: User login name.
            password: Plain text password for verification in this demo.

        Output:
            Newly issued bearer token string.

        Errors raised:
            ValueError for blank input.
            PermissionError when credentials are invalid.
        """
        if not username or not username.strip():
            raise ValueError("Username is required.")
        if not password:
            raise ValueError("Password is required.")

        # R4: validate credentials before issuing a fresh token.
        account = self._user_store.get(username.strip())
        if account is None or account.password_hash != _hash_password(password):
            raise PermissionError("Invalid credentials.")

        issued = self._token_service.issue_token(account.username)
        return issued.token

    def logout(self, token: str) -> None:
        """Logs out the current session by revoking its token.

        Why it exists:
            Implements R1/AC1 by ensuring the logout operation invalidates the backend token.

        Inputs:
            token: Current bearer token.

        Output:
            None.

        Errors raised:
            ValueError for blank token.
        """
        # R1: logout is implemented as immediate token revocation.
        self._token_service.revoke_token(token=token, reason="logout")

    def authenticate_request(self, token: str) -> UserAccount:
        """Authenticates a protected API request using the supplied token.

        Why it exists:
            Implements R2/R3/AC2/AC3 by rejecting logged-out or invalid tokens.

        Inputs:
            token: Bearer token from the request.

        Output:
            UserAccount for the authenticated caller.

        Errors raised:
            PermissionError when the token is invalid, revoked or expired.
        """
        username = self._token_service.get_username_for_active_token(token)
        if username is None:
            # AC2/AC3: backend must reject requests made with logged-out tokens.
            raise PermissionError("Unauthorized: token is invalid, expired, or revoked.")

        return self._user_store[username]


class DemoApi:
    """Minimal demo API wrapper for protected resource access.

    Why it exists:
        Shows how a backend endpoint should enforce token revocation for R2/R3.

    Inputs:
        auth_manager: AuthSessionManager used for request authentication.

    Output:
        API facade object.

    Errors raised:
        PermissionError when access is denied.
    """

    def __init__(self, auth_manager: AuthSessionManager) -> None:
        self._auth_manager = auth_manager

    def get_protected_resource(self, token: str) -> str:
        """Returns a protected payload only for an active session.

        Why it exists:
            Implements R3/AC3 by denying direct API access after logout.

        Inputs:
            token: Bearer token presented by the caller.

        Output:
            Demo protected payload string.

        Errors raised:
            PermissionError if the token is not active.
        """
        # R3: browser navigation or direct API use still goes through backend token validation.
        account = self._auth_manager.authenticate_request(token)
        return f"Protected resource visible to {account.display_name} ({account.username})."


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------


# Support for R4: demo credential hashing without external dependencies.
def _hash_password(password: str) -> str:
    """Hashes a password for demo validation.

    Why it exists:
        Supports R4 by enabling credential comparison in a standalone script.

    Inputs:
        password: Plain text password.

    Output:
        Deterministic SHA-256 hash string.

    Errors raised:
        None.
    """
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _build_demo_user_store() -> Dict[str, UserAccount]:
    """Creates a small in-memory user store for demonstration.

    Why it exists:
        Provides data needed to execute the login/logout flow for R4.

    Inputs:
        None.

    Output:
        Dictionary keyed by username.

    Errors raised:
        None.
    """
    return {
        "ava.user@example.test": UserAccount(
            username="ava.user@example.test",
            password_hash=_hash_password("Password@123"),
            display_name="AAVA Demo User",
        )
    }


# ---------------------------------------------------------------------------
# Demo runner
# ---------------------------------------------------------------------------


def main() -> None:
    """Runs a guided demonstration of the logout token-expiry requirement.

    Why it exists:
        Shows the full story behavior for R1-R4 and AC1-AC4 in one executable script.

    Inputs:
        Reads optional TOKEN_TTL_SECONDS environment variable.

    Output:
        Prints the step-by-step result to stdout.

    Errors raised:
        PermissionError for intentional auth rejections in the demo, handled locally.
        ValueError for invalid configuration values.
    """
    # ---- Step 1: initialize backend services ----
    ttl_seconds = int(os.getenv("TOKEN_TTL_SECONDS", "1800"))
    user_store = _build_demo_user_store()
    token_service = TokenRevocationService(ttl_seconds=ttl_seconds)
    auth_manager = AuthSessionManager(user_store=user_store, token_service=token_service)
    demo_api = DemoApi(auth_manager=auth_manager)

    username = "ava.user@example.test"
    password = "Password@123"

    print("Step 1 - Login with valid credentials")
    token = auth_manager.login(username=username, password=password)
    print(f"  Login succeeded. New token issued: {token[:18]}...")

    # ---- Step 2: access a protected resource before logout ----
    print("Step 2 - Call protected API before logout")
    protected_response = demo_api.get_protected_resource(token)
    print(f"  Access granted: {protected_response}")

    # ---- Step 3: logout and revoke the token ----
    print("Step 3 - Logout and revoke the current token")
    auth_manager.logout(token)
    print("  Logout succeeded. Token has been revoked by the backend.")

    # ---- Step 4: prove the old token is rejected ----
    print("Step 4 - Retry protected API with the logged-out token")
    try:
        demo_api.get_protected_resource(token)
    except PermissionError as error:
        print(f"  Access rejected as expected: {error}")

    # ---- Step 5: log in again and receive a fresh token ----
    print("Step 5 - Login again after logout")
    new_token = auth_manager.login(username=username, password=password)
    print(f"  Re-login succeeded. Fresh token issued: {new_token[:18]}...")

    print("Step 6 - Call protected API with the new token")
    protected_response = demo_api.get_protected_resource(new_token)
    print(f"  Access granted with new token: {protected_response}")

    print("\nExpected story behavior confirmed in the demo flow.")


if __name__ == "__main__":
    main()

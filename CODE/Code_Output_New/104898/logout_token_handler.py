"""
User Story     : 104898 - Fix - Critical Issue - After Logout the Token should expire
Version        : 104898   (CODE/Code_Output_New/104898/logout_token_handler.py)
File           : logout_token_handler.py - Standalone logout token invalidation utility with token store and protected-resource checks
Requirements Covered :
  - R1 [WI] Invalidate or revoke the authentication/refresh token when a user logs out -> TokenStore.revoke_token, AuthService.logout
  - R2 [WI] Reject subsequent API requests using a logged-out token -> AuthService.validate_access
  - R3 [WI] Prevent access to protected pages or APIs using invalidated token through browser navigation or direct API requests -> ProtectedResourceGuard.assert_authorized
  - R4 [WI-COMMENT] Backend support to delete refresh token from auth services -> TokenStore.revoke_refresh_token, AuthService.logout
  - AC1 [WI] User logout invalidates token -> AuthService.logout
  - AC2 [WI] Subsequent API requests with logged-out token are rejected -> AuthService.validate_access
  - AC3 [WI] Protected pages/APIs are inaccessible with invalidated token -> ProtectedResourceGuard.assert_authorized
  - AC4 [WI] User can log in again and receive a new token -> AuthService.login
Where To Put This File : Place inside the new output folder CODE/Code_Output_New/104898/ as the main runnable Python implementation because the repo could not be read and this story can be satisfied with a focused standalone backend logic module.
Before You Run :
  1. Use Python 3.10 or later.
  2. No external package installation is required; this file uses only the Python standard library.
  3. Optionally set AUTH_TOKEN_TTL_SECONDS to control issued token lifetime in seconds.
  4. No SQL setup is required for this standalone implementation.
  5. Integrate AuthService.logout and AuthService.validate_access into the real backend logout and authorization flow.
How To Run     : python logout_token_handler.py
Expected Result: The script demonstrates a user login, protected access success, logout, rejection of the same token, and a fresh login that returns a new valid token.
Next Steps     : Wire the TokenStore methods to the production persistence layer, call logout from the backend logout endpoint, and invoke validate_access from protected API middleware or authorization filters.
Assumptions    :
  - ASSUMPTION: not found in repo. The Azure DevOps repo could not be read due to authentication failure, so this is a standalone Python implementation.
  - ASSUMPTION: Tokens can be represented as opaque UUID strings for demonstration.
  - ASSUMPTION: Both access and refresh tokens must be revoked during logout to satisfy the story and backend support comment.
"""

from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass
from typing import Dict, Optional


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class AuthenticationError(Exception):
    """Raised when credentials are invalid or a token is not allowed."""


class AuthorizationError(Exception):
    """Raised when a protected resource is requested with an invalid token."""


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TokenPair:
    """
    Represents the issued access and refresh tokens.

    Why it exists:
        Supports R1 and AC4 by returning both tokens to the caller on login.

    Inputs:
        access_token: Token used for protected resource validation.
        refresh_token: Token that would be used to renew access.
        expires_at_epoch: Expiration time for the access token.

    Output:
        Immutable token bundle.

    Errors raised:
        None directly.
    """

    access_token: str
    refresh_token: str
    expires_at_epoch: int


@dataclass
class TokenRecord:
    """
    Tracks the lifecycle state of one token.

    Why it exists:
        Supports R1-R3 by recording ownership, token type, expiry and revocation.

    Inputs:
        user_id: Logical owner of the token.
        token_type: Either 'access' or 'refresh'.
        expires_at_epoch: Expiration time.
        revoked: Whether logout already invalidated the token.

    Output:
        Mutable record used by the token store.

    Errors raised:
        None directly.
    """

    user_id: str
    token_type: str
    expires_at_epoch: int
    revoked: bool = False


# ---------------------------------------------------------------------------
# Token storage
# ---------------------------------------------------------------------------


class TokenStore:
    """
    In-memory token store used to issue, revoke and validate tokens.

    Why it exists:
        Implements the backend-side support requested in the work item comments,
        especially deleting or revoking refresh tokens on logout (R4).

    Inputs:
        Token strings, user IDs and expiry times.

    Output:
        Stores token state and answers validation queries.

    Errors raised:
        AuthenticationError when revocation targets an unknown token in strict flows.
    """

    def __init__(self) -> None:
        """Create empty token indexes for access and refresh tokens."""
        self._records: Dict[str, TokenRecord] = {}

    def issue_token_pair(self, user_id: str, access_ttl_seconds: int) -> TokenPair:
        """
        Issue a brand-new access token and refresh token for a user.

        Why it exists:
            Fulfills AC4 by allowing a new login after logout to receive fresh tokens.

        Inputs:
            user_id: Authenticated user identifier.
            access_ttl_seconds: Access token lifetime.

        Output:
            TokenPair containing a new access and refresh token.

        Errors raised:
            None directly.
        """
        expires_at = int(time.time()) + access_ttl_seconds
        access_token = str(uuid.uuid4())
        refresh_token = str(uuid.uuid4())

        # AC4: A successful login must return fresh valid tokens.
        self._records[access_token] = TokenRecord(user_id=user_id, token_type="access", expires_at_epoch=expires_at)
        # Refresh token lifetime is kept longer for demonstration, but logout revokes it immediately.
        self._records[refresh_token] = TokenRecord(user_id=user_id, token_type="refresh", expires_at_epoch=expires_at + 3600)

        return TokenPair(access_token=access_token, refresh_token=refresh_token, expires_at_epoch=expires_at)

    def revoke_token(self, token: str) -> None:
        """
        Revoke a token so it can never be used again.

        Why it exists:
            Satisfies R1 and AC1 for access-token invalidation during logout.

        Inputs:
            token: Access or refresh token to revoke.

        Output:
            None.

        Errors raised:
            AuthenticationError: if the token does not exist.
        """
        record = self._records.get(token)
        if record is None:
            raise AuthenticationError("Token not found for revocation.")

        # AC1: Logout must invalidate the token immediately.
        record.revoked = True

    def revoke_refresh_token(self, refresh_token: str) -> None:
        """
        Revoke the refresh token as part of logout processing.

        Why it exists:
            Implements R4 from the backend support comment.

        Inputs:
            refresh_token: Refresh token issued to the user.

        Output:
            None.

        Errors raised:
            AuthenticationError: if the token is not a known refresh token.
        """
        record = self._records.get(refresh_token)
        if record is None or record.token_type != "refresh":
            raise AuthenticationError("Refresh token not found for revocation.")

        # WI-COMMENT: backend must delete or revoke refresh token from auth services.
        record.revoked = True

    def is_token_active(self, token: str, expected_type: str = "access") -> bool:
        """
        Check whether the token exists, matches type, is not revoked and is not expired.

        Why it exists:
            Supports R2 and R3 by blocking reuse of logged-out tokens.

        Inputs:
            token: Presented token string.
            expected_type: Token type required by the caller.

        Output:
            True when token is active; otherwise False.

        Errors raised:
            None directly.
        """
        record = self._records.get(token)
        if record is None:
            return False

        # Reject tokens used for the wrong purpose.
        if record.token_type != expected_type:
            return False

        # AC2 and AC3: revoked tokens must be rejected on later requests.
        if record.revoked:
            return False

        # Standard security rule: expired tokens are not active either.
        return record.expires_at_epoch > int(time.time())

    def get_owner(self, token: str) -> Optional[str]:
        """Return the user ID for a known token, else None."""
        record = self._records.get(token)
        return record.user_id if record else None


# ---------------------------------------------------------------------------
# Business service
# ---------------------------------------------------------------------------


class AuthService:
    """
    Minimal authentication service showing login, logout and token validation.

    Why it exists:
        Encapsulates the backend behavior required by the user story.

    Inputs:
        Username, password and tokens.

    Output:
        Issues token pairs, revokes tokens on logout and validates protected access.

    Errors raised:
        AuthenticationError when login or logout inputs are invalid.
        AuthorizationError when protected access is denied.
    """

    def __init__(self, token_store: TokenStore) -> None:
        """Create a service using the provided token storage implementation."""
        self._token_store = token_store
        self._token_ttl_seconds = int(os.getenv("AUTH_TOKEN_TTL_SECONDS", "900"))

        # Standalone demo credentials only; real integration should call the existing identity provider.
        self._users = {"demo.user@example.test": "Passw0rd!"}

    def login(self, username: str, password: str) -> TokenPair:
        """
        Authenticate a user and return fresh tokens.

        Why it exists:
            Implements AC4 so the user can log in again after logout.

        Inputs:
            username: Login name.
            password: Plain-text password for this demo.

        Output:
            TokenPair with a new access token and refresh token.

        Errors raised:
            AuthenticationError: when credentials are invalid.
        """
        # Validate credentials before issuing any token.
        if self._users.get(username) != password:
            raise AuthenticationError("Invalid username or password.")

        return self._token_store.issue_token_pair(user_id=username, access_ttl_seconds=self._token_ttl_seconds)

    def logout(self, access_token: str, refresh_token: str) -> None:
        """
        Invalidate both access and refresh tokens for the current session.

        Why it exists:
            Implements R1, R4 and AC1 by revoking every session token on logout.

        Inputs:
            access_token: Current access token.
            refresh_token: Current refresh token.

        Output:
            None.

        Errors raised:
            AuthenticationError: when one or both tokens are unknown.
        """
        # Step 1: revoke the access token so protected requests stop working immediately.
        self._token_store.revoke_token(access_token)

        # Step 2: revoke the refresh token so the session cannot be renewed silently.
        self._token_store.revoke_refresh_token(refresh_token)

    def validate_access(self, access_token: str) -> str:
        """
        Validate an access token before allowing a protected operation.

        Why it exists:
            Implements R2, R3, AC2 and AC3.

        Inputs:
            access_token: Presented bearer token.

        Output:
            The authenticated user ID if the token is valid.

        Errors raised:
            AuthorizationError: when token is missing, revoked, unknown or expired.
        """
        # AC2/AC3: any token used after logout must be rejected by backend checks.
        if not access_token or not self._token_store.is_token_active(access_token, expected_type="access"):
            raise AuthorizationError("Access denied. Token is expired, revoked, or invalid.")

        owner = self._token_store.get_owner(access_token)
        if owner is None:
            raise AuthorizationError("Access denied. Token owner could not be resolved.")

        return owner


class ProtectedResourceGuard:
    """
    Simple authorization boundary for protected pages or APIs.

    Why it exists:
        Demonstrates the exact backend check required by AC3.

    Inputs:
        Access token from the caller.

    Output:
        Success message for authorized access.

    Errors raised:
        AuthorizationError when the token is invalid.
    """

    def __init__(self, auth_service: AuthService) -> None:
        """Store the auth service used to validate protected requests."""
        self._auth_service = auth_service

    def assert_authorized(self, access_token: str) -> str:
        """
        Allow protected-resource access only for a currently active token.

        Why it exists:
            Satisfies R3 and AC3 for protected page or API access checks.

        Inputs:
            access_token: Current bearer token.

        Output:
            A success message naming the authorized user.

        Errors raised:
            AuthorizationError: if validation fails.
        """
        user_id = self._auth_service.validate_access(access_token)
        return f"Protected resource granted to {user_id}."


# ---------------------------------------------------------------------------
# Demo flow / executable entry point
# ---------------------------------------------------------------------------


def run_demo() -> None:
    """
    Run a small end-to-end walkthrough of login, protected access, logout and rejection.

    Why it exists:
        Provides a runnable demonstration of AC1-AC4 from a single script.

    Inputs:
        None.

    Output:
        Console logs describing each step and result.

    Errors raised:
        AuthenticationError or AuthorizationError if the demonstration fails unexpectedly.
    """
    token_store = TokenStore()
    auth_service = AuthService(token_store)
    guard = ProtectedResourceGuard(auth_service)

    # Step 1: user logs in and receives a fresh token pair.
    issued_tokens = auth_service.login("demo.user@example.test", "Passw0rd!")
    print("LOGIN SUCCESS")
    print(f"Access token: {issued_tokens.access_token}")
    print(f"Refresh token: {issued_tokens.refresh_token}")

    # Step 2: protected access succeeds before logout.
    print(guard.assert_authorized(issued_tokens.access_token))

    # Step 3: logout revokes both tokens.
    auth_service.logout(issued_tokens.access_token, issued_tokens.refresh_token)
    print("LOGOUT SUCCESS - tokens revoked")

    # Step 4: the same token is now rejected, as required by AC2 and AC3.
    try:
        guard.assert_authorized(issued_tokens.access_token)
    except AuthorizationError as error:
        print(f"POST-LOGOUT ACCESS REJECTED: {error}")

    # Step 5: user can authenticate again and receive a new token pair.
    replacement_tokens = auth_service.login("demo.user@example.test", "Passw0rd!")
    print("RE-LOGIN SUCCESS")
    print(f"New access token: {replacement_tokens.access_token}")
    print(guard.assert_authorized(replacement_tokens.access_token))


if __name__ == "__main__":
    run_demo()

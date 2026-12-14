# 104898 - Fix - Critical Issue - After Logout the Token should expire

## What This Code Does
This folder contains a standalone Python implementation of backend logout token invalidation. It issues access and refresh tokens, revokes both on logout, rejects any later protected request that uses the logged-out token, and shows that the user can log in again to receive a new valid token.

## How It Works
1. `AuthService.login` validates the user and issues a fresh `TokenPair` through `TokenStore.issue_token_pair`.
2. `ProtectedResourceGuard.assert_authorized` calls `AuthService.validate_access` before protected access is granted.
3. `AuthService.logout` revokes the access token with `TokenStore.revoke_token` and the refresh token with `TokenStore.revoke_refresh_token`.
4. Any later request using the old token fails because `TokenStore.is_token_active` returns `False` for revoked tokens.
5. A new login produces a new token pair, showing that the user can start a fresh session.

## Files In This Folder
```text
104898/
├── logout_token_handler.py   # START HERE - complete standalone implementation of login/logout/token validation
└── README.md                 # Documentation, setup, run steps, requirement mapping and assumptions
```

## Requirement Summary
- R1 [WI] Invalidate or revoke the authentication/refresh token when a user logs out.
  - Mapped to: `logout_token_handler.py -> AuthService -> logout`, `logout_token_handler.py -> TokenStore -> revoke_token`
- R2 [WI] Any subsequent API requests made using the logged-out token must be rejected by the backend.
  - Mapped to: `logout_token_handler.py -> AuthService -> validate_access`
- R3 [WI] The user must not be able to access protected pages or APIs using the expired or invalidated token, even through browser navigation or direct API requests.
  - Mapped to: `logout_token_handler.py -> ProtectedResourceGuard -> assert_authorized`
- R4 [WI-COMMENT] Backend support is needed to delete refresh token from auth services.
  - Mapped to: `logout_token_handler.py -> TokenStore -> revoke_refresh_token`, `logout_token_handler.py -> AuthService -> logout`
- AC1 [WI] Logout invalidates the token.
  - Mapped to: `logout_token_handler.py -> AuthService -> logout`
- AC2 [WI] Subsequent API requests with the logged-out token are rejected.
  - Mapped to: `logout_token_handler.py -> AuthService -> validate_access`
- AC3 [WI] Protected pages/APIs are inaccessible using the invalidated token.
  - Mapped to: `logout_token_handler.py -> ProtectedResourceGuard -> assert_authorized`
- AC4 [WI] User can log in again and receive a new authentication token.
  - Mapped to: `logout_token_handler.py -> AuthService -> login`

Conflict resolution:
- No conflicts were found between the work item description, acceptance criteria and comments. The latest comment clarified that backend refresh token deletion/revocation is required, so it was included.

## Setup
1. Install Python 3.10 or later.
2. No third-party packages are required.
3. Optional environment variable:
   - `AUTH_TOKEN_TTL_SECONDS`: lifetime of issued access tokens in seconds. Default is `900`.
4. No database or SQL setup is required for this standalone implementation.
5. For real integration, call `AuthService.logout` from the logout endpoint and `AuthService.validate_access` from protected API middleware or authorization filters.

## How To Use / Run
From inside this folder, run:

```bash
python logout_token_handler.py
```

Expected console flow:
- Login succeeds and prints an access token and refresh token.
- Protected access succeeds before logout.
- Logout succeeds and revokes both tokens.
- Reuse of the old token is rejected.
- Login again succeeds and returns a new access token.

## Inputs And Outputs
### Inputs
- Login username: `demo.user@example.test`
- Login password: `Passw0rd!`
- Access token generated at runtime
- Refresh token generated at runtime
- Optional env var: `AUTH_TOKEN_TTL_SECONDS`

### Outputs
- `TokenPair` containing:
  - `access_token`
  - `refresh_token`
  - `expires_at_epoch`
- Console messages showing success, rejection after logout, and re-login success.

## Configuration
- `AUTH_TOKEN_TTL_SECONDS`
  - Controls how long access tokens remain valid if not logged out first.
  - Default: `900`
  - Example:
    ```bash
    AUTH_TOKEN_TTL_SECONDS=120 python logout_token_handler.py
    ```

## Errors And Troubleshooting
- `AuthenticationError: Invalid username or password.`
  - Cause: wrong login credentials.
  - Fix: provide valid credentials from the integrated identity provider.
- `AuthenticationError: Token not found for revocation.`
  - Cause: logout called with an unknown access token.
  - Fix: ensure the current session token is passed.
- `AuthenticationError: Refresh token not found for revocation.`
  - Cause: logout called with an unknown or wrong token type for refresh token.
  - Fix: store and pass the correct refresh token from the login session.
- `AuthorizationError: Access denied. Token is expired, revoked, or invalid.`
  - Cause: token expired, was already revoked, or was never issued.
  - Fix: log in again to obtain a new valid token.

## Where To Place Each File
- `CODE/Code_Output_New/104898/logout_token_handler.py`
  - Place in repo/project at: backend auth module or service layer that owns logout and authorization checks.
  - Status: NEW
- `CODE/Code_Output_New/104898/README.md`
  - Place in repo/project at: same feature folder as implementation for onboarding and deployment guidance.
  - Status: NEW

## Next Steps
1. Replace the in-memory `TokenStore` with the production token persistence or auth service integration.
2. Call `logout` from the actual backend logout endpoint.
3. Call `validate_access` from request middleware, filters or route guards for protected APIs.
4. If the real backend uses JWTs, store revocation markers or session identifiers so invalidated tokens are blocked until expiry.
5. Extend audit logging if the platform requires logout tracking.

## Assumptions
- The repo could not be read because the provided Azure DevOps repo call failed with authentication error, so this output is standalone.
- The work item did not provide existing API signatures or persistence classes.
- Both access and refresh tokens must be revoked during logout because the work item description and comments imply complete session termination.
- UUID strings are acceptable stand-ins for tokens in this implementation.

## Inputs Used
- Work item ID: `104898`
- Work item link: `https://dev.azure.com/ascendionava/AAVA/_sprints/backlog/AAVA%20-%20Data%20Studio/AAVA/PI4/Sprint%207?System.AreaPath=IMS&workitem=104898`
- Repo link: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-reporting?path=%2F&version=GBrelease-qe&_a=contents`
- Repo read status: failed due to authentication error.
- No pasted requirement text provided.
- No document provided.

# 104898 - Fix - Critical Issue - After Logout the Token should expire

## What This Does
Provides a standalone Python reference implementation for backend token revocation on logout. The solution maintains an in-memory token registry, revokes both access and refresh tokens during logout, rejects revoked or expired tokens for protected-resource access, and allows fresh login to issue a new token pair.

This is a standalone implementation because the Azure DevOps repository could not be read with the provided credentials, so repo-specific reuse and integration points are documented as assumptions.

## Requirement Summary
- R1 [WI] Invalidate or revoke the authentication token when a user logs out.
  - Implemented by: `token_logout_service.py -> TokenStore.revoke_session`, `token_logout_service.py -> AuthService.logout`
- R2 [WI] Any subsequent API requests made using the logged-out token must be rejected by the backend.
  - Implemented by: `token_logout_service.py -> TokenStore.validate_access_token`, `token_logout_service.py -> AuthService.access_protected_resource`
- R3 [WI] The user must not be able to access protected pages or APIs using the expired or invalidated token, even through browser navigation or direct API requests.
  - Implemented by: `token_logout_service.py -> TokenStore.validate_access_token`, `token_logout_service.py -> AuthService.access_protected_resource`
- R4 [WI] The user must be able to log in again with valid credentials and receive a new authentication token.
  - Implemented by: `token_logout_service.py -> AuthService.login`
- AC1 [WI] When a user logs out, the authentication token must be invalidated or revoked so that it can no longer be used to access protected resources.
  - Implemented by: `token_logout_service.py -> AuthService.logout`
- AC2 [WI] Subsequent API requests using the logged-out token are rejected.
  - Implemented by: `token_logout_service.py -> AuthService.access_protected_resource`
- AC3 [WI] Access to protected pages or APIs using invalidated token is blocked even by direct request.
  - Implemented by: `token_logout_service.py -> AuthService.access_protected_resource`
- AC4 [WI] Re-login returns a new valid authentication token.
  - Implemented by: `token_logout_service.py -> AuthService.login`

## Folder Structure
```text
104898/
├── README.md                      # Delivery guide, requirement mapping, setup and assumptions. NEW
└── token_logout_service.py        # Standalone Python implementation for login, logout and token validation. NEW
```

## Where To Place Each File
- `CODE/Code_Output_New/104898/README.md` -> Keep in the generated delivery folder as the implementation guide. NEW
- `CODE/Code_Output_New/104898/token_logout_service.py` -> Keep in the generated delivery folder, or move into the backend service layer that owns authentication/logout behavior. NEW

## Setup
1. Use Python 3.10 or newer.
2. No third-party packages are required.
3. Optional environment variables:
   - `AUTH_ACCESS_TOKEN_TTL_SECONDS` - access token lifetime in seconds.
   - `AUTH_REFRESH_TOKEN_TTL_SECONDS` - refresh token lifetime in seconds.
4. No database setup is required for this standalone demonstration.
5. For repo integration, replace the in-memory `TokenStore` with the application's persistent token/session store.

## How To Run
1. Open a terminal in the folder containing `token_logout_service.py`.
2. Run:
   ```bash
   python token_logout_service.py
   ```

## Expected Result
The script prints a walkthrough showing:
- a user logs in and receives access and refresh tokens,
- the access token works before logout,
- logout revokes the session,
- the same token is rejected after logout,
- a new login issues a fresh token pair that works.

## Next Steps
1. Replace the demo credential validation with the application's real user authentication provider.
2. Persist token/session state in the backend data store or auth service used by the application.
3. Wire the `logout` logic to the actual logout API endpoint.
4. Ensure protected API middleware or filters call token validation on every request.
5. If the application uses JWTs, add a revocation list, token versioning, or session identifier check.

## Assumptions
- ASSUMPTION: The backend needs a reference implementation because the repository could not be read with the provided PAT.
- ASSUMPTION: Both access and refresh tokens should be revoked at logout to satisfy the work item intent.
- ASSUMPTION: In-memory storage is acceptable for demonstration only; production should use persistent/shared storage.
- ASSUMPTION: The work item targets backend behavior, based on the latest work item comments.
- ASSUMPTION: No document input was provided.

## Inputs Used
- Work item: `104898`
- Repo link: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-reporting?path=%2F&version=GBrelease-qe&_a=contents`
- Repo read status: could not be read because the provided Azure DevOps PAT was invalid or unauthorized.
- Doc input: none

# 104091 - fix medium issue for vapt report

## What This Does
This package provides a standalone backend-oriented Python utility that implements the backend security remediations explicitly called out in the work item comments and description for the VAPT medium issues.

It focuses on the items that were confirmed as requiring backend work:
- server-side file upload validation for dangerous/double extensions, MIME type and magic-byte checks
- secure authentication cookie creation with HttpOnly, Secure, SameSite=Lax and Path=/
- request rate limiting for record creation and workflow queue protection
- server-side input validation to prevent bypass of UI restrictions
- security headers for clickjacking and HTTPS enforcement guidance in a reusable helper layer

Because the repository links could not be read due to authentication failure, this output is implemented as a standalone Python module folder and all non-repo integrations are marked as assumptions.

## Requirement Summary
- R1 [WI] Reject dangerous or double-extension file uploads on the server side.
  - 104091/security_controls.py -> FileUploadValidator.validate_upload
- R2 [WI-COMMENT] Validate file signatures (magic bytes) and MIME types before files are queued or processed.
  - 104091/security_controls.py -> FileUploadValidator.validate_upload, FileUploadValidator._matches_magic_bytes
- R3 [WI] Add rate limiting to prevent unlimited record creation and workflow queue exhaustion.
  - 104091/security_controls.py -> InMemoryRateLimiter.check_and_record
- R4 [WI] Add server-side input validation so UI restrictions cannot be bypassed.
  - 104091/security_controls.py -> RecordInputValidator.validate_record_payload
- R5 [WI][WI-COMMENT] Configure authentication cookies with HttpOnly, Secure, SameSite=Lax and Path=/.
  - 104091/security_controls.py -> CookieFactory.build_auth_cookie
- AC1 [WI] Cookie output contains HttpOnly.
  - 104091/security_controls.py -> CookieFactory.build_auth_cookie
- AC2 [WI-COMMENT] Cookie output contains Secure, SameSite=Lax and Path=/.
  - 104091/security_controls.py -> CookieFactory.build_auth_cookie
- AC3 [WI] Clickjacking protection is available through X-Frame-Options: DENY and CSP frame-ancestors 'none'.
  - 104091/security_controls.py -> SecurityHeaderFactory.default_headers
- AC4 [WI] HTTP usage is rejected or redirected by backend policy helper.
  - 104091/security_controls.py -> HttpsPolicyValidator.ensure_https
- AC5 [WI-COMMENT] Finding for protected application shell visibility is treated as not reproducible and is not implemented as a code change here.
  - documented in README assumptions and conflict resolution

Conflict resolved: the work item description lists seven issues, but the latest actionable comment states finding 1 is not reproducible and backend work is specifically required for file validation and secure cookies; this package therefore implements the confirmed backend remediations and includes rate limiting, input validation, clickjacking and HTTPS helpers from the story description.

## Folder Structure
```text
104091/
├── README.md                  # This guide and requirement mapping
└── security_controls.py       # Standalone security control implementations for backend integration
```

## Where To Place Each File
- `CODE/Code_Output_New/104091/README.md` - NEW - keep as delivery documentation for review and integration.
- `CODE/Code_Output_New/104091/security_controls.py` - NEW - place in the backend service layer or shared security utilities package of the target backend codebase.

## Setup
1. Use Python 3.10 or later.
2. No third-party packages are required.
3. If integrating into an existing backend, wire the classes into the upload endpoint, auth endpoint, record-creation endpoint and middleware/filter layer.
4. Set any environment variables in the host application as needed, for example:
   - `APP_ENV`
   - `AUTH_COOKIE_NAME`
   - `RATE_LIMIT_MAX_REQUESTS`
   - `RATE_LIMIT_WINDOW_SECONDS`
5. If persisting rate limits across processes is required, replace the in-memory limiter with Redis or a datastore-backed implementation.

## How To Run
1. Run the module demonstration:
   - `python CODE/Code_Output_New/104091/security_controls.py`
2. Or import the classes into your backend code and call them from request handlers.

## Expected Result
Running the module prints a short demonstration showing:
- a validated upload result for a safe PDF
- a generated secure Set-Cookie header
- a rate-limit decision sequence
- validated security headers
- successful HTTPS policy validation

## Next Steps
1. Replace the in-memory rate limiter with a distributed implementation if the application runs on multiple instances.
2. Plug `FileUploadValidator` into the backend file-upload API before queueing or persistence.
3. Plug `RecordInputValidator` into the record-creation API before business processing.
4. Use `CookieFactory` in login/token/refresh endpoints when sending authentication cookies.
5. Add framework-specific middleware to apply `SecurityHeaderFactory` and `HttpsPolicyValidator` on every request.

## Assumptions
- ASSUMPTION: not found in repo because both provided Azure DevOps repositories could not be read due to authentication failure.
- ASSUMPTION: standalone Python output is acceptable because repo conventions could not be inspected.
- ASSUMPTION: the upload formats requiring support include PDF, PNG, JPEG and TXT, based on common safe business upload types; extend the allowlist if the backend requires more types.
- ASSUMPTION: record payload validation uses a representative schema for title, description, priority, ownerEmail and tags because the work item does not specify exact API field names.
- ASSUMPTION: HTTPS enforcement is represented as a helper for integration into an existing framework middleware/filter.
- ASSUMPTION: no document input was provided.

## Inputs Used
- Work item: 104091
- Doc: none
- Repo links attempted:
  - https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-reporting?path=%2F&version=GBrelease-qe&_a=contents
  - https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-fe?path=%2F&version=GBrelease-qe&_a=contents
- Note: both repo reads failed with authentication errors, so full repo reuse could not be performed.

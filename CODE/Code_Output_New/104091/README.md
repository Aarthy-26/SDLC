# 104091 - fix medium issue for vapt report

## What This Code Does
This standalone Python delivery implements backend-focused protections for the medium VAPT findings called out in the Azure DevOps user story. It validates file uploads on the server, limits record creation requests, validates payloads on the server side, builds secure authentication cookies, enforces HTTPS usage, and returns clickjacking protection headers.

## How It Works
1. `default_file_upload_policy()` defines the allowed file extensions, MIME types, dangerous extensions, and magic byte signatures.
2. `FileUploadValidator.validate_upload()` checks the uploaded file name, MIME type, and file signature before processing.
3. `InMemoryRateLimiter.check_allowed()` limits repeated record-creation requests by client key within a time window.
4. `RecordInputValidator.validate_record_payload()` applies server-side validation rules to the request payload.
5. `build_auth_cookie()` creates a secure `Set-Cookie` value with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
6. `enforce_https_url()` and `validate_request_transport()` ensure insecure HTTP usage is rejected or corrected.
7. `security_headers()` returns `X-Frame-Options` and `Content-Security-Policy` headers to mitigate clickjacking.
8. `main()` demonstrates each requirement with safe sample inputs.

## Files In This Folder
```text
104091/
├── main.py     # START HERE - runnable standalone backend security hardening utility
└── README.md   # Documentation, setup, requirement mapping, and usage guide
```

## Requirement Summary
- R1 [WI] Reject dangerous double-extension uploads such as `.exe.pdf` -> `main.py -> FileUploadValidator -> validate_filename`
- R2 [WI-COMMENT] Validate MIME type and file signature on the server before queueing or processing -> `main.py -> FileUploadValidator -> validate_mime_type / validate_file_signature / validate_upload`
- R3 [WI] Prevent unlimited record creation and workflow queue exhaustion with rate limiting -> `main.py -> InMemoryRateLimiter -> check_allowed`
- R4 [WI] Enforce server-side validation so UI restrictions cannot be bypassed -> `main.py -> RecordInputValidator -> validate_record_payload`
- R5 [WI-COMMENT] Issue authentication cookies with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/` -> `main.py -> build_auth_cookie`
- R6 [WI] Prevent insecure HTTP usage and require HTTPS -> `main.py -> enforce_https_url / validate_request_transport`
- R7 [WI] Add clickjacking protection headers -> `main.py -> security_headers`
- AC1 [WI-COMMENT] Protected application shell visibility finding marked not reproducible -> documented in `main.py -> main`

## Setup
1. Install Python 3.10 or later.
2. No package installation is required because only the Python standard library is used.
3. Optional environment variables:
   - `RATE_LIMIT_WINDOW_SECONDS` - fixed window duration in seconds, default `60`
   - `RATE_LIMIT_MAX_REQUESTS` - max requests per window, default `2`
   - `REQUIRE_HTTPS` - set to `false` only for local development, default `true`
4. No database or SQL setup is required for this standalone utility.

## How To Use / Run
From inside the `104091/` folder:

```bash
python main.py
```

Expected console output includes:
- one valid upload accepted
- one dangerous double-extension upload rejected
- one record creation request blocked by rate limiting
- one valid payload accepted and normalized
- a secure `Set-Cookie` string
- an HTTP request rejected when HTTPS is required
- clickjacking protection headers displayed

## Inputs And Outputs
### Inputs
- Upload file name, bytes, and MIME type passed to `FileUploadValidator.validate_upload()`
- Client key passed to `InMemoryRateLimiter.check_allowed()`
- Record payload dictionary passed to `RecordInputValidator.validate_record_payload()`
- Cookie name and token passed to `build_auth_cookie()`
- URL or HTTPS flag passed to HTTPS validation functions

### Outputs
- `True` for accepted validations
- `SecurityValidationError` for rejected security conditions
- Dictionary of security headers from `security_headers()`
- Secure `Set-Cookie` header string from `build_auth_cookie()`
- Demonstration output printed by `main()`

## Configuration
- `RATE_LIMIT_WINDOW_SECONDS`: controls the active rate limit window.
- `RATE_LIMIT_MAX_REQUESTS`: controls how many create requests are allowed within the window.
- `REQUIRE_HTTPS`: when not set to `false`, insecure requests are rejected.

## Errors And Troubleshooting
- `Dangerous double extension detected` -> the uploaded file name contains a blocked extension before an allowed extension.
- `MIME type 'unknown' is not allowed` -> provide a valid server-side MIME type or upload a supported file format.
- `File signature does not match expected format` -> file content does not match the declared extension.
- `Rate limit exceeded for record creation` -> too many create requests arrived in the configured window.
- `Missing required field` or field-specific validation errors -> server-side payload validation blocked malformed input.
- `HTTPS is required for this endpoint` -> the request came over insecure transport while HTTPS enforcement is enabled.

## Where To Place Each File
- `main.py` -> backend utility or service layer in the target API project; **NEW**
- `README.md` -> same folder as the delivered code for operational guidance; **NEW**

## Next Steps
1. Move `FileUploadValidator` into the real upload endpoint or middleware.
2. Replace the in-memory rate limiter with a shared production store such as Redis or an API gateway policy.
3. Use `build_auth_cookie()` inside login, token, or refresh endpoints.
4. Apply `security_headers()` in response middleware or reverse-proxy configuration.
5. Enforce HTTPS at both application and ingress/load-balancer layers.

## Assumptions
- Repo content could not be read because the provided Azure DevOps repository access failed authentication.
- A standalone implementation is acceptable when repo reuse cannot be confirmed.
- The work item comment narrows backend implementation scope primarily to file validation and cookie security, but the story description still asks for broader medium issue handling, so the delivery includes backend-safe examples for all unresolved medium findings except the one explicitly marked not reproducible.
- Rate limiting is shown with in-memory state for demonstration only.

## Inputs Used
- Work item: `104091`
- Pasted requirement text: none
- Doc files: none
- Repo link: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-reporting?path=%2F&version=GBrelease-qe&_a=contents`
- Repo read result: failed with `Authentication failed. Invalid or unauthorized PAT.`

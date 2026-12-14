# 104091 - fix medium issue for vapt report

## What This Code Does
This folder delivers a standalone backend-ready Python module that addresses the medium VAPT issues identified in the work item where backend implementation is required. It adds server-side file upload validation, server-side request payload validation, record creation rate limiting, secure cookie generation, HTTPS enforcement support, and clickjacking protection headers.

## How It Works
1. `SecurityValidationService.validate_upload` checks the uploaded file name, rejects dangerous double extensions such as `.exe.pdf`, validates the MIME type, and checks magic bytes/file signatures for supported formats.
2. `SecurityValidationService.validate_record_payload` validates posted record fields on the server so UI restrictions cannot be bypassed by direct API calls.
3. `SecurityValidationService.check_rate_limit` tracks request timestamps per client and rejects requests that exceed the configured rolling window limit.
4. `build_security_headers` returns headers that enforce clickjacking protection and HTTPS-oriented browser behavior.
5. `build_secure_set_cookie_header` creates a backend `Set-Cookie` header value with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
6. Running `python vapt_security_controls.py --demo` shows accepted and rejected examples.

## Files In This Folder
```text
104091_5/
├── vapt_security_controls.py   # START HERE - main backend security controls module for VAPT findings
└── README.md                   # Documentation, setup, usage, and requirement mapping
```

## Requirement Summary
- R1 [WI] Implement backend server-side validation for dangerous/double-extension uploads.
  - `vapt_security_controls.py -> SecurityValidationService -> validate_upload`
- R2 [WI] Implement backend rate limiting to prevent unlimited record creation/workflow queue exhaustion.
  - `vapt_security_controls.py -> SecurityValidationService -> check_rate_limit`
- R3 [WI] Implement server-side input validation so direct API calls cannot bypass UI restrictions.
  - `vapt_security_controls.py -> SecurityValidationService -> validate_record_payload`
- R4 [WI] Fix insecure cookie configuration with HttpOnly.
  - `vapt_security_controls.py -> build_secure_set_cookie_header`
- R5 [WI] Mitigate insecure communication over HTTP by enforcing HTTPS behavior in application logic/headers.
  - `vapt_security_controls.py -> build_security_headers`
- R6 [WI] Fix clickjacking by sending `X-Frame-Options: DENY` or CSP `frame-ancestors 'none'`.
  - `vapt_security_controls.py -> build_security_headers`
- AC1 [WI-COMMENT] Reject double/dangerous file extensions such as `.exe.pdf`, `.bat.pdf`.
  - `vapt_security_controls.py -> SecurityValidationService -> validate_upload`
- AC2 [WI-COMMENT] Validate MIME types and file signatures (magic bytes) on the server.
  - `vapt_security_controls.py -> SecurityValidationService -> validate_upload`, `_validate_magic_bytes`
- AC3 [WI-COMMENT] Issue auth cookies with `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`.
  - `vapt_security_controls.py -> build_secure_set_cookie_header`

## Setup
1. Use Python 3.10 or later.
2. No package installation is required because the module uses only Python standard library modules.
3. From inside this folder, optionally set these environment variables:
   - `RATE_LIMIT_MAX_REQUESTS` - max create requests allowed per client in the rolling window.
   - `RATE_LIMIT_WINDOW_SECONDS` - rolling window size in seconds.
   - `FORCE_HTTPS` - set to `true` to reject non-HTTPS requests.
4. Integrate the module into backend endpoints:
   - Call `validate_upload` before queueing or storing uploaded files.
   - Call `validate_record_payload` before processing record-create/update payloads.
   - Call `check_rate_limit` before creating records or enqueuing workflows.
   - Add `build_security_headers(...)` output to HTTP responses.
   - Use `build_secure_set_cookie_header(...)` when issuing authentication cookies.

## How To Use / Run
From inside `CODE/Code_Output_New/104091_5/` run:

```bash
python vapt_security_controls.py --demo
```

Expected result:
- One safe PDF example is accepted.
- One dangerous double-extension upload is rejected.
- One valid payload is normalized and printed.
- A third create request is rejected by the rate limiter.
- Secure response headers and a secure `Set-Cookie` value are printed.

## Inputs And Outputs
### Inputs
- Upload metadata:
  - `filename: str`
  - `content_type: str`
  - `content: bytes`
- Record payload fields:
  - `name: str`
  - `code: str`
  - `status: draft|active|inactive`
  - `description: str?`
  - `amount: number > 0`
  - `ownerEmail: str?`
  - `callbackUrl: https URL?`
  - `sourceIp: IP address?`
- Rate limiting:
  - `client_id: str`
- Cookie output:
  - `cookie_name`, `cookie_value`, `max_age_seconds`

### Outputs
- Validation methods return nothing when successful and raise explicit exceptions when invalid.
- `check_rate_limit` returns `RateLimitResult` when allowed.
- `build_security_headers` returns a dictionary of HTTP headers.
- `build_secure_set_cookie_header` returns a `Set-Cookie` header string.

## Configuration
- `RATE_LIMIT_MAX_REQUESTS` default: `10`
- `RATE_LIMIT_WINDOW_SECONDS` default: `60`
- `FORCE_HTTPS` default: `true`
- Allowed default upload extensions: `.pdf`, `.png`, `.jpg`, `.jpeg`, `.gif`, `.txt`, `.csv`, `.json`
- Allowed default MIME types: `application/pdf`, `image/png`, `image/jpeg`, `image/gif`, `text/plain`, `text/csv`, `application/json`

## Errors And Troubleshooting
- `SecurityValidationError: Upload rejected: dangerous double extension detected ...`
  - Cause: file name includes a blocked hidden extension such as `.exe.pdf`.
  - Fix: upload only approved business file types.
- `SecurityValidationError: Upload rejected: file signature does not match extension ...`
  - Cause: file content does not match the claimed extension.
  - Fix: validate the client upload source and allow only genuine files.
- `RateLimitExceededError: Rate limit exceeded ...`
  - Cause: too many create requests in the configured window.
  - Fix: retry after the reported wait period or increase the limit if approved.
- `SecurityValidationError: Request rejected: HTTPS is required.`
  - Cause: `FORCE_HTTPS=true` and the request was not HTTPS.
  - Fix: route traffic through HTTPS/TLS termination and forward the secure request state to the app.

## Where To Place Each File
- `vapt_security_controls.py` -> backend service/security helper layer in the target project. **NEW**
- `README.md` -> same versioned output folder for implementation guidance. **NEW**

## Next Steps
1. Map `SecurityValidationError` to HTTP 400/415/422 responses and `RateLimitExceededError` to HTTP 429.
2. Replace the in-memory rate-limit store with Redis or the platform gateway limit store for multi-instance deployments.
3. Narrow allowed extensions/MIME types per endpoint if business rules are stricter than the secure baseline.
4. Add framework-specific wiring in the actual backend project once repo access is available.

## Assumptions
- The Azure DevOps repository could not be read due to authentication failure, so repo-specific class reuse could not be performed.
- The work item comment indicates the unresolved items require backend implementation; therefore the delivered solution targets backend security controls.
- The front-end visibility issue was marked not reproducible in the work item comment, so no code was added for that item.
- TLS may terminate at an ingress or reverse proxy; therefore HTTPS handling is implemented as application enforcement logic and secure headers rather than infrastructure certificates.

## Inputs Used
- Work item ID: `104091`
- Work item URL: `https://dev.azure.com/ascendionava/AAVA/_sprints/backlog/AAVA%20-%20Data%20Studio/AAVA/PI4/Sprint%207?System.AreaPath=IMS&workitem=104091`
- Doc: No doc given.
- Repo link read attempt: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-fe?path=%2F&version=GBrelease-qe&_a=contents`
- Repo read status: failed because the Azure DevOps repo tool returned `Authentication failed. Invalid or unauthorized PAT.`

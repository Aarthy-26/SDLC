# 104091 - fix medium issue for vapt report

## What This Code Does
This folder contains a standalone Python implementation of backend-oriented security controls requested by the user story. It addresses the medium VAPT findings that require backend or shared security enforcement: server-side file upload validation, rate limiting for record creation, server-side input validation, secure cookie generation, HTTPS enforcement, and clickjacking protection headers.

It intentionally does **not** implement a change for the unauthenticated protected shell visibility finding because the latest work item comment says that finding is **not reproducible** under the current authentication and authorization controls.

## How It Works
1. `UploadSecurityService.validate_upload()` checks the uploaded file name for dangerous hidden extensions such as `.exe.pdf`.
2. The same method compares the final extension, declared MIME type, and detected file signature (magic bytes) before allowing processing.
3. `RateLimiter.check()` applies a fixed-window request limit to reduce record creation abuse and workflow queue exhaustion.
4. `InputValidationService.validate_record_payload()` validates required fields, allowed values, formats, and lengths on the server.
5. `CookieSecurityService.build_set_cookie_header()` generates a secure `Set-Cookie` header with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
6. `HttpsSecurityService.validate_request_scheme()` rejects insecure HTTP traffic when HTTPS enforcement is enabled.
7. `SecurityHeadersService.build_headers()` provides anti-clickjacking and transport security headers.
8. `main()` exposes these controls through a simple CLI so the implementation can run standalone.

## Files In This Folder
```text
104091_1/
├── main.py      # START HERE - standalone security remediation implementation for R1-R7
└── README.md    # Explains the requirements, flow, setup, and usage
```

## Requirement Summary
- R1 [WI] Implement server-side file upload validation to reject dangerous double-extension files.
  - `main.py -> UploadSecurityService -> validate_upload`
- R2 [WI-COMMENT] Validate file signatures (magic bytes) and MIME types on the backend before queueing/processing.
  - `main.py -> UploadSecurityService -> validate_upload`
  - `main.py -> detect_magic_type`
- R3 [WI] Add rate limiting to prevent unlimited record creation and workflow queue exhaustion.
  - `main.py -> RateLimiter -> check`
- R4 [WI] Add server-side input validation to prevent bypass of UI restrictions.
  - `main.py -> InputValidationService -> validate_record_payload`
- R5 [WI][WI-COMMENT] Configure secure cookies with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
  - `main.py -> CookieSecurityService -> build_set_cookie_header`
- R6 [WI] Disable or reject insecure HTTP access; require HTTPS.
  - `main.py -> HttpsSecurityService -> validate_request_scheme`
- R7 [WI] Add clickjacking protection using `X-Frame-Options: DENY` or `Content-Security-Policy: frame-ancestors 'none'`.
  - `main.py -> SecurityHeadersService -> build_headers`
- AC1 [WI-COMMENT] The protected application shell visibility issue is not reproducible and should not drive a change.
  - Documented only; no code change added for this finding.

## Setup
1. Install Python 3.10 or later.
2. No package installation is required because the implementation uses only the Python standard library.
3. Optional environment variables:
   - `APP_ENV` - optional environment label for integration usage.
   - `RATE_LIMIT_MAX_REQUESTS` - overrides the default maximum requests per window (default `5`).
   - `RATE_LIMIT_WINDOW_SECONDS` - overrides the default window size in seconds (default `60`).
   - `REQUIRE_HTTPS` - set to `true` or `false` to enforce HTTPS validation (default `true`).
4. No SQL scripts are required for this standalone delivery.

## How To Use / Run
Run these commands from inside the `104091_1/` folder.

1. Run the full demo:
   ```bash
   python main.py demo
   ```
2. Validate an upload using filename, MIME type, and signature hex:
   ```bash
   python main.py upload-report quarterly_report.pdf application/pdf 255044462D312E37
   ```
3. Validate record creation input and rate limiting:
   ```bash
   python main.py create-record '{"recordId":"REC-1001","name":"Quarterly Governance","priority":"HIGH","ownerEmail":"owner@example.test"}' 192.168.1.10
   ```

Expected result:
- The demo prints secure headers, a secure cookie string, HTTPS validation success, upload validation results, payload validation results, and rate-limit status.
- Upload attempts with dangerous names like `invoice.exe.pdf` are rejected.
- Invalid record payloads are rejected with explicit reasons.

## Inputs And Outputs
### Inputs
- Upload validation:
  - `file_name` string
  - `mime_type` string
  - `signature_hex` string representing leading file bytes
- Record validation:
  - JSON payload with:
    - `recordId` in format `AAA-1234`
    - `name` up to 100 characters
    - `priority` in `LOW | MEDIUM | HIGH`
    - `ownerEmail` as a valid email address
  - `client_key` string for rate limiting
- HTTPS validation:
  - Request scheme such as `https` or `http`

### Outputs
- Structured validation results printed as Python dataclass instances.
- A secure `Set-Cookie` header string.
- A dictionary of browser security headers.

## Configuration
- `RATE_LIMIT_MAX_REQUESTS`: maximum create requests allowed in the active window.
- `RATE_LIMIT_WINDOW_SECONDS`: length of the active rate limit window.
- `REQUIRE_HTTPS`: when `true`, non-HTTPS requests are rejected.
- The dangerous extension deny-list and allowed extension-to-MIME mappings are defined in `UploadSecurityService` and can be extended during integration.

## Errors And Troubleshooting
- `file_name is required for server-side upload validation`
  - Cause: upload validation called without a filename.
  - Fix: supply the real uploaded file name from the backend request.
- `mime_type is required for server-side upload validation`
  - Cause: MIME type missing.
  - Fix: pass the backend-detected or declared request MIME type.
- `signature_hex must contain valid hexadecimal characters`
  - Cause: malformed CLI hex input.
  - Fix: pass only valid hexadecimal digits.
- `Rate limit exceeded`
  - Cause: too many create requests in the configured time window.
  - Fix: wait for the window to reset or lower request frequency.
- `payload_json must be valid JSON`
  - Cause: malformed JSON in the create-record command.
  - Fix: correct quoting and JSON syntax.

## Where To Place Each File
| Output file | Place in repo/project at | NEW / MODIFIED |
| --- | --- | --- |
| `main.py` | Standalone root: `CODE/Code_Output_New/104091_1/main.py` until backend integration points are confirmed | NEW |
| `README.md` | Standalone root: `CODE/Code_Output_New/104091_1/README.md` | NEW |

## Next Steps
1. Move `UploadSecurityService` into the backend upload API layer before files are queued or processed.
2. Replace the in-memory rate limiter with Redis or another distributed store for multi-instance deployments.
3. Use `CookieSecurityService` from authentication/login/refresh endpoints that issue cookies.
4. Emit `SecurityHeadersService` headers from middleware, API gateway, or reverse proxy.
5. Enforce HTTPS in both application configuration and infrastructure routing.
6. Expand the signature allow-list for every business-approved upload format.

## Assumptions
- The Azure repo could not be read because authentication failed, so no existing backend classes could be reused safely.
- The requirement is delivered as a standalone Python implementation suitable for adaptation into the actual backend.
- The work item comments take precedence over the original description where they refine or narrow the action.
- The first finding (protected shell visibility) is intentionally documented as not reproducible based on the latest comment.

## Inputs Used
- Work item ID: `104091`
- Work item URL: `https://dev.azure.com/ascendionava/AAVA/_sprints/backlog/AAVA%20-%20Data%20Studio/AAVA/PI4/Sprint%207?System.AreaPath=IMS&workitem=104091`
- Repo link: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-reporting?path=%2F&version=GBrelease-qe&_a=contents`
- Repo read status: failed due to authentication error reported by the tool.
- No pasted requirement text was provided.
- No document was provided.

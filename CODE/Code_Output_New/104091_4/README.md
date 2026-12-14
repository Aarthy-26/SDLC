# 104091 - fix medium issue for vapt report

## What This Code Does
This folder provides backend-focused security controls to address the medium VAPT findings described in the user story. It includes code to reject dangerous file uploads, validate record-creation input on the server, limit how many create requests a caller can make in a time window, generate hardened authentication cookies, redirect insecure HTTP URLs to HTTPS, and return anti-clickjacking/security response headers.

## How It Works
1. `UploadSecurityService.validate_upload` checks uploaded files before they are queued or processed.
   - It rejects missing extensions.
   - It rejects dangerous double-extension names such as `.exe.pdf`.
   - It allows only approved final extensions and MIME types.
   - It checks file signatures (magic bytes) for supported binary formats.
2. `InputValidationService.validate_record_payload` validates record-creation payloads on the server.
   - It checks required fields.
   - It validates email format.
   - It blocks script-like input and unsupported characters.
   - It restricts workflow type and priority ranges.
3. `RateLimiter.check_and_consume` enforces a fixed-window request limit to prevent unlimited record creation / queue exhaustion.
4. `build_auth_cookie` creates a secure cookie string with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
5. `build_https_redirect_url` converts insecure `http://` URLs to `https://`.
6. `security_headers` returns secure response headers including `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`, and HSTS.

## Files In This Folder
```text
104091_4/
├── security_controls.py   # START HERE - standalone backend security controls for the VAPT findings
└── README.md             # Documentation, setup, usage, requirements, and assumptions
```

## Requirement Summary
- R1 [WI] Reject dangerous double-extension uploads and allow only approved file extensions.
  - `security_controls.py -> UploadSecurityService -> validate_upload`
- R2 [WI-COMMENT] Validate file signatures (magic bytes) and MIME types on the server before processing uploads.
  - `security_controls.py -> UploadSecurityService -> validate_upload`
- R3 [WI] Prevent unlimited record creation and workflow queue exhaustion with backend rate limiting.
  - `security_controls.py -> RateLimiter -> check_and_consume`
- R4 [WI] Enforce server-side input validation so UI restrictions cannot be bypassed.
  - `security_controls.py -> InputValidationService -> validate_record_payload`
- R5 [WI][WI-COMMENT] Issue authentication cookies with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
  - `security_controls.py -> build_auth_cookie`
- R6 [WI] Enforce HTTPS usage instead of HTTP.
  - `security_controls.py -> build_https_redirect_url`
  - `security_controls.py -> security_headers`
- R7 [WI] Mitigate clickjacking with `X-Frame-Options` or CSP `frame-ancestors 'none'`.
  - `security_controls.py -> security_headers`
- AC1 [WI-COMMENT] Finding 1 (protected application shell visibility) is not reproducible and is not implemented as a code change here.
  - Documented as non-actionable based on latest work item comment.
- AC2 [WI-COMMENT] Backend team support is required for upload validation and cookie hardening.
  - Implemented in `security_controls.py`.

## Setup
1. Install Python 3.10 or later.
2. From inside the `104091_4` folder, no package installation is required because this solution uses the Python standard library only.
3. Optional environment variables:
   - `RATE_LIMIT_MAX_REQUESTS` - maximum allowed requests in a window (default `10`)
   - `RATE_LIMIT_WINDOW_SECONDS` - rate-limit window size in seconds (default `60`)
   - `ALLOWED_FILE_EXTENSIONS` - comma-separated allowed extensions (defaults are in code)
   - `ALLOWED_MIME_TYPES` - comma-separated allowed MIME types (defaults are in code)
   - `ENFORCE_HTTPS` - optional integration flag if your middleware uses it
4. Integrate the functions into the target backend endpoints/middleware before persisting uploads or creating queue items.

## How To Use / Run
From inside the generated folder:

```bash
python security_controls.py
```

Expected console result:
- One accepted upload validation result
- One rejected dangerous double-extension upload result
- One accepted payload validation result
- One rejected payload validation result
- Two allowed rate-limit checks and one rejected check
- One secure cookie string
- One HTTPS redirect URL
- One dictionary of security headers

## Inputs And Outputs
### Inputs
- Upload file name, MIME type, and bytes (`UploadRequest`)
- Record creation payload dictionary (`record_name`, `owner_email`, `workflow_type`, optional `description`, optional `priority`)
- Client identity inputs for rate limiting (`user_id`, `ip_address`)
- Cookie name/value for secure auth cookie creation
- Request URL for HTTPS redirect handling

### Outputs
- `ValidationResult` objects for upload, payload, and rate-limit checks
- A `Set-Cookie`-compatible string from `build_auth_cookie`
- A secure HTTPS URL from `build_https_redirect_url`
- A response-header dictionary from `security_headers`

### Example Input
```python
UploadRequest("report.pdf", "application/pdf", b"%PDF-1.7 sample")
```

### Example Output
```python
ValidationResult(ok=True, message='Upload accepted.', details={'extension': '.pdf', 'mime_type': 'application/pdf'})
```

## Configuration
- Allowed extensions and MIME types can be overridden with environment variables.
- Rate-limit thresholds can be tuned with environment variables.
- Cookie lifetime can be set via the `max_age_seconds` argument to `build_auth_cookie`.
- The rate limiter is in-memory in this standalone version; production integration should connect it to a shared distributed store if multiple backend instances are used.

## Errors And Troubleshooting
- `Upload rejected.`
  - Cause: unsupported extension, dangerous double extension, unsupported MIME type, empty file, or signature mismatch.
  - Fix: send only approved file types with matching MIME type and valid file contents.
- `Payload rejected.`
  - Cause: missing required fields, invalid email, script content, unsupported workflow type, or invalid priority.
  - Fix: correct the payload before calling the create endpoint.
- `Rate limit exceeded.`
  - Cause: caller exceeded allowed requests in the configured window.
  - Fix: wait for the retry window or increase limits if business-approved.
- `ValueError` in cookie or redirect helpers.
  - Cause: blank cookie values or invalid URL scheme.
  - Fix: pass valid non-empty values and http/https URLs only.

## Where To Place Each File
- `security_controls.py` -> backend service/security module in the target application (`NEW`)
- `README.md` -> same folder as the code for handoff/reference in SDLC output (`NEW`)

## Next Steps
1. Hook `UploadSecurityService` into upload APIs before storage/queueing.
2. Hook `InputValidationService` into record creation endpoints.
3. Apply `RateLimiter` in the backend request pipeline, keyed by authenticated user and/or IP.
4. Issue cookies through backend auth endpoints using `build_auth_cookie`.
5. Add HTTPS redirect middleware and attach `security_headers()` to responses.
6. If the production backend is clustered, replace the in-memory rate-limiter bucket with a shared store such as Redis.

## Assumptions
- Repo reading failed due to authentication error, so no frontend/backend project classes could be reused safely.
- The story asks for backend support for file validation and cookie hardening; this solution focuses on those backend-enforced controls.
- The first finding about unauthenticated protected-shell visibility is treated as non-actionable because the latest work item comment says it is not reproducible.
- Because no readable repo structure was available, this is delivered as a standalone Python module for integration.

## Inputs Used
- Work item ID: 104091
- Work item link: https://dev.azure.com/ascendionava/AAVA/_sprints/backlog/AAVA%20-%20Data%20Studio/AAVA/PI4/Sprint%207?System.AreaPath=IMS&workitem=104091
- Repo link: https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-fe?path=%2F&version=GBrelease-qe&_a=contents
- Repo read result: failed with authentication error, so no repository files/classes could be inventoried.
- No pasted requirement text was provided.
- No document was provided.

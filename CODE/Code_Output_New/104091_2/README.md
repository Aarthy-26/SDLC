# 104091 - fix medium issue for vapt report

## What This Code Does
This folder contains a standalone backend-oriented Python implementation of the medium-severity VAPT fixes described in the work item. It provides reusable server-side logic to:
- reject dangerous double-extension file uploads,
- validate file signatures and MIME types before processing,
- rate-limit record creation to reduce workflow queue exhaustion,
- enforce server-side input validation even when UI restrictions are bypassed,
- generate secure authentication cookies with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`,
- require HTTPS configuration, and
- return clickjacking-protection headers such as `X-Frame-Options: DENY`.

## How It Works
1. `FileUploadValidator.validate_upload()` checks the uploaded file name, size, extension, dangerous double-extension patterns, declared MIME type, and content signature.
2. `ServerSideInputValidator.validate_record_payload()` validates business input on the server for record creation.
3. `InMemoryRateLimiter.check_and_consume()` throttles repeated requests per subject key to prevent unlimited record creation.
4. `CookieSecurityBuilder.build_auth_cookie()` constructs a secure `Set-Cookie` header suitable for backend authentication responses.
5. `TransportSecurityEnforcer.validate_base_url()` rejects non-HTTPS application URLs.
6. `SecurityHeaderBuilder.build_headers()` returns response headers for clickjacking and HTTPS hardening.
7. `demo()` runs a simple walkthrough using fake sample data so the logic can be seen without any framework dependency.

## Files In This Folder
```text
104091_2/
├── vapt_security_controls.py   # START HERE - complete Python implementation of the VAPT security controls
└── README.md                   # Documentation, setup, requirement mapping, and usage guidance
```

## Requirement Summary
- R1 [WI] Reject dangerous double-extension uploads such as `.exe.pdf` and `.bat.pdf`.
  - Mapped to `vapt_security_controls.py -> FileUploadValidator -> validate_upload`, `_reject_dangerous_double_extension`
- R2 [WI-COMMENT] Validate file signatures (magic bytes) and MIME types on the server before uploaded files are queued or processed.
  - Mapped to `vapt_security_controls.py -> FileUploadValidator -> _detect_magic_type`, `validate_upload`
- R3 [WI] Add rate limiting to prevent unlimited record creation and workflow queue exhaustion.
  - Mapped to `vapt_security_controls.py -> InMemoryRateLimiter -> check_and_consume`
- R4 [WI] Add missing server-side input validation so direct API requests cannot bypass UI restrictions.
  - Mapped to `vapt_security_controls.py -> ServerSideInputValidator -> validate_record_payload`
- R5 [WI][WI-COMMENT] Configure authentication cookies with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
  - Mapped to `vapt_security_controls.py -> CookieSecurityBuilder -> build_auth_cookie`
- R6 [WI] Disable insecure HTTP and enforce HTTPS.
  - Mapped to `vapt_security_controls.py -> TransportSecurityEnforcer -> validate_base_url`
  - Mapped to `vapt_security_controls.py -> SecurityHeaderBuilder -> build_headers`
- R7 [WI] Add clickjacking protection using `X-Frame-Options: DENY` or CSP `frame-ancestors 'none'`.
  - Mapped to `vapt_security_controls.py -> SecurityHeaderBuilder -> build_headers`

Acceptance criteria inferred from the work item description and comments:
- AC1 [WI-COMMENT] Backend validation must happen even if client-side validation is bypassed.
- AC2 [WI-COMMENT] File validation must happen before files are queued or processed.
- AC3 [WI-COMMENT] Cookies must be issued by backend authentication endpoints, not by client-side JavaScript.
- AC4 [WI] Security headers must protect pages from framing and insecure transport.

## Setup
1. Install Python 3.10 or newer.
2. No package installation is required because this solution uses only the Python standard library.
3. Move `vapt_security_controls.py` into the backend security/utilities area of your project.
4. If integrating with a service, configure these environment variable names in your app configuration if needed:
   - `RATE_LIMIT_MAX_REQUESTS`
   - `RATE_LIMIT_WINDOW_SECONDS`
   - `MAX_FILENAME_LENGTH`
   - `MAX_TEXT_FIELD_LENGTH`
5. Wire the module into upload, authentication, and record-creation endpoints before persistence, queueing, or response generation.

## How To Use / Run
From inside the `104091_2` folder:

```bash
python vapt_security_controls.py
```

Optional import-based demo:

```bash
python -c "from vapt_security_controls import demo; demo()"
```

Expected result:
- a safe PDF upload is accepted,
- a sample record payload is validated,
- a sample rate-limit decision is printed,
- a secure `Set-Cookie` header is generated,
- clickjacking and HTTPS headers are shown,
- an HTTPS URL is accepted.

## Inputs And Outputs
### Inputs
- `filename: str` - uploaded file name such as `security_report.pdf`
- `content: bytes` - raw uploaded bytes
- `declared_mime_type: str` - request MIME type such as `application/pdf`
- `subject_key: str` - user or IP identity for rate limiting
- `RecordPayload` fields:
  - `record_name: str`
  - `owner_email: str`
  - `status: str`
  - `priority: int`
  - `source_ip: str`
  - `notes: str`
- `cookie_name: str`, `token_value: str`, `max_age_seconds: int`
- `base_url: str`

### Outputs
- `UploadValidationResult`
- `RateLimitDecision`
- sanitized payload mapping for record creation
- secure `Set-Cookie` header string
- response header dictionary
- validated HTTPS URL string

Example sample values used in code:
- email: `owner@example.test`
- IP: `203.0.113.10`
- URL: `https://example.test/app`

## Configuration
- `max_size_bytes` in `FileUploadValidator` controls the upload size limit.
- `max_filename_length` in `FileUploadValidator` controls allowed file-name length.
- `max_requests` and `window_seconds` in `InMemoryRateLimiter` control the rate-limit threshold.
- `max_text_field_length` in `ServerSideInputValidator` controls notes length.
- `max_age_seconds` in `CookieSecurityBuilder` controls cookie lifetime.

Defaults in this implementation:
- upload size limit: `10 MB`
- rate limit: `10 requests per 60 seconds`
- notes length: `500 characters`
- cookie max age: `3600 seconds`

## Errors And Troubleshooting
- `SecurityValidationError: Dangerous double-extension detected`  
  Cause: file name contains a dangerous intermediate extension such as `.exe.pdf`.  
  Fix: reject the upload and require an allowed single-extension file.
- `SecurityValidationError: Declared MIME ... does not match expected ...`  
  Cause: request MIME does not match allowed policy.  
  Fix: send the correct content type and validate the source file.
- `SecurityValidationError: File signature indicates ...`  
  Cause: file bytes do not match the expected content type.  
  Fix: reject the file before queueing or storage.
- `RateLimitExceededError`  
  Cause: too many requests were submitted in the configured time window.  
  Fix: return HTTP 429 and tell the client when to retry.
- `SecurityValidationError: Only HTTPS URLs are allowed`  
  Cause: app configuration still uses HTTP.  
  Fix: update configuration, reverse proxy, and redirect rules to HTTPS only.

## Where To Place Each File
- `vapt_security_controls.py` -> backend security/utilities module or service layer (`NEW`)
- `README.md` -> same delivery folder as documentation for integration (`NEW`)

## Next Steps
1. Integrate `FileUploadValidator` in the upload API before queue submission.
2. Integrate `InMemoryRateLimiter` in record creation endpoints; for production, replace in-memory storage with Redis or an API gateway limit.
3. Issue auth cookies from backend login/refresh endpoints using `CookieSecurityBuilder`.
4. Add `SecurityHeaderBuilder` output to all protected responses through middleware or filters.
5. Validate deployment configuration with `TransportSecurityEnforcer` and disable HTTP listeners.

## Assumptions
- The Azure DevOps repo could not be read because repo authentication failed, so this solution is standalone.
- The latest work item comment states issue 1 (protected shell visibility) is not reproducible, so no code was added for that item.
- The requirement asks for backend support; therefore the code focuses on backend/server-side controls.
- Because no framework-specific repo code was available, the solution is implemented as framework-neutral Python that can be called from any API layer.

## Inputs Used
- Work item ID: `104091`
- Work item URL: `https://dev.azure.com/ascendionava/AAVA/_sprints/backlog/AAVA%20-%20Data%20Studio/AAVA/PI4/Sprint%207?System.AreaPath=IMS&workitem=104091`
- Repo link: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-fe?path=%2F&version=GBrelease-qe&_a=contents`
- Repo read status: failed due to authentication error, so no repo classes could be reused.
- No pasted requirement text was provided.
- No document was provided.

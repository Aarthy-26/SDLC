# 104091 - fix medium issue for vapt report

## What This Code Does
This folder contains a standalone backend implementation of the medium-severity VAPT fixes that were explicitly identified in the work item. It adds server-side upload validation, rate limiting, backend input validation, secure authentication cookie settings, HTTPS enforcement, and clickjacking protection headers.

The latest actionable work item comment says the frontend-only finding about protected application shell visibility is not reproducible, while the remaining upload and cookie issues require backend implementation. The main code file therefore focuses on the backend/API controls that can be implemented safely without the original repository codebase.

## How It Works
1. The Flask app starts from `vapt_security_controls.py`.
2. `enforce_https()` runs before every request and redirects non-local HTTP traffic to HTTPS.
3. `add_security_headers()` runs after every request and adds `X-Frame-Options: DENY` and `Content-Security-Policy: frame-ancestors 'none'`.
4. `login()` demonstrates backend-issued auth cookies using `set_auth_cookie()` with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
5. `create_record()` calls `RateLimiter.check_and_record()` to limit abusive create requests and `InputValidator.validate_record_payload()` to enforce server-side validation.
6. `upload_file()` calls `FileUploadValidator.validate_upload()` to reject dangerous double-extension files and mismatched MIME/signature uploads.
7. `security_summary()` provides a quick verification endpoint for the enabled controls.

## Files In This Folder
```text
104091_3/
├── vapt_security_controls.py   # START HERE - Flask backend module implementing the required VAPT controls
└── README.md                   # Documentation, setup, usage, requirement mapping, and assumptions
```

## Requirement Summary
- R1 [WI] Reject dangerous double-extension uploads on the backend.
  - `vapt_security_controls.py` -> `FileUploadValidator` -> `validate_upload`
- R2 [WI-COMMENT] Validate file signatures (magic bytes) and MIME types on the backend before processing.
  - `vapt_security_controls.py` -> `FileUploadValidator` -> `_detect_signature`, `validate_upload`
- R3 [WI] Add rate limiting to stop unlimited record creation and queue exhaustion.
  - `vapt_security_controls.py` -> `RateLimiter` -> `check_and_record`
  - `vapt_security_controls.py` -> `create_record`
- R4 [WI] Add server-side input validation so API calls cannot bypass UI restrictions.
  - `vapt_security_controls.py` -> `InputValidator` -> `validate_record_payload`
  - `vapt_security_controls.py` -> `create_record`
- R5 [WI][WI-COMMENT] Configure authentication cookies with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
  - `vapt_security_controls.py` -> `set_auth_cookie`
  - `vapt_security_controls.py` -> `login`
- R6 [WI] Disable insecure HTTP usage and force HTTPS behavior.
  - `vapt_security_controls.py` -> `enforce_https`
- R7 [WI] Protect against clickjacking with `X-Frame-Options: DENY` or CSP `frame-ancestors 'none'`.
  - `vapt_security_controls.py` -> `add_security_headers`
- AC1 [WI-COMMENT] Upload validation must be implemented on the backend because client-side validation can be bypassed.
  - `vapt_security_controls.py` -> `FileUploadValidator`, `upload_file`
- AC2 [WI-COMMENT] Secure cookie attributes must be set by backend auth endpoints.
  - `vapt_security_controls.py` -> `set_auth_cookie`, `login`
- AC3 [WI-COMMENT] Protected shell visibility finding is not reproducible and does not require a backend code change in this delivery.
  - Documented here; no code added for this item.

Conflict resolved:
- The original work item description lists seven issues across frontend and backend, but the latest detailed comment narrows the actionable backend scope by marking the protected shell visibility issue as not reproducible and by explicitly assigning upload validation and secure cookie handling to the backend. This implementation follows the latest comment for backend scope while also addressing the other backend-capable controls listed in the description.

## Setup
1. Use Python 3.10 or newer.
2. From inside the folder, install Flask:
   ```bash
   pip install flask
   ```
3. Optional environment variables:
   - `APP_SECRET_KEY` - application secret for Flask usage.
   - `FORCE_HTTPS` - `true` or `false`; defaults to `true`.
   - `RATE_LIMIT_WINDOW_SECONDS` - rolling time window in seconds; defaults to `60`.
   - `RATE_LIMIT_MAX_REQUESTS` - allowed create requests per client in the window; defaults to `10`.
4. If deployed behind a load balancer or reverse proxy, configure `X-Forwarded-Proto=https` forwarding.
5. No SQL setup is needed for this standalone example.

## How To Use / Run
From inside the `104091_3` folder:

1. Start the server:
   ```bash
   python vapt_security_controls.py
   ```
2. Test login and secure cookie issuance:
   ```bash
   curl -i -X POST http://127.0.0.1:5000/api/auth/login \
     -H "Content-Type: application/json" \
     -d '{"username":"security.user@example.test"}'
   ```
3. Test record creation with validation and rate limiting:
   ```bash
   curl -i -X POST http://127.0.0.1:5000/api/records \
     -H "Content-Type: application/json" \
     -d '{"name":"Quarterly Import","description":"Safe sample payload","priority":"medium","recordCount":5}'
   ```
4. Test upload validation:
   ```bash
   curl -i -X POST http://127.0.0.1:5000/api/uploads \
     -F "file=@sample.pdf;type=application/pdf"
   ```
5. View enabled controls summary:
   ```bash
   curl -i http://127.0.0.1:5000/api/health/security-summary
   ```

Expected result:
- The server starts successfully.
- Login responses contain a `Set-Cookie` header with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
- Invalid record payloads return `400` with validation details.
- Excessive record creation returns `429` with `Retry-After`.
- Dangerous or mismatched uploads return `400`.
- Responses include clickjacking protection headers.

## Inputs And Outputs
### Inputs
- `POST /api/auth/login`
  - JSON body: `{ "username": "security.user@example.test" }`
- `POST /api/records`
  - JSON body:
    ```json
    {
      "name": "Quarterly Import",
      "description": "Safe sample payload",
      "priority": "medium",
      "recordCount": 5
    }
    ```
- `POST /api/uploads`
  - Multipart form-data with field name `file`
- `GET /api/health/security-summary`
  - No input

### Outputs
- Login returns JSON plus a secure auth cookie.
- Record creation returns a created record object or validation/rate-limit errors.
- Uploads return file acceptance confirmation or a rejection message.
- Security summary returns JSON showing the enabled controls.

## Configuration
- `APP_SECRET_KEY`
  - Purpose: Flask secret for app configuration.
  - Default: `development-only-secret`
- `FORCE_HTTPS`
  - Purpose: Enables redirect of non-local HTTP requests to HTTPS.
  - Default: `true`
- `RATE_LIMIT_WINDOW_SECONDS`
  - Purpose: Length of the rolling rate-limit window.
  - Default: `60`
- `RATE_LIMIT_MAX_REQUESTS`
  - Purpose: Maximum create requests per client in the window.
  - Default: `10`

## Errors And Troubleshooting
- `400 Filename is required.`
  - Cause: Upload request had no file name.
  - Fix: Send a multipart request with a real file.
- `400 Dangerous double-extension file names are not allowed.`
  - Cause: Upload used a blocked pattern like `invoice.exe.pdf`.
  - Fix: Upload only safe single-purpose files.
- `400 Declared MIME type does not match the uploaded file content.`
  - Cause: The request MIME type does not match the actual file signature.
  - Fix: Send the correct file and content type.
- `400 Validation failed.`
  - Cause: Record payload did not meet backend validation rules.
  - Fix: Correct `name`, `priority`, or `recordCount` as indicated in `details`.
- `429 Rate limit exceeded. Try again later.`
  - Cause: Too many create requests in the current rolling window.
  - Fix: Wait for the `Retry-After` duration or increase configured limits if justified.
- HTTPS redirect behavior not observed locally.
  - Cause: Localhost requests are intentionally exempt so the sample can run without certificates.
  - Fix: Test from a non-local host or behind a proxy with `X-Forwarded-Proto`.

## Where To Place Each File
| Output file | Place in repo/project at | NEW / MODIFIED |
| --- | --- | --- |
| `vapt_security_controls.py` | Backend API module or service layer handling auth, uploads, and record creation | NEW |
| `README.md` | Same output folder for implementation and handoff documentation | NEW |

## Next Steps
1. Replace the in-memory record store with the real database or queue implementation.
2. Replace the in-memory rate limiter with a distributed store such as Redis for multi-instance deployments.
3. Integrate `set_auth_cookie()` into the actual login/token/refresh endpoints.
4. Extend file allowlists and signature checks to the exact business-approved upload types.
5. Apply the same validation approach to every backend endpoint that currently depends on UI restrictions.

## Assumptions
- Repo reading failed because the provided Azure DevOps repository link returned an authentication error, so no existing classes could be reused safely.
- Flask was selected as a lightweight standalone backend runtime because the work item requires backend/API behavior and no usable repo context was available.
- The latest work item comment has higher priority than the original description where they differ, especially for the “not reproducible” note on the unauthenticated shell issue.
- Localhost is allowed over HTTP for developer convenience; non-local traffic is redirected to HTTPS.
- The standalone sample accepts only PDF, PNG, JPEG, and TXT uploads to demonstrate safe server-side validation.

## Inputs Used
- Work item: `104091` from Azure DevOps
- Pasted text: none
- Doc: none
- Repo link: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-fe?path=%2F&version=GBrelease-qe&_a=contents`
- Repo read status: failed due to authentication error; implementation generated as standalone backend code

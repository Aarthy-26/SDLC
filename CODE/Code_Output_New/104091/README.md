# 104091 - fix medium issue for vapt report

## What This Does
This folder contains a standalone Java 17 HTTP server that demonstrates backend-focused fixes for the medium-severity VAPT items explicitly identified in the work item comments and description. The implementation focuses on:
- rejecting dangerous double-extension file uploads,
- validating uploaded file signatures and MIME types on the server,
- rate limiting record creation to reduce queue exhaustion risk,
- enforcing server-side input validation,
- issuing cookies with secure attributes,
- redirecting HTTP requests to HTTPS intent through configuration-aware behavior,
- adding clickjacking protections with `X-Frame-Options` and CSP `frame-ancestors 'none'`.

It is designed as a standalone deliverable because the repository contents could not be read, so no repo-specific classes could be safely reused.

## Requirement Summary
### Requirements
- **R1 [WI]** Reject dangerous double-extension uploads on the backend.
  - Implemented by `src/security/VaptSecurityServer.java -> UploadHandler -> handle`
- **R2 [WI-COMMENT]** Validate file signatures (magic bytes) and MIME types on the server before files are queued or processed.
  - Implemented by `src/security/VaptSecurityServer.java -> FileValidationService -> validateUpload`
- **R3 [WI]** Add backend rate limiting to prevent unlimited record creation and workflow queue exhaustion.
  - Implemented by `src/security/VaptSecurityServer.java -> RecordHandler -> handle`, `RateLimiter`
- **R4 [WI]** Add missing server-side input validation so UI restrictions cannot be bypassed.
  - Implemented by `src/security/VaptSecurityServer.java -> InputValidationService -> validateRecordRequest`
- **R5 [WI]** Configure cookies securely with `HttpOnly`.
  - Implemented by `src/security/VaptSecurityServer.java -> AuthHandler -> handle`, `SecurityHeadersUtil`
- **R6 [WI-COMMENT]** Backend auth endpoints must issue cookies through `Set-Cookie` with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
  - Implemented by `src/security/VaptSecurityServer.java -> AuthHandler -> handle`
- **R7 [WI]** Prevent insecure communication over HTTP and prefer HTTPS.
  - Implemented by `src/security/VaptSecurityServer.java -> SecurityHeadersUtil -> applyBaseHeaders`, `main`
- **R8 [WI]** Add clickjacking protection using `X-Frame-Options: DENY` or CSP `frame-ancestors 'none'`.
  - Implemented by `src/security/VaptSecurityServer.java -> SecurityHeadersUtil -> applyBaseHeaders`
- **R9 [WI-COMMENT]** The protected shell visibility issue is not reproducible and should not be newly implemented as a feature change.
  - Reflected by omission of unauthenticated shell behavior changes and documented in assumptions.

### Acceptance Criteria
- **AC1 [WI-COMMENT]** Files such as `.exe.pdf` and `.bat.pdf` are rejected.
  - `FileValidationService`
- **AC2 [WI-COMMENT]** Server validates magic bytes and MIME types before processing.
  - `FileValidationService`
- **AC3 [WI]** Record creation is throttled when repeated too quickly.
  - `RateLimiter`
- **AC4 [WI]** Server rejects invalid payloads even if clients bypass UI validation.
  - `InputValidationService`
- **AC5 [WI-COMMENT]** Auth cookies use `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`.
  - `AuthHandler`
- **AC6 [WI]** Security headers include clickjacking protection.
  - `SecurityHeadersUtil`
- **AC7 [WI]** HTTP requests are discouraged or redirected when HTTPS base URL is configured.
  - `main`, `SecurityHeadersUtil`

## Folder Structure
```text
104091/
├── README.md                              # Delivery notes, requirement mapping, setup and usage
└── src/
    └── security/
        └── VaptSecurityServer.java        # Standalone Java server implementing the requested backend security fixes
```

## Where To Place Each File
- `README.md` -> `CODE/Code_Output_New/104091/README.md` **NEW**
- `src/security/VaptSecurityServer.java` -> `CODE/Code_Output_New/104091/src/security/VaptSecurityServer.java` **NEW**

## Setup
1. Install **Java 17+**.
2. Save the folder under the target project or keep it standalone for review.
3. Set optional environment variables:
   - `APP_PORT` - server port, default `8080`
   - `APP_PUBLIC_BASE_URL` - public base URL; use an HTTPS URL in non-local environments
   - `AUTH_COOKIE_NAME` - authentication cookie name, default `AAVA_SESSION`
4. Compile the code:
   ```bash
   javac -d out src/security/VaptSecurityServer.java
   ```
5. Run the server:
   ```bash
   java -cp out security.VaptSecurityServer
   ```

## How To Run
### Start server
```bash
javac -d out src/security/VaptSecurityServer.java && java -cp out security.VaptSecurityServer
```

### Sample requests
#### 1. Create auth cookie
```bash
curl -i -X POST http://localhost:8080/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"reviewer@example.test","password":"Password123!"}'
```

#### 2. Create a rate-limited record
```bash
curl -i -X POST http://localhost:8080/api/records \
  -H "Content-Type: application/json" \
  -d '{"name":"Quarterly Governance Scan","priority":"MEDIUM","ownerEmail":"owner@example.test","description":"Queue one governance workflow item."}'
```

#### 3. Upload a valid PDF signature sample
```bash
printf '%s' '%PDF-demo' > sample.pdf
curl -i -X POST http://localhost:8080/api/upload \
  -H "Content-Type: application/pdf" \
  --data-binary @sample.pdf \
  "http://localhost:8080/api/upload?filename=report.pdf"
```

#### 4. Upload a blocked double-extension file
```bash
printf '%s' 'MZ-malicious-demo' > bad.bin
curl -i -X POST http://localhost:8080/api/upload \
  -H "Content-Type: application/pdf" \
  --data-binary @bad.bin \
  "http://localhost:8080/api/upload?filename=virus.exe.pdf"
```

## Expected Result
- Login returns `200 OK` and a `Set-Cookie` header containing `HttpOnly; Secure; SameSite=Lax; Path=/`.
- Repeated record creation from the same client eventually returns `429 Too Many Requests`.
- Invalid record payloads return `400 Bad Request` with validation messages.
- Dangerous upload names or mismatched MIME/signature combinations return `400 Bad Request`.
- Responses include `X-Frame-Options: DENY` and `Content-Security-Policy: frame-ancestors 'none'`.

## Next Steps
1. Replace the in-memory rate limiter with Redis or the repo's standard distributed cache for multi-instance deployments.
2. Replace the demo login flow with the project's real authentication provider.
3. Plug upload validation into the real file persistence or workflow queue before enqueueing any document.
4. Enforce TLS at the ingress, load balancer, reverse proxy, and application config.
5. If the target repo exposes filters/interceptors/middleware for headers and cookies, migrate the standalone logic into those components.

## Assumptions
- **ASSUMPTION: not found in repo** No repo classes could be reused because both Azure DevOps repo reads failed with authentication errors.
- **ASSUMPTION: not found in repo** A standalone Java implementation is acceptable because backend security changes were explicitly required and repo contents were unavailable.
- The work item did not provide exact API contracts, so demonstration endpoints were created for login, record creation, and upload validation.
- The comment stating the protected shell visibility issue is not reproducible takes precedence over the broader story description for that item.
- HTTPS redirection is demonstrated through configuration-aware response behavior and security guidance; a production reverse proxy should terminate TLS.

## Inputs Used
- Work item: `104091`
- Repo links attempted:
  - `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-reporting?path=%2F&version=GBrelease-qe&_a=contents`
  - `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-fe?path=%2F&version=GBrelease-qe&_a=contents`
- Docs: No doc given
- Notes:
  - Work item comments were used, including the later correction that issue 1 was not reproducible.
  - Both repo reads failed due to Azure DevOps authentication errors, so repo inventory and reuse could not be completed.

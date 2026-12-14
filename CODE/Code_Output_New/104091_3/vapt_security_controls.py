"""
User Story     : 104091 - fix medium issue for vapt report
Version        : 104091_3   (CODE/Code_Output_New/104091_3/vapt_security_controls.py)
File           : vapt_security_controls.py - Flask middleware and endpoints that implement backend VAPT security controls
Requirements Covered :
  - R1 [WI] Reject dangerous double-extension uploads and validate MIME/signature -> FileUploadValidator.validate_upload
  - R2 [WI-COMMENT] Validate magic bytes and MIME type server-side before processing -> FileUploadValidator._detect_signature / validate_upload
  - R3 [WI] Apply rate limiting to record creation and workflow queue style requests -> RateLimiter.check_and_record / create_record
  - R4 [WI] Enforce server-side input validation for record creation -> InputValidator.validate_record_payload / create_record
  - R5 [WI][WI-COMMENT] Issue secure cookies with HttpOnly, Secure, SameSite=Lax, Path=/ -> set_auth_cookie / login
  - R6 [WI] Disable insecure HTTP usage by redirecting to HTTPS and rejecting insecure non-local requests -> enforce_https
  - R7 [WI] Add clickjacking protection headers -> add_security_headers
  - AC1 [WI-COMMENT] Backend implementation is required for upload validation -> FileUploadValidator / upload_file
  - AC2 [WI-COMMENT] Backend implementation is required for secure cookie attributes -> set_auth_cookie / login
  - AC3 [WI-COMMENT] Finding #1 is not reproducible; do not add unauthenticated shell logic changes -> documented in README and unchanged in code
Where To Put This File : Place in the backend service layer or API project as a new Flask module for security controls. In a repo-backed implementation, this belongs beside the API entry points because it provides request validation, response hardening, cookie handling, and upload protection.
Before You Run :
  1. Use Python 3.10 or newer.
  2. Install Flask with: pip install flask
  3. Optionally set environment variables: APP_SECRET_KEY, FORCE_HTTPS, RATE_LIMIT_WINDOW_SECONDS, RATE_LIMIT_MAX_REQUESTS
  4. If deploying behind a reverse proxy or load balancer, make sure it forwards X-Forwarded-Proto=https.
  5. No database setup is required for this standalone demonstration because records are stored in memory only.
How To Run     : python vapt_security_controls.py
Expected Result: A local Flask server starts on port 5000 with protected upload, login, and record-creation endpoints that enforce the requested security controls.
Next Steps     : Wire the validator, limiter, and security header hooks into the real backend API endpoints; replace the in-memory stores with production persistence and distributed rate limiting; integrate the cookie issuer with the real authentication flow.
Assumptions    :
  - ASSUMPTION: not found in repo because repo read failed with authentication error, so a standalone Flask implementation is provided.
  - ASSUMPTION: The backend changes requested in the latest work item comment are the highest-priority actionable scope.
  - ASSUMPTION: HTTPS is enforced for non-local requests while localhost remains allowed for development.
  - ASSUMPTION: Allowed upload types are limited to PDF, PNG, JPEG, and TXT for safe demonstration and can be extended in production.
"""

from __future__ import annotations

import io
import os
import re
import time
from dataclasses import dataclass
from threading import Lock
from typing import Dict, List, Optional, Tuple

from flask import Flask, jsonify, make_response, redirect, request


# -----------------------------------------------------------------------------
# Step 1: application setup
# -----------------------------------------------------------------------------

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("APP_SECRET_KEY", "development-only-secret")
app.config["FORCE_HTTPS"] = os.getenv("FORCE_HTTPS", "true").strip().lower() in {"1", "true", "yes", "on"}
app.config["RATE_LIMIT_WINDOW_SECONDS"] = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
app.config["RATE_LIMIT_MAX_REQUESTS"] = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "10"))


# In-memory stores are sufficient for a standalone example and keep this file runnable.
IN_MEMORY_RECORDS: List[dict] = []
RATE_LIMIT_BUCKETS: Dict[str, List[float]] = {}
RATE_LIMIT_LOCK = Lock()


@dataclass(frozen=True)
class AllowedFileType:
    """
    Defines one safe upload type.

    Why it exists:
        R1/AC1 require backend upload validation that cannot rely on UI rules.

    Inputs:
        extension, MIME type, and file signature prefix.

    Output:
        Immutable configuration record used by FileUploadValidator.

    Errors raised:
        None directly.
    """

    extension: str
    mime_type: str
    signature_prefix: bytes


class FileUploadValidator:
    """
    Validates uploaded files on the server before they are accepted.

    Why it exists:
        R1 and R2 require rejection of dangerous double extensions and validation
        of MIME type and magic bytes on the backend.

    Inputs:
        Original filename, declared MIME type, and file bytes.

    Output:
        Tuple(bool, str) indicating whether the upload is valid and why.

    Errors raised:
        None; validation errors are returned as messages for API responses.
    """

    _allowed_types: Tuple[AllowedFileType, ...] = (
        AllowedFileType("pdf", "application/pdf", b"%PDF"),
        AllowedFileType("png", "image/png", b"\x89PNG"),
        AllowedFileType("jpg", "image/jpeg", b"\xff\xd8\xff"),
        AllowedFileType("jpeg", "image/jpeg", b"\xff\xd8\xff"),
        AllowedFileType("txt", "text/plain", b""),
    )

    _dangerous_extensions = {
        "exe",
        "bat",
        "cmd",
        "com",
        "js",
        "jar",
        "msi",
        "ps1",
        "sh",
        "php",
        "asp",
        "aspx",
        "jsp",
        "dll",
        "scr",
    }

    @classmethod
    def validate_upload(cls, filename: str, content_type: str, file_bytes: bytes) -> Tuple[bool, str]:
        """
        Enforces backend upload rules before the file is processed.

        Why it exists:
            R1/R2 and AC1 explicitly call for server-side validation because client-side
            checks can be bypassed.

        Inputs:
            filename: original file name from the upload request.
            content_type: MIME type declared in the request.
            file_bytes: raw uploaded content.

        Output:
            (is_valid, message) used by the upload endpoint.

        Errors raised:
            None; invalid conditions are returned as a rejection message.
        """

        # R1: reject empty names and empty files to prevent unsafe or meaningless uploads.
        if not filename or not filename.strip():
            return False, "Filename is required."
        if not file_bytes:
            return False, "Uploaded file is empty."

        normalized_name = filename.strip().lower()
        parts = [part for part in normalized_name.split(".") if part]

        # R1: reject files without a usable single extension.
        if len(parts) < 2:
            return False, "File must include a valid extension."

        final_extension = parts[-1]
        prior_extensions = set(parts[:-1])

        # R1: reject dangerous double-extension patterns such as .exe.pdf or .bat.pdf.
        if prior_extensions.intersection(cls._dangerous_extensions):
            return False, "Dangerous double-extension file names are not allowed."

        allowed_by_extension = [item for item in cls._allowed_types if item.extension == final_extension]
        if not allowed_by_extension:
            return False, f"Extension '.{final_extension}' is not allowed."

        detected_type = cls._detect_signature(file_bytes, final_extension)
        if detected_type is None:
            return False, "File signature does not match an allowed file type."

        # R2: compare detected type, final extension, and declared MIME type to stop content-type spoofing.
        if detected_type.extension != final_extension:
            return False, "File extension does not match file signature."

        normalized_content_type = (content_type or "").split(";")[0].strip().lower()
        if normalized_content_type and normalized_content_type != detected_type.mime_type:
            return False, "Declared MIME type does not match the uploaded file content."

        return True, "File passed server-side validation."

    @classmethod
    def _detect_signature(cls, file_bytes: bytes, final_extension: str) -> Optional[AllowedFileType]:
        """
        Detects a file type from magic bytes and extension rules.

        Why it exists:
            R2 requires validation of file signatures, not just the filename.

        Inputs:
            file_bytes: raw uploaded bytes.
            final_extension: extension found at the end of the filename.

        Output:
            Matching AllowedFileType or None.

        Errors raised:
            None.
        """

        for allowed_type in cls._allowed_types:
            if allowed_type.extension != final_extension:
                continue

            # TXT files do not have a stable universal signature, so validate as decodable plain text.
            if allowed_type.extension == "txt":
                try:
                    file_bytes.decode("utf-8")
                    return allowed_type
                except UnicodeDecodeError:
                    return None

            if file_bytes.startswith(allowed_type.signature_prefix):
                return allowed_type

        return None


class RateLimiter:
    """
    Applies per-client request throttling to sensitive create operations.

    Why it exists:
        R3 requires limiting record creation so attackers cannot exhaust workflow queues.

    Inputs:
        client key, current timestamp, max requests, and window size.

    Output:
        Tuple(bool, retry_after_seconds).

    Errors raised:
        None.
    """

    @staticmethod
    def check_and_record(client_key: str, now: float, max_requests: int, window_seconds: int) -> Tuple[bool, int]:
        """
        Records the current request if the client is still inside the allowed threshold.

        Why it exists:
            R3 asks for rate limiting on unlimited record creation behavior.

        Inputs:
            client_key: IP or authenticated identity.
            now: current epoch timestamp.
            max_requests: number of requests allowed in the window.
            window_seconds: rolling window size.

        Output:
            (allowed, retry_after_seconds).

        Errors raised:
            None.
        """

        with RATE_LIMIT_LOCK:
            request_times = RATE_LIMIT_BUCKETS.setdefault(client_key, [])

            # R3: keep only timestamps still inside the rolling window.
            valid_after = now - window_seconds
            request_times[:] = [entry for entry in request_times if entry > valid_after]

            if len(request_times) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - request_times[0])))
                return False, retry_after

            request_times.append(now)
            return True, 0


class InputValidator:
    """
    Performs server-side validation for record creation payloads.

    Why it exists:
        R4 requires backend validation so API callers cannot bypass UI restrictions.

    Inputs:
        JSON payload from a create-record request.

    Output:
        Tuple(bool, errors) where errors is a field-to-message mapping.

    Errors raised:
        None.
    """

    _name_pattern = re.compile(r"^[A-Za-z0-9 _.-]{3,100}$")
    _allowed_priorities = {"low", "medium", "high"}

    @classmethod
    def validate_record_payload(cls, payload: dict) -> Tuple[bool, Dict[str, str]]:
        """
        Validates required fields, lengths, formats, and controlled values.

        Why it exists:
            R4 requires server-side enforcement of the same business restrictions users see in the UI.

        Inputs:
            payload: parsed JSON object.

        Output:
            (is_valid, errors) for use by the create endpoint.

        Errors raised:
            None.
        """

        errors: Dict[str, str] = {}

        if not isinstance(payload, dict):
            return False, {"body": "Request body must be a JSON object."}

        name = payload.get("name")
        description = payload.get("description")
        priority = payload.get("priority")
        record_count = payload.get("recordCount")

        # R4: validate name presence, type, length, and safe character set.
        if not isinstance(name, str) or not name.strip():
            errors["name"] = "name is required and must be a non-empty string."
        elif not cls._name_pattern.fullmatch(name.strip()):
            errors["name"] = "name must be 3-100 characters and contain only letters, numbers, spaces, underscore, dot, or dash."

        # R4: validate optional description length if supplied.
        if description is not None:
            if not isinstance(description, str):
                errors["description"] = "description must be a string when provided."
            elif len(description.strip()) > 500:
                errors["description"] = "description must be 500 characters or fewer."

        # R4: enforce controlled values rather than trusting the client.
        if priority not in cls._allowed_priorities:
            errors["priority"] = "priority must be one of: low, medium, high."

        # R4: limit record count to prevent abuse and queue pressure even before rate limiting is hit.
        if not isinstance(record_count, int):
            errors["recordCount"] = "recordCount is required and must be an integer."
        elif record_count < 1 or record_count > 100:
            errors["recordCount"] = "recordCount must be between 1 and 100."

        return len(errors) == 0, errors


def get_client_identifier() -> str:
    """
    Returns a stable client identifier for rate limiting.

    Why it exists:
        R3 needs a per-client key so repeated create requests can be throttled.

    Inputs:
        Current request headers and remote address.

    Output:
        Client identifier string.

    Errors raised:
        None.
    """

    # Prefer a forwarded IP when running behind a trusted proxy; otherwise fall back to remote_addr.
    forwarded_for = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return forwarded_for or request.remote_addr or "anonymous-client"


def is_local_request() -> bool:
    """
    Detects whether the current request comes from a local development environment.

    Why it exists:
        R6 requires HTTPS enforcement, but local HTTP is usually needed for developer startup.

    Inputs:
        Request host and remote address.

    Output:
        True for localhost / loopback requests.

    Errors raised:
        None.
    """

    host = (request.host or "").split(":")[0].lower()
    remote_addr = (request.remote_addr or "").strip()
    return host in {"localhost", "127.0.0.1"} or remote_addr in {"127.0.0.1", "::1"}


@app.before_request
def enforce_https():
    """
    Enforces secure transport for non-local requests.

    Why it exists:
        R6 requires the application to stop serving insecure HTTP traffic.

    Inputs:
        Current incoming request.

    Output:
        Redirect response to HTTPS when needed, otherwise None.

    Errors raised:
        None directly; clients receive an HTTP redirect.
    """

    if not app.config["FORCE_HTTPS"]:
        return None

    # R6: allow localhost HTTP so the standalone sample can run without certificates.
    if is_local_request():
        return None

    request_scheme = request.headers.get("X-Forwarded-Proto", request.scheme).lower()
    if request_scheme != "https":
        secure_url = request.url.replace("http://", "https://", 1)
        return redirect(secure_url, code=308)

    return None


@app.after_request
def add_security_headers(response):
    """
    Adds response headers that reduce browser-based attack surface.

    Why it exists:
        R7 requires clickjacking protection, and R6/R5 benefit from standard hardening headers.

    Inputs:
        Outgoing Flask response object.

    Output:
        Modified response with security headers.

    Errors raised:
        None.
    """

    # R7: deny framing entirely to block clickjacking attacks.
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"

    # Supporting hardening for secure transport and content sniffing prevention.
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if app.config["FORCE_HTTPS"]:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


def set_auth_cookie(response, token_value: str) -> None:
    """
    Issues an authentication cookie with secure backend-controlled attributes.

    Why it exists:
        R5 and AC2 explicitly require HttpOnly, Secure, SameSite=Lax, and Path=/ on auth cookies.

    Inputs:
        response: Flask response being returned to the client.
        token_value: opaque token string.

    Output:
        None; mutates the response cookie headers.

    Errors raised:
        None.
    """

    # R5: backend must issue the cookie so HttpOnly can actually be enforced.
    response.set_cookie(
        key="auth_token",
        value=token_value,
        httponly=True,
        secure=True,
        samesite="Lax",
        path="/",
        max_age=3600,
    )


@app.route("/api/auth/login", methods=["POST"])
def login():
    """
    Demonstration login endpoint that returns a secure HttpOnly auth cookie.

    Why it exists:
        R5/AC2 require backend auth endpoints to emit secure cookies with the right attributes.

    Inputs:
        JSON body with username.

    Output:
        200 response with Set-Cookie header.

    Errors raised:
        Returns 400 for malformed input.
    """

    body = request.get_json(silent=True) or {}
    username = body.get("username")

    if not isinstance(username, str) or not username.strip():
        return jsonify({"error": "username is required."}), 400

    # This is a fake token for demonstration only. Real systems should issue a signed or stored session token.
    token_value = f"token-for-{username.strip().lower()}"
    response = make_response(jsonify({"message": "Login successful."}), 200)
    set_auth_cookie(response, token_value)
    return response


@app.route("/api/records", methods=["POST"])
def create_record():
    """
    Creates a record only after server-side validation and rate limiting succeed.

    Why it exists:
        R3 and R4 require create operations to be throttled and validated on the backend.

    Inputs:
        JSON body containing name, description, priority, and recordCount.

    Output:
        201 with created record data, or 400/429 on validation or rate-limit failure.

    Errors raised:
        API errors are returned as JSON responses rather than Python exceptions.
    """

    # ---- Step 1: enforce per-client throttling before doing expensive work ----
    client_key = get_client_identifier()
    allowed, retry_after = RateLimiter.check_and_record(
        client_key=client_key,
        now=time.time(),
        max_requests=app.config["RATE_LIMIT_MAX_REQUESTS"],
        window_seconds=app.config["RATE_LIMIT_WINDOW_SECONDS"],
    )
    if not allowed:
        response = jsonify({"error": "Rate limit exceeded. Try again later."})
        response.status_code = 429
        response.headers["Retry-After"] = str(retry_after)
        return response

    # ---- Step 2: validate the request payload on the server ----
    payload = request.get_json(silent=True)
    is_valid, errors = InputValidator.validate_record_payload(payload)
    if not is_valid:
        return jsonify({"error": "Validation failed.", "details": errors}), 400

    # ---- Step 3: create the record after all controls have passed ----
    record = {
        "id": len(IN_MEMORY_RECORDS) + 1,
        "name": payload["name"].strip(),
        "description": (payload.get("description") or "").strip(),
        "priority": payload["priority"],
        "recordCount": payload["recordCount"],
        "createdByClient": client_key,
    }
    IN_MEMORY_RECORDS.append(record)
    return jsonify({"message": "Record created successfully.", "record": record}), 201


@app.route("/api/uploads", methods=["POST"])
def upload_file():
    """
    Accepts an uploaded file only if the server-side validator approves it.

    Why it exists:
        R1/R2 and AC1 require backend upload validation independent of UI restrictions.

    Inputs:
        multipart/form-data with a file field named 'file'.

    Output:
        200 for accepted files, 400 for rejected uploads.

    Errors raised:
        API errors are returned as JSON responses.
    """

    if "file" not in request.files:
        return jsonify({"error": "file is required in multipart form-data."}), 400

    uploaded_file = request.files["file"]
    file_bytes = uploaded_file.read()

    is_valid, message = FileUploadValidator.validate_upload(
        filename=uploaded_file.filename or "",
        content_type=uploaded_file.content_type or "",
        file_bytes=file_bytes,
    )
    if not is_valid:
        return jsonify({"error": message}), 400

    # In the standalone sample we do not persist the file; we prove validation and acceptance only.
    return jsonify(
        {
            "message": "File accepted after server-side validation.",
            "filename": uploaded_file.filename,
            "size": len(file_bytes),
        }
    ), 200


@app.route("/api/health/security-summary", methods=["GET"])
def security_summary():
    """
    Returns a compact summary of the enabled security controls.

    Why it exists:
        Support for R1-R7 by making the standalone example easy to verify manually.

    Inputs:
        None.

    Output:
        JSON list of active controls.

    Errors raised:
        None.
    """

    return jsonify(
        {
            "controls": {
                "uploadValidation": True,
                "fileSignatureValidation": True,
                "rateLimiting": True,
                "serverSideInputValidation": True,
                "secureCookieAttributes": ["HttpOnly", "Secure", "SameSite=Lax", "Path=/"],
                "httpsEnforced": app.config["FORCE_HTTPS"],
                "clickjackingProtection": ["X-Frame-Options: DENY", "CSP frame-ancestors 'none'"]
            }
        }
    )


# -----------------------------------------------------------------------------
# Step 2: standalone entry point
# -----------------------------------------------------------------------------

if __name__ == "__main__":
    # Local development intentionally binds to localhost so the HTTP exception for local runs remains safe.
    app.run(host="127.0.0.1", port=5000, debug=False)

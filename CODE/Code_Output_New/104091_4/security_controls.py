"""
User Story     : 104091 - fix medium issue for vapt report
Version        : 104091_4   (CODE/Code_Output_New/104091_4/security_controls.py)
File           : security_controls.py - Implements secure upload validation, input validation, rate limiting, and security header/cookie helpers
Requirements Covered :
  - R1 [WI] Reject dangerous double-extension uploads and validate MIME/signature -> UploadSecurityService.validate_upload
  - R2 [WI-COMMENT] Validate magic bytes and MIME type on server before queue/processing -> UploadSecurityService.validate_upload
  - R3 [WI] Enforce rate limiting on record creation / workflow queue operations -> RateLimiter.check_and_consume
  - R4 [WI] Enforce server-side input validation beyond UI restrictions -> InputValidationService.validate_record_payload
  - R5 [WI][WI-COMMENT] Issue authentication cookies with HttpOnly, Secure, SameSite=Lax, Path=/ -> build_auth_cookie
  - R6 [WI] Disable insecure HTTP usage by redirecting to HTTPS and indicating secure transport intent -> build_https_redirect_url / security_headers
  - R7 [WI] Prevent clickjacking via X-Frame-Options / CSP frame-ancestors -> security_headers
Where To Put This File : Place in the backend service layer or shared security/util module of the target project because it contains the backend-enforced controls requested by the story.
Before You Run :
  1. Use Python 3.10 or later.
  2. No third-party packages are required; this file uses only the Python standard library.
  3. Set optional environment variables if you want runtime configuration: RATE_LIMIT_MAX_REQUESTS, RATE_LIMIT_WINDOW_SECONDS, ALLOWED_FILE_EXTENSIONS, ALLOWED_MIME_TYPES, ENFORCE_HTTPS.
  4. If integrating with an API, call the validation methods before queueing uploads or creating records, and add the returned security headers/cookie to HTTP responses.
How To Run     : python security_controls.py
Expected Result: The script prints a small demonstration showing accepted/rejected uploads, payload validation, rate limit behavior, generated cookie attributes, and recommended headers.
Next Steps     : Wire UploadSecurityService into file upload endpoints, RateLimiter into record-create endpoints, InputValidationService into request DTO validation, and apply security_headers/build_auth_cookie in backend responses and middleware.
Assumptions    :
  - ASSUMPTION: repo could not be read due to authentication failure, so this is a standalone backend-focused implementation.
  - ASSUMPTION: authentication cookies are issued by a backend login/token/refresh endpoint that can append Set-Cookie headers.
  - ASSUMPTION: upload validation must happen before files are persisted, queued, or processed.
"""

from __future__ import annotations

# ---- Standard library imports used for standalone backend-safe controls ----
import hashlib
import ipaddress
import os
import re
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


# ---- Section 1: constants and reusable configuration ----

# R1/R2: only business-approved document/image extensions are allowed.
DEFAULT_ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".txt", ".csv", ".json"}

# R2: MIME types are validated on the server and must match the allowed list.
DEFAULT_ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "text/plain",
    "text/csv",
    "application/json",
}

# R2: simple magic-byte checks for the file formats explicitly supported here.
FILE_SIGNATURES: Dict[str, Sequence[bytes]] = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".json": (b"{", b"["),
    ".txt": tuple(),
    ".csv": tuple(),
}

# R1: block dangerous executable/script extensions even when hidden behind a second extension.
DANGEROUS_EXTENSIONS = {
    ".exe", ".dll", ".bat", ".cmd", ".com", ".msi", ".sh", ".bash", ".ps1", ".vbs", ".js", ".jar", ".scr"
}

# R4: server-side text validation allows common business characters but blocks script tags / unsafe control chars.
SAFE_TEXT_PATTERN = re.compile(r"^[A-Za-z0-9 _.,@:/#\-]{1,200}$")
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _csv_env_set(env_name: str, default_values: Iterable[str]) -> set[str]:
    """
    Build a normalized set from comma-separated environment configuration.

    Why it exists:
        Support for R1/R2/R3 so teams can tune allowed types and rate limits without changing code.

    Inputs:
        env_name: Name of the environment variable to read.
        default_values: Fallback values when the env var is absent.

    Output:
        A lower-cased set of trimmed items.

    Errors:
        None. Invalid/blank values are ignored safely.
    """
    raw = os.getenv(env_name, "")
    if not raw.strip():
        return {item.lower().strip() for item in default_values}
    return {item.lower().strip() for item in raw.split(",") if item.strip()}


@dataclass(frozen=True)
class UploadRequest:
    """
    Represent one uploaded file for backend validation.

    Why it exists:
        R1/R2 require the backend to validate file name, extension, MIME type, and bytes before processing.

    Inputs:
        filename: Original client-provided file name.
        mime_type: Content type seen by the server.
        content: Raw uploaded bytes.

    Output:
        Immutable request data used by UploadSecurityService.

    Errors:
        Validation errors are raised by service methods, not by this data class.
    """

    filename: str
    mime_type: str
    content: bytes


@dataclass(frozen=True)
class ValidationResult:
    """
    Standard success/failure result returned by service methods.

    Why it exists:
        Keeps backend integration simple and consistent for R1-R4.

    Inputs:
        ok: Whether validation passed.
        message: Human-readable validation result.
        details: Optional structured reasons.

    Output:
        Result object that callers can translate to HTTP responses.

    Errors:
        None.
    """

    ok: bool
    message: str
    details: Dict[str, str] = field(default_factory=dict)


class SecurityValidationError(ValueError):
    """
    Error raised when security validation fails.

    Why it exists:
        Makes R1-R4 integration explicit for API handlers that need to reject unsafe requests.
    """


class UploadSecurityService:
    """
    Validate uploaded files on the server before they are queued, stored, or processed.

    Why it exists:
        Implements R1 and R2 from the work item and backend comment by rejecting dangerous double extensions,
        checking allowed extensions, checking MIME types, and validating file signatures (magic bytes).
    """

    def __init__(self, allowed_extensions: Optional[Iterable[str]] = None, allowed_mime_types: Optional[Iterable[str]] = None) -> None:
        self.allowed_extensions = {ext.lower() for ext in (allowed_extensions or _csv_env_set("ALLOWED_FILE_EXTENSIONS", DEFAULT_ALLOWED_EXTENSIONS))}
        self.allowed_mime_types = {mime.lower() for mime in (allowed_mime_types or _csv_env_set("ALLOWED_MIME_TYPES", DEFAULT_ALLOWED_MIME_TYPES))}

    def validate_upload(self, upload: UploadRequest) -> ValidationResult:
        """
        Validate a file upload using file name, MIME type, and magic bytes.

        Why it exists:
            R1/R2 require backend-only enforcement so direct API calls cannot bypass UI restrictions.

        Inputs:
            upload: Uploaded file metadata and content.

        Output:
            ValidationResult with success/failure details.

        Errors:
            SecurityValidationError if the caller wants exception-driven flow via assert_valid_upload.
        """
        normalized_name = upload.filename.strip()
        if not normalized_name:
            return ValidationResult(False, "Upload rejected.", {"filename": "File name is required."})

        parts = self._split_extensions(normalized_name)
        if not parts:
            return ValidationResult(False, "Upload rejected.", {"extension": "File extension is required."})

        final_extension = parts[-1]

        # R1: reject double-extension uploads when any earlier extension is dangerous.
        dangerous_chain = [part for part in parts[:-1] if part in DANGEROUS_EXTENSIONS]
        if dangerous_chain:
            return ValidationResult(
                False,
                "Upload rejected.",
                {"extension": f"Dangerous double extension detected: {' '.join(dangerous_chain)} before {final_extension}."},
            )

        # R1/R2: only approved final extensions are accepted.
        if final_extension not in self.allowed_extensions:
            return ValidationResult(False, "Upload rejected.", {"extension": f"Extension {final_extension} is not allowed."})

        normalized_mime = upload.mime_type.strip().lower()
        if normalized_mime not in self.allowed_mime_types:
            return ValidationResult(False, "Upload rejected.", {"mime_type": f"MIME type {normalized_mime or '<empty>'} is not allowed."})

        # R2: validate magic bytes where a signature exists.
        if not self._matches_signature(final_extension, upload.content):
            return ValidationResult(False, "Upload rejected.", {"signature": f"File content does not match expected signature for {final_extension}."})

        # R2: reject empty files to avoid meaningless queue exhaustion and malformed uploads.
        if len(upload.content) == 0:
            return ValidationResult(False, "Upload rejected.", {"content": "Empty files are not allowed."})

        return ValidationResult(True, "Upload accepted.", {"extension": final_extension, "mime_type": normalized_mime})

    def assert_valid_upload(self, upload: UploadRequest) -> None:
        """
        Raise an exception when upload validation fails.

        Why it exists:
            Lets API handlers stop processing immediately for R1/R2.
        """
        result = self.validate_upload(upload)
        if not result.ok:
            raise SecurityValidationError(f"{result.message} {result.details}")

    @staticmethod
    def _split_extensions(filename: str) -> List[str]:
        """
        Split a file name into ordered lower-cased extensions.

        Why it exists:
            R1 specifically requires detection of dangerous double extensions like .exe.pdf.
        """
        base_parts = filename.lower().split(".")
        if len(base_parts) <= 1:
            return []
        return [f".{part}" for part in base_parts[1:] if part]

    @staticmethod
    def _matches_signature(extension: str, content: bytes) -> bool:
        """
        Compare file bytes with known signatures for supported formats.

        Why it exists:
            R2 requires magic-byte validation before the file is queued or processed.
        """
        signatures = FILE_SIGNATURES.get(extension, tuple())
        if not signatures:
            # Text-like files do not have stable magic bytes, so allow them after the other checks.
            return True
        return any(content.startswith(signature) for signature in signatures)


class InputValidationService:
    """
    Perform backend validation for record creation payloads.

    Why it exists:
        Implements R4 so direct API access cannot bypass frontend-only restrictions.
    """

    REQUIRED_FIELDS = ("record_name", "owner_email", "workflow_type")
    ALLOWED_WORKFLOW_TYPES = {"standard", "priority", "bulk"}

    def validate_record_payload(self, payload: Dict[str, object]) -> ValidationResult:
        """
        Validate required fields, lengths, format, and value ranges.

        Why it exists:
            R4 requires server-side validation to enforce the same and stronger rules than the UI.

        Inputs:
            payload: Request body for record creation.

        Output:
            ValidationResult describing whether the payload is safe and valid.

        Errors:
            SecurityValidationError when using assert_valid_record_payload.
        """
        details: Dict[str, str] = {}

        # R4: every required field must be present and meaningful.
        for field_name in self.REQUIRED_FIELDS:
            value = payload.get(field_name)
            if not isinstance(value, str) or not value.strip():
                details[field_name] = f"{field_name} is required."

        if details:
            return ValidationResult(False, "Payload rejected.", details)

        record_name = str(payload["record_name"]).strip()
        owner_email = str(payload["owner_email"]).strip()
        workflow_type = str(payload["workflow_type"]).strip().lower()
        description = str(payload.get("description", "")).strip()
        priority = int(payload.get("priority", 3))

        # R4: validate allowed business text shape and block obvious script injection attempts.
        if not SAFE_TEXT_PATTERN.fullmatch(record_name):
            details["record_name"] = "record_name contains unsupported characters or length > 200."
        if description and not SAFE_TEXT_PATTERN.fullmatch(description):
            details["description"] = "description contains unsupported characters or length > 200."
        if "<script" in record_name.lower() or "<script" in description.lower():
            details["script"] = "HTML/script content is not allowed."

        # R4: validate email format server-side.
        if not EMAIL_PATTERN.fullmatch(owner_email):
            details["owner_email"] = "owner_email must be a valid email address."

        # R4: allow only known workflow types.
        if workflow_type not in self.ALLOWED_WORKFLOW_TYPES:
            details["workflow_type"] = f"workflow_type must be one of {sorted(self.ALLOWED_WORKFLOW_TYPES)}."

        # R4: constrain priority to a safe business range.
        if priority < 1 or priority > 5:
            details["priority"] = "priority must be between 1 and 5."

        return ValidationResult(not details, "Payload accepted." if not details else "Payload rejected.", details)

    def assert_valid_record_payload(self, payload: Dict[str, object]) -> None:
        """
        Raise an exception when record payload validation fails.

        Why it exists:
            Simplifies API endpoint handling for R4.
        """
        result = self.validate_record_payload(payload)
        if not result.ok:
            raise SecurityValidationError(f"{result.message} {result.details}")


class RateLimiter:
    """
    In-memory fixed-window rate limiter for record creation and queue submissions.

    Why it exists:
        Implements R3 by limiting how many create/queue actions one caller can perform in a time window.
    """

    def __init__(self, max_requests: Optional[int] = None, window_seconds: Optional[int] = None) -> None:
        self.max_requests = max_requests or int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "10"))
        self.window_seconds = window_seconds or int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
        self._buckets: Dict[str, List[float]] = {}

    def check_and_consume(self, client_identifier: str, now: Optional[float] = None) -> ValidationResult:
        """
        Consume one request token if the caller is still within the limit.

        Why it exists:
            R3 requires the backend to stop unlimited record creation / queue exhaustion.

        Inputs:
            client_identifier: Stable key such as user ID, API key ID, or sanitized IP.
            now: Optional timestamp for deterministic testing/integration.

        Output:
            ValidationResult describing whether the action may proceed.

        Errors:
            None.
        """
        timestamp = now if now is not None else time.time()
        bucket = self._buckets.setdefault(client_identifier, [])

        # R3: remove entries that are outside the active rate limit window.
        window_start = timestamp - self.window_seconds
        bucket[:] = [entry for entry in bucket if entry > window_start]

        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(bucket[0] + self.window_seconds - timestamp))
            return ValidationResult(
                False,
                "Rate limit exceeded.",
                {"retry_after_seconds": str(retry_after), "limit": str(self.max_requests), "window_seconds": str(self.window_seconds)},
            )

        bucket.append(timestamp)
        remaining = self.max_requests - len(bucket)
        return ValidationResult(True, "Request allowed.", {"remaining": str(remaining), "window_seconds": str(self.window_seconds)})


def build_auth_cookie(cookie_name: str, cookie_value: str, max_age_seconds: int = 3600) -> str:
    """
    Build a secure authentication cookie string for Set-Cookie headers.

    Why it exists:
        Implements R5 and the backend comment requiring HttpOnly, Secure, SameSite=Lax, and Path=/.

    Inputs:
        cookie_name: Cookie name to emit.
        cookie_value: Cookie value to emit.
        max_age_seconds: Cookie lifetime.

    Output:
        A Set-Cookie-compatible string.

    Errors:
        ValueError for blank cookie names or values.
    """
    if not cookie_name.strip():
        raise ValueError("cookie_name is required")
    if not cookie_value.strip():
        raise ValueError("cookie_value is required")

    # R5: the required cookie hardening attributes are added here.
    return (
        f"{cookie_name}={cookie_value}; Max-Age={max_age_seconds}; Path=/; HttpOnly; Secure; SameSite=Lax"
    )


def build_https_redirect_url(url: str) -> str:
    """
    Convert an http URL to https.

    Why it exists:
        Supports R6 by letting middleware redirect insecure requests to HTTPS.

    Inputs:
        url: Incoming request URL.

    Output:
        HTTPS version of the same URL.

    Errors:
        ValueError when the input is blank or not http/https.
    """
    candidate = url.strip()
    if not candidate:
        raise ValueError("url is required")
    if candidate.startswith("https://"):
        return candidate
    if candidate.startswith("http://"):
        return "https://" + candidate[len("http://"):]
    raise ValueError("url must start with http:// or https://")


def security_headers() -> Dict[str, str]:
    """
    Return recommended response headers for clickjacking and transport protection.

    Why it exists:
        Implements R6 and R7 by enforcing HTTPS intent and blocking framing.

    Inputs:
        None.

    Output:
        Dictionary of HTTP response headers to add.

    Errors:
        None.
    """
    return {
        # R7: deny iframe embedding to mitigate clickjacking.
        "X-Frame-Options": "DENY",
        # R7: modern clickjacking protection for CSP-aware browsers.
        "Content-Security-Policy": "frame-ancestors 'none'; upgrade-insecure-requests",
        # R6: tell browsers to stay on HTTPS after the first secure response.
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        # Defense-in-depth headers safe for most backends.
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    }


def derive_client_identifier(user_id: Optional[str], ip_address: str) -> str:
    """
    Derive a safe stable identifier for rate limiting.

    Why it exists:
        Supports R3 by creating a backend-safe key without storing raw IP addresses in logs or memory keys.

    Inputs:
        user_id: Authenticated user ID if available.
        ip_address: Caller IP address.

    Output:
        Hashed identifier string.

    Errors:
        ValueError when the IP address is invalid.
    """
    ipaddress.ip_address(ip_address)
    source = (user_id or "anonymous") + "|" + ip_address
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


# ---- Section 2: small runnable demonstration ----

def _demo() -> None:
    """
    Demonstrate the backend security controls in a console-friendly way.

    Why it exists:
        Gives reviewers and integrators a quick standalone run path without adding non-required server scaffolding.
    """
    print("Running security controls demo...\n")

    upload_service = UploadSecurityService()
    valid_pdf = UploadRequest("report.pdf", "application/pdf", b"%PDF-1.7 sample")
    invalid_double_extension = UploadRequest("invoice.exe.pdf", "application/pdf", b"%PDF-1.7 sample")

    print("Upload validation - valid:", upload_service.validate_upload(valid_pdf))
    print("Upload validation - invalid double extension:", upload_service.validate_upload(invalid_double_extension))

    payload_service = InputValidationService()
    valid_payload = {
        "record_name": "Quarterly Governance Review",
        "owner_email": "owner@example.test",
        "workflow_type": "standard",
        "description": "Security approved input",
        "priority": 3,
    }
    invalid_payload = {
        "record_name": "<script>alert(1)</script>",
        "owner_email": "not-an-email",
        "workflow_type": "unknown",
        "priority": 9,
    }

    print("Payload validation - valid:", payload_service.validate_record_payload(valid_payload))
    print("Payload validation - invalid:", payload_service.validate_record_payload(invalid_payload))

    limiter = RateLimiter(max_requests=2, window_seconds=60)
    client_key = derive_client_identifier("user-123", "127.0.0.1")
    print("Rate limit #1:", limiter.check_and_consume(client_key, now=1000))
    print("Rate limit #2:", limiter.check_and_consume(client_key, now=1001))
    print("Rate limit #3:", limiter.check_and_consume(client_key, now=1002))

    print("Secure cookie:", build_auth_cookie("auth_token", "token-value"))
    print("HTTPS redirect:", build_https_redirect_url("http://example.test/app"))
    print("Security headers:", security_headers())


if __name__ == "__main__":
    _demo()

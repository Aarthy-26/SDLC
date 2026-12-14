"""
User Story     : 104091 - fix medium issue for vapt report
Version        : 104091   (CODE/Code_Output_New/104091/main.py)
File           : main.py - Standalone security hardening utility demonstrating backend protections for VAPT medium findings
Requirements Covered :
  - R1 [WI] Server-side file upload validation for dangerous double extensions -> FileUploadValidator.validate_filename / validate_file_signature
  - R2 [WI-COMMENT] Validate MIME type and file signatures before queue/processing -> FileUploadValidator.validate_upload
  - R3 [WI] Missing rate limiting allows unlimited record creation -> InMemoryRateLimiter.check_allowed
  - R4 [WI] Missing server-side input validation allows bypass of UI restrictions -> RecordInputValidator.validate_record_payload
  - R5 [WI-COMMENT] Authentication cookies must be HttpOnly, Secure, SameSite=Lax, Path=/ -> build_auth_cookie
  - R6 [WI] Enforce HTTPS instead of HTTP -> enforce_https_url / validate_request_transport
  - R7 [WI] Add clickjacking protection header -> security_headers
  - AC1 [WI-COMMENT] Protected application shell visibility finding marked not reproducible -> documented only; no code change implemented
Where To Put This File : Place in a backend service or API utility layer when integrating into a project. It belongs in the backend because the work item comments state the remaining findings require backend implementation.
Before You Run :
  1. Use Python 3.10 or later.
  2. No third-party packages are required.
  3. Optional environment variables: RATE_LIMIT_WINDOW_SECONDS, RATE_LIMIT_MAX_REQUESTS, REQUIRE_HTTPS.
  4. No SQL is required for this standalone utility.
How To Run     : python main.py
Expected Result: The script prints sample validation results, secure cookie output, HTTPS enforcement decisions, and headers to apply at the backend layer.
Next Steps     : Wire these functions into the real API endpoints for file upload, record creation, authentication, and middleware/header configuration.
Assumptions    :
  - ASSUMPTION: Repo could not be read due to authentication failure, so a standalone implementation was produced.
  - ASSUMPTION: The story requires backend-oriented code only for the medium findings explicitly marked as requiring backend support.
  - ASSUMPTION: Rate limiting is demonstrated in memory; production integration should use shared storage such as Redis or API gateway controls.
"""

from __future__ import annotations

import mimetypes
import os
import re
import time
from dataclasses import dataclass
from typing import Dict, Iterable, Optional
from urllib.parse import urlparse


# ------------------------------------------------------------
# Step 1: Define reusable error types for security validation
# ------------------------------------------------------------


class SecurityValidationError(ValueError):
    """
    What it does: Raised when a security requirement fails.
    Why it exists: Supports R1-R6 by giving calling code one clear failure type to handle.
    Inputs: message text.
    Output: exception instance.
    Errors raised: none inside this class.
    """


# ------------------------------------------------------------
# Step 2: File upload validation for backend APIs
# ------------------------------------------------------------


@dataclass(frozen=True)
class FileUploadPolicy:
    """
    What it does: Holds upload validation rules used by the backend.
    Why it exists: Implements R1 and R2 with explicit allowlists.
    Inputs: allowed_extensions, dangerous_extensions, allowed_mime_types, allowed_magic_bytes.
    Output: immutable policy object.
    Errors raised: none directly.
    """

    allowed_extensions: frozenset[str]
    dangerous_extensions: frozenset[str]
    allowed_mime_types: frozenset[str]
    allowed_magic_bytes: Dict[str, bytes]


class FileUploadValidator:
    """
    What it does: Validates upload name, MIME type, and file signature before processing.
    Why it exists: Implements R1/R2 because client-side checks can be bypassed.
    Inputs: policy and file details.
    Output: True on success, SecurityValidationError on failure.
    Errors raised: SecurityValidationError for invalid names, MIME types, or signatures.
    """

    DOUBLE_EXTENSION_PATTERN = re.compile(r"\.([A-Za-z0-9]+)\.([A-Za-z0-9]+)$")

    def __init__(self, policy: FileUploadPolicy) -> None:
        self.policy = policy

    def validate_filename(self, filename: str) -> None:
        """Validate file name against allowed and dangerous extension rules for R1."""
        if not filename or filename.strip() != filename:
            raise SecurityValidationError("Filename is required and must not contain leading/trailing spaces.")

        # R1: reject path traversal and hidden path segments before checking extensions.
        if "/" in filename or "\\" in filename or ".." in filename:
            raise SecurityValidationError("Filename must not contain path characters or traversal sequences.")

        match = self.DOUBLE_EXTENSION_PATTERN.search(filename)
        if match:
            first_ext = f".{match.group(1).lower()}"
            second_ext = f".{match.group(2).lower()}"

            # R1: reject dangerous double extensions such as .exe.pdf or .bat.pdf.
            if first_ext in self.policy.dangerous_extensions and second_ext in self.policy.allowed_extensions:
                raise SecurityValidationError(
                    f"Dangerous double extension detected: '{filename}'."
                )

        last_dot = filename.rfind(".")
        if last_dot <= 0:
            raise SecurityValidationError("File must include a valid extension.")

        extension = filename[last_dot:].lower()
        if extension not in self.policy.allowed_extensions:
            raise SecurityValidationError(f"Extension '{extension}' is not allowed.")

    def validate_mime_type(self, filename: str, provided_mime_type: Optional[str]) -> str:
        """Validate MIME type against allowlist for R2."""
        guessed_type, _ = mimetypes.guess_type(filename)
        effective_type = (provided_mime_type or guessed_type or "").lower()
        if effective_type not in self.policy.allowed_mime_types:
            raise SecurityValidationError(f"MIME type '{effective_type or 'unknown'}' is not allowed.")
        return effective_type

    def validate_file_signature(self, filename: str, content: bytes) -> None:
        """Validate leading magic bytes for known file types to satisfy R2."""
        extension = filename[filename.rfind(".") :].lower()
        expected_signature = self.policy.allowed_magic_bytes.get(extension)

        # R2: if we know the expected file signature, compare it before queueing or processing.
        if expected_signature and not content.startswith(expected_signature):
            raise SecurityValidationError(
                f"File signature does not match expected format for '{extension}'."
            )

    def validate_upload(self, filename: str, content: bytes, provided_mime_type: Optional[str]) -> bool:
        """Run all upload validation checks in backend order for R1 and R2."""
        self.validate_filename(filename)
        self.validate_mime_type(filename, provided_mime_type)
        self.validate_file_signature(filename, content)
        return True


# ------------------------------------------------------------
# Step 3: Rate limiting for record creation endpoints
# ------------------------------------------------------------


class InMemoryRateLimiter:
    """
    What it does: Applies fixed-window rate limiting by client key.
    Why it exists: Implements R3 to stop unlimited record creation and queue exhaustion.
    Inputs: client_key and current time.
    Output: True when allowed; SecurityValidationError when blocked.
    Errors raised: SecurityValidationError when the rate limit is exceeded.
    """

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: Dict[str, list[float]] = {}

    def check_allowed(self, client_key: str, now: Optional[float] = None) -> bool:
        """Allow or block a request under R3 fixed-window rules."""
        if not client_key:
            raise SecurityValidationError("Client key is required for rate limiting.")

        current_time = time.time() if now is None else now
        window_start = current_time - self.window_seconds
        timestamps = self._requests.setdefault(client_key, [])

        # R3: keep only requests that still belong to the active rate-limit window.
        timestamps[:] = [timestamp for timestamp in timestamps if timestamp >= window_start]
        if len(timestamps) >= self.max_requests:
            raise SecurityValidationError("Rate limit exceeded for record creation.")

        timestamps.append(current_time)
        return True


# ------------------------------------------------------------
# Step 4: Server-side input validation for payloads
# ------------------------------------------------------------


class RecordInputValidator:
    """
    What it does: Validates record payload fields on the server.
    Why it exists: Implements R4 because UI-only restrictions can be bypassed.
    Inputs: payload dictionary.
    Output: sanitized payload dictionary.
    Errors raised: SecurityValidationError on missing or invalid fields.
    """

    NAME_PATTERN = re.compile(r"^[A-Za-z0-9 _-]{3,100}$")
    DESCRIPTION_MAX_LENGTH = 500
    ALLOWED_PRIORITIES = {"low", "medium", "high"}

    def validate_record_payload(self, payload: Dict[str, object]) -> Dict[str, object]:
        """Validate and sanitize inbound record data for R4."""
        if not isinstance(payload, dict):
            raise SecurityValidationError("Payload must be a JSON object.")

        required_fields = ["name", "priority", "description"]
        for field_name in required_fields:
            if field_name not in payload:
                raise SecurityValidationError(f"Missing required field: {field_name}")

        name = str(payload["name"]).strip()
        priority = str(payload["priority"]).strip().lower()
        description = str(payload["description"]).strip()

        # R4: enforce backend validation independent of any UI controls.
        if not self.NAME_PATTERN.fullmatch(name):
            raise SecurityValidationError(
                "Field 'name' must be 3-100 characters and contain only letters, numbers, spaces, underscore, or hyphen."
            )
        if priority not in self.ALLOWED_PRIORITIES:
            raise SecurityValidationError("Field 'priority' must be one of: low, medium, high.")
        if not description or len(description) > self.DESCRIPTION_MAX_LENGTH:
            raise SecurityValidationError(
                f"Field 'description' is required and must be at most {self.DESCRIPTION_MAX_LENGTH} characters."
            )

        return {
            "name": name,
            "priority": priority,
            "description": description,
        }


# ------------------------------------------------------------
# Step 5: Authentication cookie hardening
# ------------------------------------------------------------


def build_auth_cookie(cookie_name: str, token_value: str, max_age_seconds: int = 3600) -> str:
    """
    What it does: Builds a secure Set-Cookie header value.
    Why it exists: Implements R5 using the exact backend cookie attributes from the work item comment.
    Inputs: cookie_name, token_value, max_age_seconds.
    Output: Set-Cookie header value string.
    Errors raised: SecurityValidationError if required values are missing.
    """
    if not cookie_name or not token_value:
        raise SecurityValidationError("Cookie name and token value are required.")

    # R5: set HttpOnly, Secure, SameSite=Lax, and Path=/ exactly as specified by the backend comment.
    return (
        f"{cookie_name}={token_value}; Path=/; Max-Age={max_age_seconds}; "
        "HttpOnly; Secure; SameSite=Lax"
    )


# ------------------------------------------------------------
# Step 6: HTTPS enforcement and transport validation
# ------------------------------------------------------------


def enforce_https_url(url: str) -> str:
    """
    What it does: Converts or validates a URL so only HTTPS is used.
    Why it exists: Implements R6 because HTTP transmission is insecure.
    Inputs: URL string.
    Output: HTTPS URL string.
    Errors raised: SecurityValidationError for invalid URLs.
    """
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        raise SecurityValidationError("A fully qualified URL is required.")

    # R6: convert insecure HTTP URLs to HTTPS for configuration hardening.
    if parsed.scheme.lower() == "http":
        return parsed._replace(scheme="https").geturl()
    if parsed.scheme.lower() != "https":
        raise SecurityValidationError("Only HTTP or HTTPS URLs are supported.")
    return url



def validate_request_transport(is_https: bool) -> None:
    """Reject non-HTTPS requests when REQUIRE_HTTPS is enabled for R6."""
    require_https = os.getenv("REQUIRE_HTTPS", "true").strip().lower() != "false"
    if require_https and not is_https:
        raise SecurityValidationError("HTTPS is required for this endpoint.")


# ------------------------------------------------------------
# Step 7: Clickjacking protection headers
# ------------------------------------------------------------


def security_headers() -> Dict[str, str]:
    """
    What it does: Returns security headers for backend responses.
    Why it exists: Implements R7 using X-Frame-Options and CSP frame-ancestors none.
    Inputs: none.
    Output: dictionary of header names and values.
    Errors raised: none.
    """
    return {
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "frame-ancestors 'none'",
    }


# ------------------------------------------------------------
# Step 8: Default policy factory and walkthrough demo
# ------------------------------------------------------------


def default_file_upload_policy() -> FileUploadPolicy:
    """Create the default backend upload policy used by this standalone example."""
    return FileUploadPolicy(
        allowed_extensions=frozenset({".pdf", ".png", ".jpg", ".jpeg"}),
        dangerous_extensions=frozenset({".exe", ".bat", ".cmd", ".sh", ".js", ".msi"}),
        allowed_mime_types=frozenset({"application/pdf", "image/png", "image/jpeg"}),
        allowed_magic_bytes={
            ".pdf": b"%PDF",
            ".png": b"\x89PNG\r\n\x1a\n",
            ".jpg": b"\xff\xd8\xff",
            ".jpeg": b"\xff\xd8\xff",
        },
    )



def _print_demo_section(title: str, lines: Iterable[str]) -> None:
    """Print one guided section so users can see what each control does."""
    print(f"\n=== {title} ===")
    for line in lines:
        print(line)



def main() -> None:
    """
    What it does: Demonstrates each implemented control with safe sample data.
    Why it exists: Provides a runnable walkthrough for R1-R7 in standalone mode.
    Inputs: none.
    Output: console text showing successful and blocked scenarios.
    Errors raised: none here; errors are caught and printed for demonstration.
    """
    validator = FileUploadValidator(default_file_upload_policy())
    limiter = InMemoryRateLimiter(
        max_requests=int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "2")),
        window_seconds=int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")),
    )
    payload_validator = RecordInputValidator()

    # ---- Demo 1: upload validation ----
    upload_lines = []
    try:
        validator.validate_upload("report.pdf", b"%PDF sample body", "application/pdf")
        upload_lines.append("Allowed: report.pdf passed filename, MIME type, and signature validation.")
    except SecurityValidationError as exc:
        upload_lines.append(f"Unexpected block for valid upload: {exc}")

    try:
        validator.validate_upload("malware.exe.pdf", b"%PDF disguised body", "application/pdf")
        upload_lines.append("Unexpected allow for dangerous double extension.")
    except SecurityValidationError as exc:
        upload_lines.append(f"Blocked as expected: {exc}")
    _print_demo_section("Server-side File Upload Validation", upload_lines)

    # ---- Demo 2: rate limiting ----
    rate_lines = []
    client_key = "client-0001"
    try:
        limiter.check_allowed(client_key, now=1000.0)
        limiter.check_allowed(client_key, now=1001.0)
        rate_lines.append("First two record creation requests allowed inside the rate window.")
        limiter.check_allowed(client_key, now=1002.0)
        rate_lines.append("Unexpected allow beyond the rate limit.")
    except SecurityValidationError as exc:
        rate_lines.append(f"Third request blocked as expected: {exc}")
    _print_demo_section("Rate Limiting", rate_lines)

    # ---- Demo 3: server-side payload validation ----
    payload_lines = []
    try:
        clean_payload = payload_validator.validate_record_payload(
            {
                "name": "Security Report 01",
                "priority": "High",
                "description": "Backend validation example for a queued workflow record.",
            }
        )
        payload_lines.append(f"Payload accepted and normalized: {clean_payload}")
    except SecurityValidationError as exc:
        payload_lines.append(f"Unexpected payload rejection: {exc}")
    _print_demo_section("Server-side Input Validation", payload_lines)

    # ---- Demo 4: secure cookie settings ----
    cookie_lines = [
        "Set-Cookie:",
        build_auth_cookie("auth_token", "sample-token-value"),
    ]
    _print_demo_section("Secure Cookie Configuration", cookie_lines)

    # ---- Demo 5: HTTPS enforcement ----
    https_lines = [
        f"Converted URL: {enforce_https_url('http://example.test/api/report')}",
    ]
    try:
        validate_request_transport(is_https=False)
        https_lines.append("Unexpected allow for insecure request transport.")
    except SecurityValidationError as exc:
        https_lines.append(f"HTTP request rejected as expected: {exc}")
    _print_demo_section("HTTPS Enforcement", https_lines)

    # ---- Demo 6: clickjacking protection ----
    header_lines = [f"{name}: {value}" for name, value in security_headers().items()]
    _print_demo_section("Response Security Headers", header_lines)

    # AC1: the shell visibility finding was marked not reproducible in the work item comment, so we document it only.
    _print_demo_section(
        "Documented Scope Decision",
        [
            "Unauthenticated protected shell visibility was marked 'Not Reproducible' in the work item comment.",
            "No code change was added for that finding in this standalone delivery.",
        ],
    )


if __name__ == "__main__":
    main()

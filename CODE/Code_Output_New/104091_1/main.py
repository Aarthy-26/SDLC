"""
User Story     : 104091 - fix medium issue for vapt report
Version        : 104091_1   (CODE/Code_Output_New/104091_1/main.py)
File           : main.py - Standalone security remediation validator and configuration generator for VAPT medium findings
Requirements Covered :
  - R1 [WI] Server-side file upload validation for dangerous double extensions -> UploadSecurityService.validate_upload
  - R2 [WI-COMMENT] Validate MIME type and file signatures (magic bytes) before queuing/processing -> UploadSecurityService.validate_upload, detect_magic_type
  - R3 [WI] Add rate limiting to prevent unlimited record creation/workflow queue exhaustion -> RateLimiter.check
  - R4 [WI] Add server-side input validation to prevent bypass of UI restrictions -> InputValidationService.validate_record_payload
  - R5 [WI][WI-COMMENT] Insecure cookie configuration must issue HttpOnly/Secure/SameSite cookies -> CookieSecurityService.build_set_cookie_header
  - R6 [WI] HTTP should be disabled in favor of HTTPS -> HttpsSecurityService.validate_request_scheme
  - R7 [WI] Add clickjacking protection headers -> SecurityHeadersService.build_headers
  - AC1 [WI-COMMENT] Finding #1 is not reproducible; do not implement unauthenticated shell access changes -> documented in requirement mapping and not implemented
Where To Put This File : Standalone utility root folder inside CODE/Code_Output_New/104091_1/ because the Azure repo could not be read with valid auth, so a self-contained Python implementation is provided.
Before You Run :
  1. Use Python 3.10 or later.
  2. No third-party packages are required; standard library only.
  3. Optional environment variables:
     - APP_ENV
     - RATE_LIMIT_MAX_REQUESTS
     - RATE_LIMIT_WINDOW_SECONDS
     - REQUIRE_HTTPS
  4. No SQL setup is required.
  5. If integrating into an API, call the service methods from upload, auth, create-record, and response middleware layers.
How To Run     :
  python main.py demo
  python main.py upload-report quarterly_report.pdf application/pdf 25504446
  python main.py create-record '{"recordId":"REC-1001","name":"Quarterly Governance","priority":"HIGH","ownerEmail":"owner@example.test"}' 192.168.1.10
Expected Result: The demo prints compliant security headers, a secure Set-Cookie header, HTTPS enforcement status, upload validation output, and record validation/rate-limit outcomes.
Next Steps     :
  1. Wire UploadSecurityService into the backend file upload endpoint before queue submission.
  2. Wire RateLimiter and InputValidationService into record creation endpoints.
  3. Use CookieSecurityService from login/token/refresh handlers.
  4. Emit SecurityHeadersService headers from the web/API gateway or application middleware.
  5. Enforce HTTPS at the reverse proxy/load balancer and application layers.
Assumptions    :
  - ASSUMPTION: not found in repo because the Azure repo reader failed authentication, so no repo classes could be reused.
  - The requirement is implemented as standalone Python logic suitable for later integration.
  - File signature input is supplied as a hex string in CLI mode for demonstration.
  - Rate limiting is implemented in-memory for standalone use; production integration should use distributed storage.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ------------------------------------------------------------
# Data models
# ------------------------------------------------------------


@dataclass
class UploadValidationResult:
    """
    What it does: Carries the outcome of server-side upload validation.
    Why it exists: R1 and R2 require the backend to reject dangerous double extensions
    and validate MIME type plus file signature before processing.
    Inputs: validation flags, reason list, detected type.
    Output: structured validation result for callers or CLI printing.
    Errors raised: none.
    """

    allowed: bool
    reasons: List[str] = field(default_factory=list)
    detected_type: str = "unknown"


@dataclass
class ValidationResult:
    """
    What it does: Represents success/failure for payload and transport validations.
    Why it exists: R3, R4, and R6 need a consistent result shape.
    Inputs: allowed flag and explanation messages.
    Output: structured result.
    Errors raised: none.
    """

    allowed: bool
    reasons: List[str] = field(default_factory=list)


# ------------------------------------------------------------
# ---- Step 1: upload validation rules ----
# ------------------------------------------------------------


class UploadSecurityService:
    """
    What it does: Validates uploaded files on the server using filename, MIME type,
    and magic bytes.
    Why it exists: R1 and R2 require rejection of dangerous double-extension files and
    backend-side type verification before queueing or processing.
    Inputs: file name, declared MIME type, and raw signature bytes.
    Output: UploadValidationResult.
    Errors raised: ValueError for missing or malformed required inputs.
    """

    _dangerous_extensions = {
        ".exe", ".bat", ".cmd", ".com", ".js", ".jse", ".msi", ".vbs", ".vbe",
        ".ps1", ".psm1", ".scr", ".dll", ".jar", ".sh", ".php", ".asp", ".aspx",
    }
    _allowed_extensions_to_mime = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".csv": "text/csv",
        ".txt": "text/plain",
        ".json": "application/json",
    }

    def validate_upload(self, file_name: str, mime_type: str, signature_bytes: bytes) -> UploadValidationResult:
        """
        What it does: Applies the filename, MIME type, and file signature checks.
        Why it exists: R1/R2 mandate that client-only checks are insufficient and the backend
        must reject bypass attempts.
        Inputs: file_name, mime_type, signature_bytes.
        Output: UploadValidationResult with allow/deny decision and reasons.
        Errors raised: ValueError if required fields are missing.
        """
        if not file_name or not file_name.strip():
            raise ValueError("file_name is required for server-side upload validation")
        if not mime_type or not mime_type.strip():
            raise ValueError("mime_type is required for server-side upload validation")

        normalized_name = file_name.strip().lower()
        extensions = self._extract_extensions(normalized_name)
        reasons: List[str] = []

        # R1: reject files that contain dangerous extensions anywhere in a multi-extension chain.
        dangerous_chain = [ext for ext in extensions[:-1] if ext in self._dangerous_extensions]
        if dangerous_chain:
            reasons.append(
                f"Dangerous double-extension detected before final extension: {', '.join(dangerous_chain)}"
            )

        if not extensions:
            reasons.append("Uploaded file must contain a valid extension")
            return UploadValidationResult(False, reasons, "unknown")

        final_extension = extensions[-1]
        if final_extension not in self._allowed_extensions_to_mime:
            reasons.append(f"Final extension '{final_extension}' is not permitted")

        # R2: infer file type from magic bytes and compare it with MIME and extension.
        detected_type = detect_magic_type(signature_bytes)
        expected_mime = self._allowed_extensions_to_mime.get(final_extension)

        if expected_mime and mime_type.strip().lower() != expected_mime:
            reasons.append(
                f"Declared MIME type '{mime_type}' does not match expected '{expected_mime}' for {final_extension}"
            )

        if detected_type != "unknown" and expected_mime and detected_type != expected_mime:
            reasons.append(
                f"Magic byte signature indicates '{detected_type}', not '{expected_mime}'"
            )

        allowed = len(reasons) == 0
        if allowed:
            reasons.append("Upload accepted: extension, MIME type, and signature checks passed")

        return UploadValidationResult(allowed, reasons, detected_type)

    @staticmethod
    def _extract_extensions(file_name: str) -> List[str]:
        """
        What it does: Extracts all dotted suffixes from a filename.
        Why it exists: R1 depends on detecting dangerous hidden extensions such as .exe.pdf.
        Inputs: file_name.
        Output: list like ['.exe', '.pdf'].
        Errors raised: none.
        """
        parts = file_name.split(".")
        if len(parts) < 2:
            return []
        return [f".{part}" for part in parts[1:]]


# ------------------------------------------------------------
# ---- Step 2: rate limiting ----
# ------------------------------------------------------------


class RateLimiter:
    """
    What it does: Enforces a simple in-memory fixed-window rate limit per client key.
    Why it exists: R3 requires protection against unlimited record creation and queue exhaustion.
    Inputs: client key and current timestamp.
    Output: ValidationResult allowing or rejecting the request.
    Errors raised: ValueError for invalid configuration or missing client key.
    """

    def __init__(self, max_requests: Optional[int] = None, window_seconds: Optional[int] = None) -> None:
        self.max_requests = max_requests or int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "5"))
        self.window_seconds = window_seconds or int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
        if self.max_requests <= 0 or self.window_seconds <= 0:
            raise ValueError("Rate limiter configuration must be positive integers")
        self._buckets: Dict[str, List[float]] = {}

    def check(self, client_key: str, now: Optional[float] = None) -> ValidationResult:
        """
        What it does: Decides whether the request stays within the configured request budget.
        Why it exists: R3 needs server-side throttling rather than UI-only controls.
        Inputs: client_key and optional timestamp.
        Output: ValidationResult with allow/deny decision.
        Errors raised: ValueError if client_key is missing.
        """
        if not client_key or not client_key.strip():
            raise ValueError("client_key is required for rate limiting")

        current_time = now if now is not None else time.time()
        window_start = current_time - self.window_seconds
        events = self._buckets.setdefault(client_key.strip(), [])

        # R3: keep only requests inside the current window before counting the new one.
        events[:] = [event_time for event_time in events if event_time >= window_start]

        if len(events) >= self.max_requests:
            return ValidationResult(
                False,
                [
                    f"Rate limit exceeded: max {self.max_requests} create requests allowed in {self.window_seconds} seconds"
                ],
            )

        events.append(current_time)
        return ValidationResult(
            True,
            [f"Rate limit check passed: {len(events)}/{self.max_requests} requests used in current window"],
        )


# ------------------------------------------------------------
# ---- Step 3: server-side payload validation ----
# ------------------------------------------------------------


class InputValidationService:
    """
    What it does: Validates create-record payloads on the server regardless of UI restrictions.
    Why it exists: R4 requires backend validation so direct API calls cannot bypass frontend rules.
    Inputs: record payload dictionary.
    Output: ValidationResult.
    Errors raised: ValueError if the payload is not a dictionary.
    """

    _allowed_priorities = {"LOW", "MEDIUM", "HIGH"}
    _record_id_pattern = re.compile(r"^[A-Z]{3}-\d{4}$")
    _email_pattern = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

    def validate_record_payload(self, payload: Dict[str, object]) -> ValidationResult:
        """
        What it does: Applies mandatory field, format, length, and value validation.
        Why it exists: R4 says UI restrictions alone are insufficient.
        Inputs: payload dictionary containing recordId, name, priority, ownerEmail.
        Output: ValidationResult with all validation messages.
        Errors raised: ValueError when payload is not a dictionary.
        """
        if not isinstance(payload, dict):
            raise ValueError("payload must be a dictionary")

        reasons: List[str] = []

        record_id = str(payload.get("recordId", "")).strip()
        name = str(payload.get("name", "")).strip()
        priority = str(payload.get("priority", "")).strip().upper()
        owner_email = str(payload.get("ownerEmail", "")).strip()

        # R4: validate required fields and reject malformed direct API submissions.
        if not record_id:
            reasons.append("recordId is required")
        elif not self._record_id_pattern.match(record_id):
            reasons.append("recordId must match pattern AAA-1234")

        if not name:
            reasons.append("name is required")
        elif len(name) > 100:
            reasons.append("name must be 100 characters or fewer")

        if priority not in self._allowed_priorities:
            reasons.append("priority must be one of LOW, MEDIUM, HIGH")

        if not owner_email:
            reasons.append("ownerEmail is required")
        elif not self._email_pattern.match(owner_email):
            reasons.append("ownerEmail must be a valid email address")

        allowed = len(reasons) == 0
        if allowed:
            reasons.append("Payload accepted: all server-side validations passed")
        return ValidationResult(allowed, reasons)


# ------------------------------------------------------------
# ---- Step 4: cookie, HTTPS, and clickjacking protections ----
# ------------------------------------------------------------


class CookieSecurityService:
    """
    What it does: Builds secure Set-Cookie response headers.
    Why it exists: R5 and the work item comment require backend-issued cookies with
    HttpOnly, Secure, SameSite=Lax, and Path=/.
    Inputs: cookie name, value, max_age.
    Output: Set-Cookie header string.
    Errors raised: ValueError when name/value are invalid.
    """

    def build_set_cookie_header(self, name: str, value: str, max_age: int = 3600) -> str:
        """
        What it does: Creates a secure cookie header string for auth/token responses.
        Why it exists: R5 cannot be fixed on the frontend because HttpOnly must be set by the server.
        Inputs: cookie name, cookie value, max_age in seconds.
        Output: header string.
        Errors raised: ValueError if name/value/max_age are invalid.
        """
        if not name or not value:
            raise ValueError("Cookie name and value are required")
        if max_age <= 0:
            raise ValueError("max_age must be a positive integer")

        # R5: include all required secure cookie directives.
        return f"{name}={value}; Max-Age={max_age}; Path=/; HttpOnly; Secure; SameSite=Lax"


class HttpsSecurityService:
    """
    What it does: Ensures requests are served over HTTPS when required.
    Why it exists: R6 requires HTTP to be disabled or rejected to prevent plaintext transport.
    Inputs: request scheme.
    Output: ValidationResult.
    Errors raised: none.
    """

    def validate_request_scheme(self, scheme: str) -> ValidationResult:
        """
        What it does: Rejects non-HTTPS requests when HTTPS enforcement is enabled.
        Why it exists: R6 mitigates insecure communication over HTTP.
        Inputs: scheme such as 'https' or 'http'.
        Output: ValidationResult.
        Errors raised: none.
        """
        require_https = os.getenv("REQUIRE_HTTPS", "true").strip().lower() == "true"
        normalized = (scheme or "").strip().lower()

        if require_https and normalized != "https":
            return ValidationResult(False, ["HTTPS is required; insecure HTTP requests must be rejected or redirected"])
        return ValidationResult(True, ["HTTPS validation passed"])


class SecurityHeadersService:
    """
    What it does: Produces security response headers including clickjacking protection.
    Why it exists: R7 requires X-Frame-Options: DENY or CSP frame-ancestors 'none'.
    Inputs: none.
    Output: dictionary of HTTP headers.
    Errors raised: none.
    """

    def build_headers(self) -> Dict[str, str]:
        """
        What it does: Returns the required response headers for browser protections.
        Why it exists: R7 explicitly calls for anti-clickjacking protection.
        Inputs: none.
        Output: header dictionary.
        Errors raised: none.
        """
        return {
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "frame-ancestors 'none'",
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        }


# ------------------------------------------------------------
# Utility functions
# ------------------------------------------------------------


def detect_magic_type(signature_bytes: bytes) -> str:
    """
    What it does: Identifies a file type from leading magic bytes.
    Why it exists: R2 requires server-side signature verification in addition to extension/MIME checks.
    Inputs: raw leading bytes from the file.
    Output: MIME type string or 'unknown'.
    Errors raised: none.
    """
    if signature_bytes.startswith(b"%PDF"):
        return "application/pdf"
    if signature_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if signature_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if signature_bytes.startswith(b"{") or signature_bytes.startswith(b"["):
        return "application/json"
    return "unknown"


def hex_to_bytes(hex_string: str) -> bytes:
    """
    What it does: Converts a CLI-provided hex signature string to bytes.
    Why it exists: Supports running the standalone validator from the command line.
    Inputs: hex string such as '25504446'.
    Output: raw bytes.
    Errors raised: ValueError for invalid hex input.
    """
    cleaned = (hex_string or "").replace(" ", "")
    if not cleaned:
        return b""
    try:
        return bytes.fromhex(cleaned)
    except ValueError as exc:
        raise ValueError("signature_hex must contain valid hexadecimal characters") from exc


# ------------------------------------------------------------
# ---- Step 5: demo and command-line entry point ----
# ------------------------------------------------------------


def run_demo() -> int:
    """
    What it does: Demonstrates the security controls with safe sample inputs.
    Why it exists: Helps reviewers and integrators understand how the implementation satisfies R1-R7.
    Inputs: none.
    Output: process exit code 0.
    Errors raised: none.
    """
    upload_service = UploadSecurityService()
    rate_limiter = RateLimiter()
    input_validator = InputValidationService()
    cookie_service = CookieSecurityService()
    https_service = HttpsSecurityService()
    header_service = SecurityHeadersService()

    print("=== Security Headers ===")
    print(json.dumps(header_service.build_headers(), indent=2))

    print("\n=== Secure Cookie ===")
    print(cookie_service.build_set_cookie_header("authToken", "sample-token", 1800))

    print("\n=== HTTPS Validation ===")
    print(https_service.validate_request_scheme("https"))

    print("\n=== Upload Validation (allowed) ===")
    print(upload_service.validate_upload("report.pdf", "application/pdf", b"%PDF-1.7"))

    print("\n=== Upload Validation (blocked dangerous double extension) ===")
    print(upload_service.validate_upload("invoice.exe.pdf", "application/pdf", b"MZnotpdf"))

    print("\n=== Input Validation ===")
    payload = {
        "recordId": "REC-1001",
        "name": "Quarterly Governance",
        "priority": "HIGH",
        "ownerEmail": "owner@example.test",
    }
    print(input_validator.validate_record_payload(payload))

    print("\n=== Rate Limiting ===")
    client_key = "127.0.0.1"
    for attempt in range(1, 7):
        result = rate_limiter.check(client_key, now=time.time())
        print(f"Attempt {attempt}: {result}")

    return 0


def handle_upload_command(args: List[str]) -> int:
    """
    What it does: Validates an upload from CLI inputs.
    Why it exists: Provides a direct way to exercise R1 and R2 in standalone mode.
    Inputs: [file_name, mime_type, signature_hex].
    Output: exit code 0 for allowed, 1 for blocked.
    Errors raised: ValueError for malformed arguments.
    """
    if len(args) != 3:
        raise ValueError("upload-report requires: <file_name> <mime_type> <signature_hex>")
    file_name, mime_type, signature_hex = args
    result = UploadSecurityService().validate_upload(file_name, mime_type, hex_to_bytes(signature_hex))
    print(result)
    return 0 if result.allowed else 1



def handle_create_record_command(args: List[str]) -> int:
    """
    What it does: Validates a create-record payload and applies rate limiting.
    Why it exists: Provides a direct standalone path for R3 and R4.
    Inputs: [payload_json, client_key].
    Output: exit code 0 when both validations pass; otherwise 1.
    Errors raised: ValueError for malformed arguments or invalid JSON.
    """
    if len(args) != 2:
        raise ValueError("create-record requires: <payload_json> <client_key>")

    payload_json, client_key = args
    try:
        payload = json.loads(payload_json)
    except json.JSONDecodeError as exc:
        raise ValueError("payload_json must be valid JSON") from exc

    validator = InputValidationService()
    limiter = RateLimiter()

    validation_result = validator.validate_record_payload(payload)
    rate_limit_result = limiter.check(client_key)

    print(validation_result)
    print(rate_limit_result)
    return 0 if validation_result.allowed and rate_limit_result.allowed else 1



def main(argv: List[str]) -> int:
    """
    What it does: Dispatches CLI commands to the relevant security capability.
    Why it exists: Gives one runnable entry point for the standalone delivery.
    Inputs: sys.argv list.
    Output: shell exit code.
    Errors raised: prints errors and returns non-zero on invalid usage.
    """
    if len(argv) < 2:
        print(
            "Usage:\n"
            "  python main.py demo\n"
            "  python main.py upload-report <file_name> <mime_type> <signature_hex>\n"
            "  python main.py create-record <payload_json> <client_key>"
        )
        return 1

    command = argv[1].strip().lower()
    try:
        if command == "demo":
            return run_demo()
        if command == "upload-report":
            return handle_upload_command(argv[2:])
        if command == "create-record":
            return handle_create_record_command(argv[2:])
        print(f"Unsupported command: {command}")
        return 1
    except Exception as exc:  # broad by design for CLI-friendly error reporting
        print(f"Error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

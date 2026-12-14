#!/usr/bin/env python3
"""
User Story     : 104091 - fix medium issue for vapt report
Version        : 104091_5   (CODE/Code_Output_New/104091_5/vapt_security_controls.py)
File           : vapt_security_controls.py - Validates file uploads, input payloads, rate limits record creation, and emits secure HTTP headers/cookie settings
Requirements Covered :
  - R1 [WI] Server-side file upload validation for dangerous double extensions -> SecurityValidationService.validate_upload
  - R2 [WI] Missing rate limiting allows unlimited record creation/workflow queue exhaustion -> SecurityValidationService.check_rate_limit
  - R3 [WI] Missing server-side input validation allows bypass of UI restrictions -> SecurityValidationService.validate_record_payload
  - R4 [WI] Insecure cookie configuration -> build_secure_set_cookie_header
  - R5 [WI] Insecure communication mitigation support via HTTPS enforcement headers -> build_security_headers
  - R6 [WI] Clickjacking protection via X-Frame-Options/CSP -> build_security_headers
  - AC1 [WI-COMMENT] Reject files with double or dangerous extensions -> SecurityValidationService.validate_upload
  - AC2 [WI-COMMENT] Validate MIME type and file signatures (magic bytes) -> SecurityValidationService.validate_upload
  - AC3 [WI-COMMENT] Auth cookies must include HttpOnly, Secure, SameSite=Lax, Path=/ -> build_secure_set_cookie_header
Where To Put This File : Put this file in the backend service layer that handles upload validation, record creation validation, and shared security response helpers. It belongs in the backend because the work item comment explicitly states the fixes require backend implementation.
Before You Run :
  1. Use Python 3.10 or later.
  2. No third-party packages are required; this file uses only the Python standard library.
  3. If integrating into an existing API, wire the SecurityValidationService methods into the upload endpoint, record creation endpoint, and authentication response flow.
  4. Set environment variable RATE_LIMIT_MAX_REQUESTS to control the allowed create requests per client in the window.
  5. Set environment variable RATE_LIMIT_WINDOW_SECONDS to control the rolling time window in seconds.
  6. Set environment variable FORCE_HTTPS to true in environments that must reject non-HTTPS requests.
How To Run     :
  python vapt_security_controls.py --demo
Expected Result: The script prints validation examples showing accepted/rejected uploads, payload validation results, rate limit behavior, and secure headers/cookie output.
Next Steps     :
  1. Call validate_upload before persisting or queueing uploaded files.
  2. Call validate_record_payload in the server endpoint before business processing.
  3. Call check_rate_limit before creating records or enqueueing workflows.
  4. Add the returned headers from build_security_headers to every protected HTTP response.
  5. Use build_secure_set_cookie_header from login/token/refresh endpoints when issuing auth cookies.
Assumptions    :
  - ASSUMPTION: not found in repo. The repository could not be read because the Azure DevOps repo tool returned an authentication error, so this is delivered as a standalone backend-ready Python module.
  - ASSUMPTION: The application can integrate these helpers into its actual web framework response/request objects.
  - ASSUMPTION: The upload requirement covers common document/image uploads; allowed extensions and signatures are represented as a secure baseline that can be narrowed per endpoint.
  - ASSUMPTION: HTTPS enforcement support is provided as decision logic and response headers because the actual TLS termination may happen at a reverse proxy/load balancer.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict, Iterable, Mapping, MutableMapping, Optional


# ---- Section 1: purpose-built exceptions for explicit server-side rejection ----


class SecurityValidationError(ValueError):
    """Raised when a server-side security validation rule fails.

    Why this exists:
        R1/R3 require the backend to actively reject unsafe files and invalid input.

    Inputs:
        message: Human-readable explanation suitable for logs or API error mapping.

    Output:
        An exception that the caller can convert to HTTP 400/415/422 responses.
    """


class RateLimitExceededError(RuntimeError):
    """Raised when the client exceeds the allowed record creation rate.

    Why this exists:
        R2 requires the backend to stop unlimited record creation and queue exhaustion.

    Inputs:
        message: Human-readable limit failure.

    Output:
        An exception that the caller can convert to HTTP 429 responses.
    """


# ---- Section 2: small data objects used by the validation service ----


@dataclass(frozen=True)
class UploadRequest:
    """Represents the uploaded file metadata and first bytes needed for validation.

    Why this exists:
        R1/AC1/AC2 require the server to validate file name, MIME type, and file signature.

    Inputs:
        filename: Original file name supplied by the client.
        content_type: MIME type sent by the client or detected by a gateway.
        content: Raw file bytes.

    Output:
        Immutable upload input consumed by validate_upload.
    """

    filename: str
    content_type: str
    content: bytes


@dataclass(frozen=True)
class RateLimitResult:
    """Carries the computed rate-limit state for the caller.

    Why this exists:
        R2 needs a clear allow/reject result that an API endpoint can log and expose via headers.

    Inputs:
        client_id: Requester identity used for the limit bucket.
        allowed: Whether the action may proceed.
        limit: Maximum requests in the rolling window.
        remaining: Requests still available after this evaluation.
        retry_after_seconds: Time to wait before retrying when blocked.

    Output:
        Structured decision details for the endpoint.
    """

    client_id: str
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


# ---- Section 3: central security validation service ----


class SecurityValidationService:
    """Implements backend security controls requested by the VAPT story.

    Why this exists:
        - R1: block dangerous/double-extension file uploads on the server
        - R2: prevent unlimited record creation with rate limiting
        - R3: enforce server-side validation even when UI checks are bypassed

    Inputs:
        allowed_extensions: Allowed upload extensions per endpoint policy.
        allowed_mime_types: Allowed MIME types corresponding to accepted uploads.
        max_requests: Max create requests allowed within the rolling window.
        window_seconds: Rolling window length for rate limiting.

    Output:
        A reusable service that can be called from backend endpoints.

    Errors raised:
        SecurityValidationError for invalid file/input data.
        RateLimitExceededError for limit breaches.
    """

    # AC2: secure baseline of magic-byte signatures used to validate real file content.
    MAGIC_SIGNATURES: Mapping[str, Iterable[bytes]] = {
        ".pdf": (b"%PDF-",),
        ".png": (b"\x89PNG\r\n\x1a\n",),
        ".jpg": (b"\xff\xd8\xff",),
        ".jpeg": (b"\xff\xd8\xff",),
        ".gif": (b"GIF87a", b"GIF89a"),
        ".txt": (),
        ".csv": (),
        ".json": (),
    }

    # R1/AC1: extensions frequently abused when hidden behind a harmless trailing extension.
    DANGEROUS_EXTENSIONS = {
        ".exe",
        ".bat",
        ".cmd",
        ".com",
        ".dll",
        ".js",
        ".jse",
        ".msi",
        ".msp",
        ".ps1",
        ".psm1",
        ".scr",
        ".sh",
        ".vb",
        ".vbe",
        ".wsf",
        ".jar",
        ".php",
        ".asp",
        ".aspx",
        ".jsp",
        ".py",
    }

    # R3: server-side input restrictions that do not trust the UI.
    ALLOWED_RECORD_STATUSES = {"draft", "active", "inactive"}
    NAME_PATTERN = re.compile(r"^[A-Za-z0-9 _\-]{3,100}$")
    CODE_PATTERN = re.compile(r"^[A-Z0-9_\-]{2,30}$")

    def __init__(
        self,
        allowed_extensions: Optional[Iterable[str]] = None,
        allowed_mime_types: Optional[Iterable[str]] = None,
        max_requests: Optional[int] = None,
        window_seconds: Optional[int] = None,
    ) -> None:
        """Build the service with secure defaults and environment-aware rate limits.

        Inputs:
            allowed_extensions: Optional custom allowed file extensions.
            allowed_mime_types: Optional custom allowed MIME types.
            max_requests: Optional explicit max requests; falls back to env/default.
            window_seconds: Optional explicit rolling window; falls back to env/default.

        Output:
            Configured SecurityValidationService instance.
        """
        # R1: restrict uploads to known-safe business document/image types by default.
        self.allowed_extensions = {
            ext.lower() if ext.startswith(".") else f".{ext.lower()}"
            for ext in (allowed_extensions or [".pdf", ".png", ".jpg", ".jpeg", ".gif", ".txt", ".csv", ".json"])
        }
        self.allowed_mime_types = {mime.lower() for mime in (allowed_mime_types or [
            "application/pdf",
            "image/png",
            "image/jpeg",
            "image/gif",
            "text/plain",
            "text/csv",
            "application/json",
        ])}

        # R2: configurable server-side request limits prevent queue exhaustion.
        self.max_requests = max_requests or int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "10"))
        self.window_seconds = window_seconds or int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
        self._request_log: MutableMapping[str, Deque[float]] = defaultdict(deque)

    # ---- Step 1: validate uploaded files before queueing or processing ----

    def validate_upload(self, upload: UploadRequest) -> None:
        """Validates filename, extension chain, MIME type, and content signature.

        Why this exists:
            R1/AC1/AC2 require the backend to reject dangerous double extensions,
            unsafe file types, mismatched MIME types, and invalid file signatures.

        Inputs:
            upload: UploadRequest containing file metadata and bytes.

        Output:
            None when valid.

        Errors raised:
            SecurityValidationError when the file is unsafe or malformed.
        """
        # R1: reject empty names/content because blank metadata bypasses normal checks.
        if not upload.filename or not upload.filename.strip():
            raise SecurityValidationError("Upload rejected: filename is required.")
        if not upload.content:
            raise SecurityValidationError("Upload rejected: file content is empty.")

        normalized_name = upload.filename.strip().lower()
        parts = [part for part in normalized_name.split(".") if part]

        # R1/AC1: require a real extension and inspect all extension segments.
        if len(parts) < 2:
            raise SecurityValidationError("Upload rejected: file extension is required.")
        extensions = [f".{part}" for part in parts[1:]]
        final_extension = extensions[-1]

        # AC1: reject if the visible final extension is not in the allowed business list.
        if final_extension not in self.allowed_extensions:
            raise SecurityValidationError(
                f"Upload rejected: extension '{final_extension}' is not allowed."
            )

        # AC1: reject dangerous double-extension tricks like invoice.exe.pdf.
        dangerous_hidden_extensions = [ext for ext in extensions[:-1] if ext in self.DANGEROUS_EXTENSIONS]
        if dangerous_hidden_extensions:
            raise SecurityValidationError(
                "Upload rejected: dangerous double extension detected "
                f"({', '.join(dangerous_hidden_extensions)} before {final_extension})."
            )

        # R1: reject path traversal and control characters in a server-side manner.
        if any(token in normalized_name for token in ("../", "..\\", "/", "\\", "\x00")):
            raise SecurityValidationError("Upload rejected: invalid path characters in filename.")

        content_type = upload.content_type.strip().lower()
        if content_type not in self.allowed_mime_types:
            raise SecurityValidationError(
                f"Upload rejected: MIME type '{content_type}' is not allowed."
            )

        # AC2: verify magic bytes for file types that have reliable signatures.
        self._validate_magic_bytes(final_extension, upload.content)

        # AC2: map extensions to expected MIME types to catch simple mismatches.
        expected_mime_types = self._expected_mime_types(final_extension)
        if expected_mime_types and content_type not in expected_mime_types:
            raise SecurityValidationError(
                f"Upload rejected: MIME type '{content_type}' does not match extension '{final_extension}'."
            )

    # ---- Step 2: enforce record creation throttling to protect queues/workflows ----

    def check_rate_limit(self, client_id: str, now: Optional[float] = None) -> RateLimitResult:
        """Applies a rolling-window rate limit for record creation requests.

        Why this exists:
            R2 requires the backend to stop unlimited record creation and workflow queue exhaustion.

        Inputs:
            client_id: Stable requester identifier such as user id, API key id, or IP-derived key.
            now: Optional current timestamp for deterministic testing/integration.

        Output:
            RateLimitResult with allow/reject details.

        Errors raised:
            RateLimitExceededError when the limit has been exceeded.
        """
        # R2: require a non-empty client key; otherwise all requests would share an unsafe bucket.
        safe_client_id = (client_id or "").strip()
        if not safe_client_id:
            raise SecurityValidationError("Rate limit rejected: client_id is required.")

        current_time = time.time() if now is None else now
        bucket = self._request_log[safe_client_id]
        window_start = current_time - self.window_seconds

        # R2: remove expired timestamps so the window is truly rolling.
        while bucket and bucket[0] <= window_start:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(bucket[0] + self.window_seconds - current_time))
            raise RateLimitExceededError(
                f"Rate limit exceeded for '{safe_client_id}'. Retry after {retry_after} seconds."
            )

        bucket.append(current_time)
        remaining = self.max_requests - len(bucket)
        return RateLimitResult(
            client_id=safe_client_id,
            allowed=True,
            limit=self.max_requests,
            remaining=remaining,
            retry_after_seconds=0,
        )

    # ---- Step 3: validate create/update payloads on the server, not only in the UI ----

    def validate_record_payload(self, payload: Mapping[str, object]) -> Dict[str, object]:
        """Validates server-side record payload fields against strict business-safe rules.

        Why this exists:
            R3 requires backend validation so direct API calls cannot bypass UI restrictions.

        Inputs:
            payload: Mapping representing the JSON body/form fields for record creation.

        Output:
            Normalized payload dictionary safe for downstream processing.

        Errors raised:
            SecurityValidationError when required fields are missing or malformed.
        """
        # R3: enforce a predictable object payload.
        if not isinstance(payload, Mapping):
            raise SecurityValidationError("Payload rejected: JSON object is required.")

        name = self._require_string(payload, "name")
        code = self._require_string(payload, "code")
        status = self._require_string(payload, "status").lower()
        description = self._optional_string(payload.get("description"), max_length=500)
        amount = self._require_positive_number(payload, "amount")
        email = self._optional_email(payload.get("ownerEmail"))
        callback_url = self._optional_https_url(payload.get("callbackUrl"))
        source_ip = self._optional_ip(payload.get("sourceIp"))

        # R3: mirror common UI restrictions on the backend with explicit patterns and lengths.
        if not self.NAME_PATTERN.fullmatch(name):
            raise SecurityValidationError(
                "Payload rejected: 'name' must be 3-100 characters using letters, numbers, spaces, hyphen, or underscore."
            )
        if not self.CODE_PATTERN.fullmatch(code):
            raise SecurityValidationError(
                "Payload rejected: 'code' must be 2-30 characters using uppercase letters, numbers, hyphen, or underscore."
            )
        if status not in self.ALLOWED_RECORD_STATUSES:
            raise SecurityValidationError(
                f"Payload rejected: 'status' must be one of {sorted(self.ALLOWED_RECORD_STATUSES)}."
            )

        # R3: block basic script injection patterns in free text fields server-side.
        if description and self._contains_script_like_content(description):
            raise SecurityValidationError("Payload rejected: 'description' contains unsafe script-like content.")

        return {
            "name": name,
            "code": code,
            "status": status,
            "description": description,
            "amount": amount,
            "ownerEmail": email,
            "callbackUrl": callback_url,
            "sourceIp": source_ip,
        }

    # ---- Step 4: shared internal helpers ----

    def _validate_magic_bytes(self, extension: str, content: bytes) -> None:
        """Checks file signatures for extensions that have recognizable magic bytes.

        Why this exists:
            AC2 explicitly requires validation of file signatures on the server.

        Inputs:
            extension: Final allowed file extension.
            content: Raw uploaded bytes.

        Output:
            None when the signature is acceptable.

        Errors raised:
            SecurityValidationError when the content does not match the expected signature.
        """
        signatures = tuple(self.MAGIC_SIGNATURES.get(extension, ()))
        if not signatures:
            # R1: plain text/CSV/JSON often have no stable magic bytes, so extension/MIME checks are used instead.
            return
        if not any(content.startswith(signature) for signature in signatures):
            raise SecurityValidationError(
                f"Upload rejected: file signature does not match extension '{extension}'."
            )

    def _expected_mime_types(self, extension: str) -> set[str]:
        """Returns acceptable MIME types for a given extension.

        Why this exists:
            AC2 requires server-side MIME checking in addition to extension validation.
        """
        mapping = {
            ".pdf": {"application/pdf"},
            ".png": {"image/png"},
            ".jpg": {"image/jpeg"},
            ".jpeg": {"image/jpeg"},
            ".gif": {"image/gif"},
            ".txt": {"text/plain"},
            ".csv": {"text/csv", "application/csv"},
            ".json": {"application/json", "text/json"},
        }
        return mapping.get(extension, set())

    def _require_string(self, payload: Mapping[str, object], field_name: str) -> str:
        """Reads and validates a required trimmed string field.

        Why this exists:
            R3 requires backend field-level validation for direct API requests.
        """
        value = payload.get(field_name)
        if not isinstance(value, str) or not value.strip():
            raise SecurityValidationError(f"Payload rejected: '{field_name}' is required.")
        return value.strip()

    def _optional_string(self, value: object, max_length: int) -> Optional[str]:
        """Normalizes an optional string while enforcing length and null safety.

        Why this exists:
            R3 requires consistent server-side validation even for optional inputs.
        """
        if value in (None, ""):
            return None
        if not isinstance(value, str):
            raise SecurityValidationError("Payload rejected: optional text fields must be strings.")
        trimmed = value.strip()
        if len(trimmed) > max_length:
            raise SecurityValidationError(
                f"Payload rejected: text value exceeds maximum length of {max_length}."
            )
        return trimmed

    def _require_positive_number(self, payload: Mapping[str, object], field_name: str) -> float:
        """Validates that a required numeric field is positive.

        Why this exists:
            R3 needs server-side numeric validation rather than trusting the UI.
        """
        value = payload.get(field_name)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise SecurityValidationError(f"Payload rejected: '{field_name}' must be a number.")
        if value <= 0:
            raise SecurityValidationError(f"Payload rejected: '{field_name}' must be greater than zero.")
        return float(value)

    def _optional_email(self, value: object) -> Optional[str]:
        """Validates an optional email field with a simple safe pattern.

        Why this exists:
            R3 includes server-side validation for bypass-resistant payload checks.
        """
        if value in (None, ""):
            return None
        if not isinstance(value, str):
            raise SecurityValidationError("Payload rejected: 'ownerEmail' must be a string.")
        email = value.strip()
        if not re.fullmatch(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", email):
            raise SecurityValidationError("Payload rejected: 'ownerEmail' is not a valid email address.")
        return email

    def _optional_https_url(self, value: object) -> Optional[str]:
        """Allows only HTTPS callback URLs when a callback is supplied.

        Why this exists:
            R5 addresses insecure communication; callbacks should not downgrade to HTTP.
        """
        if value in (None, ""):
            return None
        if not isinstance(value, str):
            raise SecurityValidationError("Payload rejected: 'callbackUrl' must be a string.")
        url = value.strip()
        if not re.fullmatch(r"^https://[A-Za-z0-9.-]+(?::\d+)?(?:/.*)?$", url):
            raise SecurityValidationError("Payload rejected: 'callbackUrl' must use HTTPS.")
        return url

    def _optional_ip(self, value: object) -> Optional[str]:
        """Validates a supplied IP address for logging/audit-safe normalization.

        Why this exists:
            R3 requires server-side validation for fields that may be posted directly.
        """
        if value in (None, ""):
            return None
        if not isinstance(value, str):
            raise SecurityValidationError("Payload rejected: 'sourceIp' must be a string.")
        try:
            return str(ipaddress.ip_address(value.strip()))
        except ValueError as exc:
            raise SecurityValidationError("Payload rejected: 'sourceIp' is not a valid IP address.") from exc

    def _contains_script_like_content(self, text: str) -> bool:
        """Detects obvious script-like payload fragments that should be rejected.

        Why this exists:
            R3 requires backend validation to prevent bypass of UI-only restrictions.
        """
        lowered = text.lower()
        blocked_fragments = ("<script", "javascript:", "onerror=", "onload=", "<iframe")
        return any(fragment in lowered for fragment in blocked_fragments)


# ---- Section 4: security header and cookie helpers for response hardening ----


def build_security_headers(is_https_request: bool) -> Dict[str, str]:
    """Builds response headers that mitigate clickjacking and insecure transport.

    Why this exists:
        - R5 addresses insecure communication over HTTP
        - R6 requires clickjacking protection using X-Frame-Options or CSP frame-ancestors

    Inputs:
        is_https_request: Whether the current request arrived over HTTPS at the application edge.

    Output:
        Dictionary of security headers to add to the response.

    Errors raised:
        SecurityValidationError when FORCE_HTTPS is true and the request is not HTTPS.
    """
    force_https = os.getenv("FORCE_HTTPS", "true").strip().lower() in {"1", "true", "yes", "on"}

    # R5: allow deployments to reject plain HTTP requests when the environment requires strict HTTPS.
    if force_https and not is_https_request:
        raise SecurityValidationError("Request rejected: HTTPS is required.")

    headers = {
        # R6: direct clickjacking protection requested by the work item.
        "X-Frame-Options": "DENY",
        # R6: defense-in-depth for modern browsers.
        "Content-Security-Policy": "frame-ancestors 'none'; upgrade-insecure-requests",
        # R5: tells browsers to prefer HTTPS for subsequent requests.
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        # Hardening support for browser content handling.
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Cache-Control": "no-store",
    }
    return headers


def build_secure_set_cookie_header(cookie_name: str, cookie_value: str, max_age_seconds: int = 1800) -> str:
    """Builds a secure Set-Cookie header string for authentication cookies.

    Why this exists:
        R4/AC3 require auth cookies to include HttpOnly, Secure, SameSite=Lax, and Path=/.

    Inputs:
        cookie_name: Name of the auth cookie.
        cookie_value: Opaque session/token value already created by the auth flow.
        max_age_seconds: Cookie lifetime in seconds.

    Output:
        Set-Cookie header value that the backend can write to the HTTP response.

    Errors raised:
        SecurityValidationError for blank/unsafe cookie metadata.
    """
    # R4: do not emit invalid cookie names/values from the backend.
    if not cookie_name or not re.fullmatch(r"^[A-Za-z0-9_\-]+$", cookie_name):
        raise SecurityValidationError("Cookie rejected: invalid cookie name.")
    if not cookie_value or any(char in cookie_value for char in ("\r", "\n", ";")):
        raise SecurityValidationError("Cookie rejected: invalid cookie value.")
    if max_age_seconds <= 0:
        raise SecurityValidationError("Cookie rejected: max_age_seconds must be positive.")

    # AC3: issue the secure attributes exactly as requested by the work item comment.
    return (
        f"{cookie_name}={cookie_value}; Max-Age={max_age_seconds}; Path=/; "
        "HttpOnly; Secure; SameSite=Lax"
    )


# ---- Section 5: small command-line demo so the module is runnable as delivered ----


def _run_demo() -> None:
    """Runs a self-contained demonstration of the implemented security controls.

    Why this exists:
        Supports the standalone deliverable by showing how each R#/AC# behavior works.

    Inputs:
        None.

    Output:
        Prints example validation results to stdout.
    """
    service = SecurityValidationService(max_requests=2, window_seconds=60)

    print("[Demo] Secure upload validation")
    safe_upload = UploadRequest(
        filename="evidence.pdf",
        content_type="application/pdf",
        content=b"%PDF-1.7\nexample content",
    )
    service.validate_upload(safe_upload)
    print("  - Safe PDF accepted")

    try:
        dangerous_upload = UploadRequest(
            filename="payload.exe.pdf",
            content_type="application/pdf",
            content=b"%PDF-1.7\nexample content",
        )
        service.validate_upload(dangerous_upload)
    except SecurityValidationError as exc:
        print(f"  - Dangerous upload rejected: {exc}")

    print("[Demo] Server-side payload validation")
    normalized = service.validate_record_payload(
        {
            "name": "Workflow Record",
            "code": "WF_100",
            "status": "ACTIVE",
            "description": "Safe description",
            "amount": 125.5,
            "ownerEmail": "owner@example.test",
            "callbackUrl": "https://api.example.test/callback",
            "sourceIp": "192.168.1.10",
        }
    )
    print(f"  - Payload accepted: {normalized}")

    print("[Demo] Record creation rate limiting")
    first = service.check_rate_limit("user-104091", now=1_000.0)
    second = service.check_rate_limit("user-104091", now=1_001.0)
    print(f"  - Allowed calls remaining after second request: {second.remaining} of limit {second.limit}")
    try:
        service.check_rate_limit("user-104091", now=1_002.0)
    except RateLimitExceededError as exc:
        print(f"  - Third request rejected: {exc}")

    print("[Demo] Secure headers and cookie configuration")
    headers = build_security_headers(is_https_request=True)
    cookie = build_secure_set_cookie_header("auth_token", "opaque-token-value")
    print(f"  - Headers: {headers}")
    print(f"  - Set-Cookie: {cookie}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Demo the VAPT security controls implementation.")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run a console demonstration of upload validation, payload validation, rate limiting, and secure headers.",
    )
    args = parser.parse_args()

    if args.demo:
        _run_demo()
    else:
        parser.print_help()

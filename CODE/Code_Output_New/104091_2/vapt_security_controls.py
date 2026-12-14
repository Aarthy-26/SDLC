"""
User Story     : 104091 - fix medium issue for vapt report
Version        : 104091_2   (CODE/Code_Output_New/104091_2/vapt_security_controls.py)
File           : vapt_security_controls.py - Standalone security controls module for validating uploads, enforcing rate limits, validating inputs, and generating secure headers/cookies
Requirements Covered :
  - R1 [WI] Reject dangerous double-extension uploads and validate MIME/signature -> FileUploadValidator.validate_upload
  - R2 [WI-COMMENT] Validate file signatures (magic bytes) and MIME types server-side before queue/processing -> FileUploadValidator._detect_magic_type, FileUploadValidator.validate_upload
  - R3 [WI] Prevent unlimited record creation and workflow queue exhaustion with rate limiting -> InMemoryRateLimiter.check_and_consume
  - R4 [WI] Enforce server-side input validation beyond UI restrictions -> ServerSideInputValidator.validate_record_payload
  - R5 [WI][WI-COMMENT] Issue secure auth cookies with HttpOnly, Secure, SameSite=Lax, Path=/ -> CookieSecurityBuilder.build_auth_cookie
  - R6 [WI] Disallow insecure HTTP and require HTTPS -> TransportSecurityEnforcer.validate_base_url, SecurityHeaderBuilder.build_headers
  - R7 [WI] Prevent clickjacking with X-Frame-Options / CSP frame-ancestors -> SecurityHeaderBuilder.build_headers
Where To Put This File : Place in a backend security/utilities module in the target project because these controls belong on the server side and can be called from upload, auth, and record-creation endpoints.
Before You Run :
  1. Use Python 3.10 or newer.
  2. No third-party packages are required; standard library only.
  3. If integrating into an API, expose environment variable names RATE_LIMIT_MAX_REQUESTS, RATE_LIMIT_WINDOW_SECONDS, MAX_FILENAME_LENGTH, MAX_TEXT_FIELD_LENGTH.
  4. Call these functions from your backend endpoints before queueing uploads, creating records, or issuing cookies.
How To Run     :
  1. From inside the 104091_2 folder run: python vapt_security_controls.py
  2. Optional sample import: python -c "from vapt_security_controls import demo; demo()"
Expected Result: The script prints sample validation results, secure headers, and a Set-Cookie header that demonstrate the required VAPT fixes.
Next Steps     :
  1. Wire FileUploadValidator into file upload endpoints before persistence or workflow queue submission.
  2. Wire InMemoryRateLimiter into record-creation endpoints using caller IP, user ID, or API key as the subject key.
  3. Replace in-memory rate limiting with Redis or the platform gateway for distributed deployments.
  4. Use SecurityHeaderBuilder and CookieSecurityBuilder in the HTTP response pipeline.
Assumptions    :
  - ASSUMPTION: not found in repo. Repo could not be read because Azure DevOps repo authentication failed.
  - ASSUMPTION: the backend can integrate pure-Python logic or translate the same rules into its runtime.
  - ASSUMPTION: secure cookies are intended for authentication/session tokens.
  - ASSUMPTION: HTTPS enforcement is represented here as configuration validation plus response headers because no live server framework was available from repo context.
"""

from __future__ import annotations

import ipaddress
import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import urlparse


# ------------------------------------------------------------
# Custom exceptions
# ------------------------------------------------------------


class SecurityValidationError(ValueError):
    """Raised when a security rule is violated.

    Why it exists:
        R1, R2, R4, R6 require server-side rejection when inputs or configuration
        violate security rules.
    Inputs:
        message text describing the violation.
    Output:
        Exception instance.
    Errors raised:
        This class itself is raised by validator methods.
    """


class RateLimitExceededError(RuntimeError):
    """Raised when a caller exceeds the allowed request volume.

    Why it exists:
        R3 requires request throttling to prevent unlimited record creation and
        workflow queue exhaustion.
    Inputs:
        message text describing when retry is allowed.
    Output:
        Exception instance.
    Errors raised:
        This class itself is raised by InMemoryRateLimiter.check_and_consume.
    """


# ------------------------------------------------------------
# Data models
# ------------------------------------------------------------


@dataclass(frozen=True)
class UploadValidationResult:
    """Represents the outcome of server-side upload validation.

    Why it exists:
        R1 and R2 require a structured outcome that an API layer can log, return,
        or use before queueing/processing.
    Inputs:
        safe_filename, detected_type, declared_mime_type, size_bytes.
    Output:
        Immutable result object.
    Errors raised:
        None. Errors occur before creation.
    """

    safe_filename: str
    detected_type: str
    declared_mime_type: str
    size_bytes: int


@dataclass(frozen=True)
class RateLimitDecision:
    """Represents the outcome of a rate-limit check.

    Why it exists:
        R3 needs a return model that can be translated into HTTP 429 headers.
    Inputs:
        allowed, remaining, retry_after_seconds, window_seconds, limit.
    Output:
        Immutable result object.
    Errors raised:
        None.
    """

    allowed: bool
    remaining: int
    retry_after_seconds: int
    window_seconds: int
    limit: int


@dataclass(frozen=True)
class RecordPayload:
    """Represents a sample backend payload that must be validated server-side.

    Why it exists:
        R4 requires server-side validation for record creation even if the UI has
        already applied restrictions.
    Inputs:
        record_name, owner_email, status, priority, source_ip, notes.
    Output:
        Immutable payload model.
    Errors raised:
        None.
    """

    record_name: str
    owner_email: str
    status: str
    priority: int
    source_ip: str
    notes: str = ""


# ------------------------------------------------------------
# File upload validation
# ------------------------------------------------------------


class FileUploadValidator:
    """Validates uploaded files using filename, MIME, and magic bytes.

    Why it exists:
        R1 and R2 require backend-side rejection of dangerous double-extension
        files and verification of MIME/signature before files are queued or
        processed.
    Inputs:
        Allowed extension policy and size limits configured at construction time.
    Output:
        UploadValidationResult on success.
    Errors raised:
        SecurityValidationError for invalid names, MIME mismatches, unsupported
        signatures, or dangerous extensions.
    """

    _DANGEROUS_EXECUTABLE_EXTENSIONS = {
        ".exe", ".bat", ".cmd", ".com", ".cpl", ".dll", ".jar", ".js",
        ".jse", ".msi", ".msp", ".pif", ".ps1", ".scr", ".sh", ".vbs"
    }

    _ALLOWED_EXTENSIONS = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".txt": "text/plain",
    }

    def __init__(self, max_size_bytes: int = 10 * 1024 * 1024, max_filename_length: int = 120) -> None:
        """Create a file validator with conservative defaults.

        Why it exists:
            R1/R2 need consistent backend-side enforcement.
        Inputs:
            max_size_bytes: maximum upload size.
            max_filename_length: maximum safe file name length.
        Output:
            Initialized validator.
        Errors raised:
            ValueError if constructor arguments are invalid.
        """
        if max_size_bytes <= 0:
            raise ValueError("max_size_bytes must be positive")
        if max_filename_length <= 0:
            raise ValueError("max_filename_length must be positive")
        self.max_size_bytes = max_size_bytes
        self.max_filename_length = max_filename_length

    def validate_upload(self, filename: str, content: bytes, declared_mime_type: str) -> UploadValidationResult:
        """Validate an uploaded file before queueing or processing it.

        Why it exists:
            R1 and R2 require the backend API to reject dangerous double-extension
            uploads and verify MIME/signature server-side.
        Inputs:
            filename: original file name from the request.
            content: raw file bytes.
            declared_mime_type: MIME type received from the request.
        Output:
            UploadValidationResult if the file is safe.
        Errors raised:
            SecurityValidationError for invalid file names, signatures, MIME
            mismatches, unsupported extensions, and excessive size.
        """
        # R1: reject missing or malformed names immediately.
        normalized_filename = self._normalize_filename(filename)

        # R1: enforce size limit before any later processing or queue placement.
        if len(content) == 0:
            raise SecurityValidationError("Uploaded file is empty.")
        if len(content) > self.max_size_bytes:
            raise SecurityValidationError(f"Uploaded file exceeds {self.max_size_bytes} bytes limit.")

        # R1: reject double extensions such as '.exe.pdf' or '.bat.pdf'.
        self._reject_dangerous_double_extension(normalized_filename)

        # R1: ensure the final extension itself is allowed by policy.
        final_extension = self._extract_extension(normalized_filename)
        if final_extension not in self._ALLOWED_EXTENSIONS:
            allowed = ", ".join(sorted(self._ALLOWED_EXTENSIONS))
            raise SecurityValidationError(f"Extension '{final_extension}' is not allowed. Allowed: {allowed}")

        # R2: detect the type from magic bytes where possible.
        detected_type = self._detect_magic_type(content, final_extension)

        # R2: ensure the client-declared MIME matches the allowed policy.
        expected_mime = self._ALLOWED_EXTENSIONS[final_extension]
        normalized_declared_mime = (declared_mime_type or "").strip().lower()
        if normalized_declared_mime != expected_mime:
            raise SecurityValidationError(
                f"Declared MIME '{declared_mime_type}' does not match expected '{expected_mime}' for extension '{final_extension}'."
            )

        # R2: ensure the detected content matches the allowed policy.
        if detected_type != expected_mime:
            raise SecurityValidationError(
                f"File signature indicates '{detected_type}', expected '{expected_mime}'."
            )

        return UploadValidationResult(
            safe_filename=normalized_filename,
            detected_type=detected_type,
            declared_mime_type=normalized_declared_mime,
            size_bytes=len(content),
        )

    def _normalize_filename(self, filename: str) -> str:
        """Normalize and validate a supplied file name.

        Why it exists:
            R1 needs filename sanitization before extension checks.
        Inputs:
            filename string from user input.
        Output:
            Trimmed filename.
        Errors raised:
            SecurityValidationError when the name is unsafe.
        """
        candidate = (filename or "").strip()
        if not candidate:
            raise SecurityValidationError("Filename is required.")
        if len(candidate) > self.max_filename_length:
            raise SecurityValidationError(f"Filename exceeds {self.max_filename_length} characters.")
        if "/" in candidate or "\\" in candidate:
            raise SecurityValidationError("Filename must not contain path separators.")
        if candidate.startswith("."):
            raise SecurityValidationError("Hidden or extension-only filenames are not allowed.")
        if not re.fullmatch(r"[A-Za-z0-9._ -]+", candidate):
            raise SecurityValidationError("Filename contains unsupported characters.")
        return candidate

    def _extract_extension(self, filename: str) -> str:
        """Extract the final extension from a file name.

        Why it exists:
            R1 requires policy checks based on final extension.
        Inputs:
            Safe filename.
        Output:
            Lower-case extension including leading dot.
        Errors raised:
            SecurityValidationError if no extension is present.
        """
        if "." not in filename:
            raise SecurityValidationError("Filename must include an extension.")
        return "." + filename.rsplit(".", 1)[1].lower()

    def _reject_dangerous_double_extension(self, filename: str) -> None:
        """Reject filenames that hide dangerous executable extensions.

        Why it exists:
            R1 explicitly calls out dangerous double-extension files such as
            '.exe.pdf' and '.bat.pdf'.
        Inputs:
            Safe filename.
        Output:
            None.
        Errors raised:
            SecurityValidationError when a dangerous intermediate extension exists.
        """
        parts = filename.lower().split(".")
        if len(parts) <= 2:
            return
        intermediate_extensions = {f".{part}" for part in parts[1:-1] if part}
        dangerous_found = sorted(intermediate_extensions & self._DANGEROUS_EXECUTABLE_EXTENSIONS)
        if dangerous_found:
            raise SecurityValidationError(
                f"Dangerous double-extension detected: {' ,'.join(dangerous_found)} in '{filename}'."
            )

    def _detect_magic_type(self, content: bytes, final_extension: str) -> str:
        """Detect MIME-like type from magic bytes or conservative text checks.

        Why it exists:
            R2 requires server-side signature validation before processing.
        Inputs:
            content bytes and final extension.
        Output:
            Detected MIME type string.
        Errors raised:
            SecurityValidationError when the signature is unsupported or unsafe.
        """
        # R2: recognize PDF signature.
        if content.startswith(b"%PDF-"):
            return "application/pdf"

        # R2: recognize PNG signature.
        if content.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"

        # R2: recognize JPEG signature.
        if content.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"

        # R2: allow plain text only if bytes decode as UTF-8 and contain printable text.
        if final_extension == ".txt":
            try:
                decoded = content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise SecurityValidationError("Text file is not valid UTF-8.") from exc
            if not decoded.strip():
                raise SecurityValidationError("Text file must contain visible content.")
            return "text/plain"

        raise SecurityValidationError("Unsupported or mismatched file signature.")


# ------------------------------------------------------------
# Rate limiting
# ------------------------------------------------------------


class InMemoryRateLimiter:
    """Enforces a fixed-window sliding rate limit for record creation.

    Why it exists:
        R3 requires protection against unlimited record creation and workflow
        queue exhaustion.
    Inputs:
        max_requests and window_seconds define the throttle policy.
    Output:
        RateLimitDecision when allowed; raises on limit breach.
    Errors raised:
        RateLimitExceededError when the caller exceeded the configured rate.
    """

    def __init__(self, max_requests: int = 10, window_seconds: int = 60) -> None:
        """Create a new in-memory rate limiter.

        Why it exists:
            R3 needs a reusable throttling helper for backend endpoints.
        Inputs:
            max_requests: number of requests permitted in the window.
            window_seconds: sliding window length in seconds.
        Output:
            Initialized rate limiter.
        Errors raised:
            ValueError if policy values are invalid.
        """
        if max_requests <= 0:
            raise ValueError("max_requests must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._events: Dict[str, Deque[float]] = defaultdict(deque)

    def check_and_consume(self, subject_key: str, now: Optional[float] = None) -> RateLimitDecision:
        """Consume one request for a subject or raise if the limit is exceeded.

        Why it exists:
            R3 requires throttling before record creation and workflow queueing.
        Inputs:
            subject_key: user ID, IP, API key, or composite identity.
            now: optional epoch timestamp for deterministic testing.
        Output:
            RateLimitDecision if allowed.
        Errors raised:
            RateLimitExceededError when the request must be rejected.
        """
        # R3: require a stable subject key to prevent anonymous unlimited access.
        normalized_key = (subject_key or "").strip()
        if not normalized_key:
            raise SecurityValidationError("Rate limit subject key is required.")

        current_time = time.time() if now is None else now
        bucket = self._events[normalized_key]
        cutoff = current_time - self.window_seconds

        # R3: discard expired events outside the sliding window.
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        # R3: reject once the bucket already contains the configured request count.
        if len(bucket) >= self.max_requests:
            retry_after_seconds = max(1, int(bucket[0] + self.window_seconds - current_time))
            raise RateLimitExceededError(
                f"Rate limit exceeded for '{normalized_key}'. Retry after {retry_after_seconds} seconds."
            )

        # R3: consume the request only after validation passes.
        bucket.append(current_time)
        remaining = self.max_requests - len(bucket)
        return RateLimitDecision(
            allowed=True,
            remaining=remaining,
            retry_after_seconds=0,
            window_seconds=self.window_seconds,
            limit=self.max_requests,
        )


# ------------------------------------------------------------
# Server-side input validation
# ------------------------------------------------------------


class ServerSideInputValidator:
    """Validates record-creation payloads on the server.

    Why it exists:
        R4 requires backend validation so UI restrictions cannot be bypassed by
        direct API requests.
    Inputs:
        Payload model plus configured status rules and size limits.
    Output:
        Sanitized mapping ready for service or persistence layers.
    Errors raised:
        SecurityValidationError when any field violates policy.
    """

    _ALLOWED_STATUSES = {"NEW", "IN_PROGRESS", "COMPLETED", "REJECTED"}

    def __init__(self, max_text_field_length: int = 500) -> None:
        """Create a new payload validator.

        Why it exists:
            R4 needs centralized, reusable input validation logic.
        Inputs:
            max_text_field_length: maximum permitted note length.
        Output:
            Initialized validator.
        Errors raised:
            ValueError if the limit is invalid.
        """
        if max_text_field_length <= 0:
            raise ValueError("max_text_field_length must be positive")
        self.max_text_field_length = max_text_field_length

    def validate_record_payload(self, payload: RecordPayload) -> Mapping[str, object]:
        """Validate and sanitize a record payload.

        Why it exists:
            R4 requires backend-side validation of data types, ranges, and
            allowed values before record creation.
        Inputs:
            payload dataclass received from an API layer.
        Output:
            Sanitized mapping with normalized values.
        Errors raised:
            SecurityValidationError for malformed names, emails, status values,
            priority range errors, IP errors, or oversized notes.
        """
        # R4: validate record name because UI restrictions can be bypassed.
        record_name = self._validate_record_name(payload.record_name)

        # R4: validate email format server-side.
        owner_email = self._validate_email(payload.owner_email)

        # R4: enforce server-side allow-list for status values.
        status = self._validate_status(payload.status)

        # R4: enforce numeric range constraints on priority.
        priority = self._validate_priority(payload.priority)

        # R4: validate IP input to reject malformed or injected values.
        source_ip = self._validate_ip(payload.source_ip)

        # R4: bound free-text length and remove dangerous control characters.
        notes = self._validate_notes(payload.notes)

        return {
            "record_name": record_name,
            "owner_email": owner_email,
            "status": status,
            "priority": priority,
            "source_ip": source_ip,
            "notes": notes,
        }

    def _validate_record_name(self, value: str) -> str:
        """Validate a record name field.

        Why it exists:
            R4 requires strict server-side validation for key business fields.
        Inputs:
            Raw record_name string.
        Output:
            Sanitized record name.
        Errors raised:
            SecurityValidationError when invalid.
        """
        candidate = (value or "").strip()
        if not candidate:
            raise SecurityValidationError("record_name is required.")
        if len(candidate) > 100:
            raise SecurityValidationError("record_name must be 100 characters or fewer.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _\-]{1,99}", candidate):
            raise SecurityValidationError("record_name contains unsupported characters.")
        return candidate

    def _validate_email(self, value: str) -> str:
        """Validate an email address.

        Why it exists:
            R4 requires server-side email validation.
        Inputs:
            Raw email value.
        Output:
            Lower-case normalized email.
        Errors raised:
            SecurityValidationError when invalid.
        """
        candidate = (value or "").strip().lower()
        if not candidate:
            raise SecurityValidationError("owner_email is required.")
        if len(candidate) > 254:
            raise SecurityValidationError("owner_email is too long.")
        if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", candidate):
            raise SecurityValidationError("owner_email format is invalid.")
        return candidate

    def _validate_status(self, value: str) -> str:
        """Validate status against an allow-list.

        Why it exists:
            R4 requires backend enforcement of enumerated values.
        Inputs:
            Raw status string.
        Output:
            Upper-case normalized status.
        Errors raised:
            SecurityValidationError when invalid.
        """
        candidate = (value or "").strip().upper()
        if candidate not in self._ALLOWED_STATUSES:
            allowed = ", ".join(sorted(self._ALLOWED_STATUSES))
            raise SecurityValidationError(f"status must be one of: {allowed}")
        return candidate

    def _validate_priority(self, value: int) -> int:
        """Validate a priority range.

        Why it exists:
            R4 requires server-side numeric validation.
        Inputs:
            Raw priority value.
        Output:
            Integer priority.
        Errors raised:
            SecurityValidationError when invalid.
        """
        if not isinstance(value, int):
            raise SecurityValidationError("priority must be an integer.")
        if value < 1 or value > 5:
            raise SecurityValidationError("priority must be between 1 and 5.")
        return value

    def _validate_ip(self, value: str) -> str:
        """Validate a source IP address.

        Why it exists:
            R4 requires backend validation of network-origin metadata.
        Inputs:
            Raw IP string.
        Output:
            Canonical IP string.
        Errors raised:
            SecurityValidationError when invalid.
        """
        candidate = (value or "").strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError as exc:
            raise SecurityValidationError("source_ip must be a valid IPv4 or IPv6 address.") from exc

    def _validate_notes(self, value: str) -> str:
        """Validate and sanitize free-text notes.

        Why it exists:
            R4 requires server-side length and content enforcement.
        Inputs:
            Raw notes text.
        Output:
            Sanitized notes.
        Errors raised:
            SecurityValidationError when invalid.
        """
        candidate = (value or "").replace("\x00", "").strip()
        if len(candidate) > self.max_text_field_length:
            raise SecurityValidationError(
                f"notes must be {self.max_text_field_length} characters or fewer."
            )
        return candidate


# ------------------------------------------------------------
# Cookie and header security
# ------------------------------------------------------------


class CookieSecurityBuilder:
    """Builds secure Set-Cookie header values for authentication tokens.

    Why it exists:
        R5 and the latest work item comment require backend-issued cookies with
        HttpOnly, Secure, SameSite=Lax, and Path=/.
    Inputs:
        Cookie name, token value, and optional max age.
    Output:
        Set-Cookie header string.
    Errors raised:
        SecurityValidationError when name or value are invalid.
    """

    def build_auth_cookie(self, cookie_name: str, token_value: str, max_age_seconds: int = 3600) -> str:
        """Build a secure authentication cookie string.

        Why it exists:
            R5 requires backend auth endpoints to issue cookies with secure flags.
        Inputs:
            cookie_name: HTTP cookie name.
            token_value: token/session value to set.
            max_age_seconds: cookie lifetime in seconds.
        Output:
            Full Set-Cookie header value.
        Errors raised:
            SecurityValidationError when fields are invalid.
        """
        # R5: enforce safe cookie naming.
        normalized_name = (cookie_name or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", normalized_name):
            raise SecurityValidationError("cookie_name contains unsupported characters.")

        # R5: ensure a non-empty token is issued through headers instead of JS.
        normalized_value = (token_value or "").strip()
        if not normalized_value:
            raise SecurityValidationError("token_value is required.")
        if ";" in normalized_value or "\n" in normalized_value or "\r" in normalized_value:
            raise SecurityValidationError("token_value contains illegal cookie delimiter characters.")
        if max_age_seconds <= 0:
            raise SecurityValidationError("max_age_seconds must be positive.")

        # R5: set all required security attributes exactly once.
        return (
            f"{normalized_name}={normalized_value}; "
            f"Max-Age={max_age_seconds}; "
            "Path=/; HttpOnly; Secure; SameSite=Lax"
        )


class TransportSecurityEnforcer:
    """Validates that configured application URLs use HTTPS.

    Why it exists:
        R6 requires insecure HTTP access to be disabled and replaced with HTTPS.
    Inputs:
        Base URL string from environment or config.
    Output:
        Sanitized HTTPS URL.
    Errors raised:
        SecurityValidationError when the scheme is not HTTPS.
    """

    def validate_base_url(self, base_url: str) -> str:
        """Validate that the configured application URL uses HTTPS only.

        Why it exists:
            R6 requires transport encryption instead of plaintext HTTP.
        Inputs:
            base_url string from configuration.
        Output:
            Normalized base URL string.
        Errors raised:
            SecurityValidationError when the URL is blank, malformed, or HTTP.
        """
        candidate = (base_url or "").strip()
        if not candidate:
            raise SecurityValidationError("base_url is required.")
        parsed = urlparse(candidate)
        if parsed.scheme.lower() != "https":
            raise SecurityValidationError("Only HTTPS URLs are allowed for application access.")
        if not parsed.netloc:
            raise SecurityValidationError("base_url must include a host.")
        return candidate.rstrip("/")


class SecurityHeaderBuilder:
    """Creates secure response headers for clickjacking and HTTPS protection.

    Why it exists:
        R6 and R7 require HTTP security headers that prevent insecure transport and
        clickjacking.
    Inputs:
        None.
    Output:
        Mapping of headers to add to responses.
    Errors raised:
        None.
    """

    def build_headers(self) -> Mapping[str, str]:
        """Build security headers for protected application responses.

        Why it exists:
            R6 requires HTTPS hardening and R7 requires clickjacking protection.
        Inputs:
            None.
        Output:
            Dictionary of response headers.
        Errors raised:
            None.
        """
        return {
            # R7: explicit clickjacking protection requested by the story.
            "X-Frame-Options": "DENY",
            # R7: modern equivalent protection for frame embedding.
            "Content-Security-Policy": "frame-ancestors 'none'; upgrade-insecure-requests",
            # R6: instruct browsers to stay on HTTPS.
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
            # Additional low-risk hardening that supports secure defaults.
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
        }


# ------------------------------------------------------------
# Demo / usage helper
# ------------------------------------------------------------


def demo() -> None:
    """Run a small guided demonstration of the security controls.

    Why it exists:
        Support for R1-R7. It gives integrators a runnable walkthrough without
        requiring a web framework.
    Inputs:
        None.
    Output:
        Prints demonstration results to stdout.
    Errors raised:
        Propagates exceptions if a demo rule fails unexpectedly.
    """
    print("--- VAPT security controls demo ---")

    # ---- Step 1: validate a safe PDF upload ----
    upload_validator = FileUploadValidator()
    pdf_bytes = b"%PDF-1.7\n%Fake PDF content for validation demo\n"
    upload_result = upload_validator.validate_upload(
        filename="security_report.pdf",
        content=pdf_bytes,
        declared_mime_type="application/pdf",
    )
    print(f"Upload accepted: {upload_result}")

    # ---- Step 2: enforce server-side input validation ----
    payload_validator = ServerSideInputValidator()
    payload = RecordPayload(
        record_name="Queue Request 01",
        owner_email="owner@example.test",
        status="NEW",
        priority=3,
        source_ip="203.0.113.10",
        notes="Created from secure backend validation demo.",
    )
    sanitized_payload = payload_validator.validate_record_payload(payload)
    print(f"Payload accepted: {sanitized_payload}")

    # ---- Step 3: consume a rate-limited action ----
    rate_limiter = InMemoryRateLimiter(max_requests=2, window_seconds=60)
    decision = rate_limiter.check_and_consume("user:owner@example.test", now=1_000.0)
    print(f"Rate limit decision: {decision}")

    # ---- Step 4: build secure cookies and headers ----
    cookie_header = CookieSecurityBuilder().build_auth_cookie("access_token", "demo-token-value")
    security_headers = SecurityHeaderBuilder().build_headers()
    validated_url = TransportSecurityEnforcer().validate_base_url("https://example.test/app")
    print(f"Set-Cookie: {cookie_header}")
    print(f"Headers: {security_headers}")
    print(f"Validated HTTPS URL: {validated_url}")


if __name__ == "__main__":
    demo()

"""
User Story     : 104091 - fix medium issue for vapt report
Version        : 104091 (CODE/Code_Output_New/104091/security_controls.py)
File           : security_controls.py - Standalone backend security controls for VAPT medium findings
Requirements Covered :
  - R1 [WI] -> FileUploadValidator.validate_upload rejects dangerous or double-extension uploads
  - R2 [WI-COMMENT] -> FileUploadValidator.validate_upload and _matches_magic_bytes validate MIME type and file signatures
  - R3 [WI] -> InMemoryRateLimiter.check_and_record limits record creation and workflow queue exhaustion
  - R4 [WI] -> RecordInputValidator.validate_record_payload enforces server-side validation beyond UI restrictions
  - R5 [WI][WI-COMMENT] -> CookieFactory.build_auth_cookie creates secure auth cookies with HttpOnly, Secure, SameSite=Lax, Path=/
  - AC1 [WI] -> CookieFactory.build_auth_cookie includes HttpOnly
  - AC2 [WI-COMMENT] -> CookieFactory.build_auth_cookie includes Secure, SameSite=Lax and Path=/
  - AC3 [WI] -> SecurityHeaderFactory.default_headers adds clickjacking protections
  - AC4 [WI] -> HttpsPolicyValidator.ensure_https validates HTTPS-only backend policy
Where To Put This File : Place this file in the backend service layer or shared security utilities package because it contains reusable validation, cookie, rate-limiting and header helpers needed by API endpoints and middleware.
Before You Run :
  1. Use Python 3.10 or later.
  2. No install command is required because this file uses only the Python standard library.
  3. If integrating into an application, configure environment variables as needed: AUTH_COOKIE_NAME, RATE_LIMIT_MAX_REQUESTS, RATE_LIMIT_WINDOW_SECONDS, APP_ENV.
  4. Wire FileUploadValidator into the upload API before queueing/processing files.
  5. Wire RecordInputValidator into record creation/update endpoints.
  6. Use CookieFactory in login/token/refresh endpoints when returning Set-Cookie headers.
  7. Add SecurityHeaderFactory and HttpsPolicyValidator through framework middleware, filters or interceptors.
How To Run     : python CODE/Code_Output_New/104091/security_controls.py
Expected Result: The script prints a guided demo showing upload validation, secure cookie creation, rate limiting decisions, security headers and HTTPS policy validation.
Next Steps     : Replace in-memory rate limiting with a shared store for multi-instance deployments, expand allowed upload types according to business rules, and connect these helpers to the target framework endpoints and middleware.
Assumptions    :
  - ASSUMPTION: not found in repo. The provided repositories could not be read because the repo tool returned authentication errors.
  - ASSUMPTION: standalone Python is used because repo framework and conventions could not be inspected.
  - ASSUMPTION: safe upload types currently include PDF, PNG, JPEG and TXT; extend as required.
  - ASSUMPTION: record payload fields title, description, priority, ownerEmail and tags represent the server-side validation need because the exact request schema was not specified.
  - ASSUMPTION: HTTPS enforcement and security headers are provided as framework-agnostic helpers for later integration.
"""

from __future__ import annotations

# ---- Step 1: import only standard-library modules so the file runs standalone ----
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
import re
import time
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


# ---- Step 2: define custom exceptions so calling code can map failures to API responses ----
class SecurityValidationError(ValueError):
    """
    R1/R2/R4/AC4: Raised when upload content, request payloads or request scheme violate security rules.

    Why it exists:
    - gives the host API a single predictable exception type for 400/403 style responses

    Inputs:
    - message describing the violated rule

    Output:
    - exception instance
    """


class RateLimitExceededError(RuntimeError):
    """
    R3: Raised when a caller exceeds the allowed creation rate within the configured time window.

    Why it exists:
    - lets the host API translate the rate-limit result into HTTP 429 or queue protection logic
    """


# ---- Step 3: create small dataclasses so integration code receives structured results ----
@dataclass(frozen=True)
class UploadValidationResult:
    """
    R1/R2: Immutable result describing a validated upload.

    Inputs:
    - sanitized_file_name: normalized file name accepted by server-side validation
    - extension: final allowed extension
    - mime_type: verified MIME type
    - size_bytes: size of accepted payload

    Output:
    - structured validation result for the caller
    """

    sanitized_file_name: str
    extension: str
    mime_type: str
    size_bytes: int


@dataclass(frozen=True)
class RateLimitDecision:
    """
    R3: Immutable result returned by the rate limiter after a request is recorded.

    Inputs:
    - allowed: whether the request is permitted
    - requests_used: count consumed in the current window
    - requests_remaining: count left in the current window
    - retry_after_seconds: seconds until retry when blocked, else 0

    Output:
    - structured rate-limit decision for response headers/logging
    """

    allowed: bool
    requests_used: int
    requests_remaining: int
    retry_after_seconds: int


class FileUploadValidator:
    """
    R1/R2: Validates uploads on the server side so UI restrictions cannot be bypassed with crafted API requests.

    Why it exists:
    - the work item explicitly calls for server-side rejection of dangerous double-extension files
    - the latest actionable comment also requires MIME type and file signature validation before queueing/processing

    Inputs:
    - original_file_name: file name received from the client
    - content: raw bytes uploaded by the client
    - mime_type: declared MIME type from the request

    Output:
    - UploadValidationResult when validation passes

    Errors raised:
    - SecurityValidationError when the file name, MIME type, extension, magic bytes or size is invalid
    """

    # R1/R2: allowlist only the safe types assumed for business uploads until product rules specify more.
    ALLOWED_TYPES: Dict[str, Dict[str, object]] = {
        ".pdf": {"mime": "application/pdf", "magic": [b"%PDF-"]},
        ".png": {"mime": "image/png", "magic": [b"\x89PNG\r\n\x1a\n"]},
        ".jpg": {"mime": "image/jpeg", "magic": [b"\xff\xd8\xff"]},
        ".jpeg": {"mime": "image/jpeg", "magic": [b"\xff\xd8\xff"]},
        ".txt": {"mime": "text/plain", "magic": []},
    }

    # R1: explicitly block executable/script-style extensions and archive shortcuts commonly used in double-extension attacks.
    DANGEROUS_EXTENSIONS = {
        ".exe", ".bat", ".cmd", ".com", ".msi", ".sh", ".ps1", ".js", ".jar", ".scr",
        ".vbs", ".php", ".py", ".pl", ".rb", ".dll", ".so", ".apk", ".zip", ".7z",
    }

    SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9._ -]{1,255}$")

    def __init__(self, max_size_bytes: int = 10 * 1024 * 1024) -> None:
        """
        R1/R2: Configure maximum upload size.

        Inputs:
        - max_size_bytes: upper bound for accepted file payload size

        Output:
        - validator instance
        """
        self.max_size_bytes = max_size_bytes

    def validate_upload(self, original_file_name: str, content: bytes, mime_type: str) -> UploadValidationResult:
        """
        R1/R2: Validate file name, double extension risk, allowed extension, MIME type, magic bytes and size.

        Inputs:
        - original_file_name: client-supplied file name
        - content: uploaded file bytes
        - mime_type: MIME type declared in the request

        Output:
        - UploadValidationResult for accepted uploads

        Errors raised:
        - SecurityValidationError for any rule violation
        """
        # R1: reject missing names because blank names bypass extension checks and produce unsafe storage behavior.
        if not original_file_name or not original_file_name.strip():
            raise SecurityValidationError("Upload rejected: file name is required.")

        sanitized_name = Path(original_file_name).name.strip()

        # R1: reject path traversal and unexpected characters rather than trying to preserve unsafe names.
        if sanitized_name != original_file_name.strip() or not self.SAFE_NAME_PATTERN.fullmatch(sanitized_name):
            raise SecurityValidationError("Upload rejected: file name contains invalid or unsafe characters.")

        # R1: require at least one extension so the backend can enforce the allowlist correctly.
        segments = sanitized_name.split(".")
        if len(segments) < 2:
            raise SecurityValidationError("Upload rejected: file extension is required.")

        extensions = [f".{segment.lower()}" for segment in segments[1:] if segment]
        if not extensions:
            raise SecurityValidationError("Upload rejected: file extension is required.")

        final_extension = extensions[-1]

        # R1: reject any dangerous extension appearing before the final extension, such as report.exe.pdf.
        dangerous_in_chain = [ext for ext in extensions[:-1] if ext in self.DANGEROUS_EXTENSIONS]
        if dangerous_in_chain:
            raise SecurityValidationError(
                f"Upload rejected: dangerous double extension detected ({', '.join(dangerous_in_chain)})."
            )

        # R1: also reject when the final extension itself is dangerous.
        if final_extension in self.DANGEROUS_EXTENSIONS:
            raise SecurityValidationError(f"Upload rejected: file type {final_extension} is not allowed.")

        # R1/R2: require the final extension to be on the allowlist.
        if final_extension not in self.ALLOWED_TYPES:
            raise SecurityValidationError(f"Upload rejected: file type {final_extension} is not permitted.")

        # R2: reject empty files and oversized files before deeper inspection or queueing.
        size_bytes = len(content)
        if size_bytes == 0:
            raise SecurityValidationError("Upload rejected: file is empty.")
        if size_bytes > self.max_size_bytes:
            raise SecurityValidationError(
                f"Upload rejected: file exceeds maximum allowed size of {self.max_size_bytes} bytes."
            )

        allowed_spec = self.ALLOWED_TYPES[final_extension]
        expected_mime = str(allowed_spec["mime"])

        # R2: declared MIME type must match the allowed type for the selected extension.
        if mime_type.strip().lower() != expected_mime.lower():
            raise SecurityValidationError(
                f"Upload rejected: MIME type {mime_type!r} does not match expected {expected_mime!r}."
            )

        # R2: verify magic bytes for binary formats so renamed executables cannot bypass extension checks.
        if not self._matches_magic_bytes(content, list(allowed_spec["magic"])):
            raise SecurityValidationError("Upload rejected: file signature does not match the declared file type.")

        return UploadValidationResult(
            sanitized_file_name=sanitized_name,
            extension=final_extension,
            mime_type=expected_mime,
            size_bytes=size_bytes,
        )

    @staticmethod
    def _matches_magic_bytes(content: bytes, signatures: Sequence[bytes]) -> bool:
        """
        R2: Validate file signatures for binary file types.

        Inputs:
        - content: raw upload bytes
        - signatures: acceptable magic-byte prefixes; empty list means no binary signature requirement

        Output:
        - True when content matches at least one signature or when signature checking is intentionally not required
        """
        # R2: text/plain has no stable magic bytes across all files, so an empty signature list is accepted.
        if not signatures:
            return True
        return any(content.startswith(signature) for signature in signatures)


class CookieFactory:
    """
    R5/AC1/AC2: Creates secure authentication cookies using backend-controlled Set-Cookie attributes.

    Why it exists:
    - the latest work item comment states frontend code cannot set HttpOnly and backend auth endpoints must do so

    Inputs:
    - cookie_name: name of the auth cookie
    - token_value: opaque token value
    - max_age_seconds: lifetime of the cookie

    Output:
    - string containing a complete Set-Cookie header value

    Errors raised:
    - SecurityValidationError for invalid cookie names or empty token values
    """

    COOKIE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")

    @classmethod
    def build_auth_cookie(
        cls,
        cookie_name: str,
        token_value: str,
        max_age_seconds: int,
        same_site: str = "Lax",
        path: str = "/",
    ) -> str:
        """
        R5/AC1/AC2: Create a secure auth cookie header with required flags.

        Inputs:
        - cookie_name: backend cookie name
        - token_value: opaque auth token or session id
        - max_age_seconds: positive lifetime in seconds
        - same_site: SameSite policy, default Lax per work item comment
        - path: cookie path, default '/'

        Output:
        - Set-Cookie header value

        Errors raised:
        - SecurityValidationError for invalid name/value/lifetime
        """
        # R5: prevent malformed or unsafe cookie names from being emitted by the backend.
        if not cls.COOKIE_NAME_PATTERN.fullmatch(cookie_name):
            raise SecurityValidationError("Cookie rejected: invalid cookie name.")
        if not token_value:
            raise SecurityValidationError("Cookie rejected: token value is required.")
        if max_age_seconds <= 0:
            raise SecurityValidationError("Cookie rejected: max_age_seconds must be greater than zero.")

        expires_at = datetime.now(timezone.utc) + timedelta(seconds=max_age_seconds)
        expires_value = format_datetime(expires_at, usegmt=True)

        # AC1/AC2: include backend-controlled security attributes exactly as required by the story comment.
        parts = [
            f"{cookie_name}={token_value}",
            f"Max-Age={max_age_seconds}",
            f"Expires={expires_value}",
            f"Path={path}",
            f"SameSite={same_site}",
            "HttpOnly",
            "Secure",
        ]
        return "; ".join(parts)


class InMemoryRateLimiter:
    """
    R3: Simple in-memory rate limiter to protect record creation endpoints and workflow queues.

    Why it exists:
    - the story explicitly calls for rate limiting to stop unlimited record creation and queue exhaustion

    Inputs:
    - max_requests: allowed request count in the time window
    - window_seconds: rolling time window length

    Output:
    - RateLimitDecision after each check

    Errors raised:
    - RateLimitExceededError when the limit is exceeded and fail_open is False
    """

    def __init__(self, max_requests: int = 10, window_seconds: int = 60, fail_open: bool = False) -> None:
        """
        R3: Configure rate limit capacity and window.
        """
        if max_requests <= 0 or window_seconds <= 0:
            raise SecurityValidationError("Rate limiter configuration must be positive.")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.fail_open = fail_open
        self._request_times: Dict[str, List[float]] = {}

    def check_and_record(self, client_key: str) -> RateLimitDecision:
        """
        R3: Record a request for a client and determine whether it is allowed.

        Inputs:
        - client_key: stable caller identity, such as user id, tenant id or IP + endpoint tuple

        Output:
        - RateLimitDecision with allow/block result and retry timing

        Errors raised:
        - SecurityValidationError for blank client keys
        - RateLimitExceededError when over limit and fail_open is False
        """
        if not client_key or not client_key.strip():
            raise SecurityValidationError("Rate limit key is required.")

        now = time.time()
        window_start = now - self.window_seconds

        # R3: prune expired entries so the limiter tracks only the active window.
        active_times = [timestamp for timestamp in self._request_times.get(client_key, []) if timestamp > window_start]

        if len(active_times) >= self.max_requests:
            oldest_active = min(active_times)
            retry_after_seconds = max(1, int((oldest_active + self.window_seconds) - now))
            decision = RateLimitDecision(
                allowed=False,
                requests_used=len(active_times),
                requests_remaining=0,
                retry_after_seconds=retry_after_seconds,
            )
            if not self.fail_open:
                raise RateLimitExceededError(
                    f"Rate limit exceeded for {client_key}. Retry after {retry_after_seconds} seconds."
                )
            return decision

        # R3: count the current request only after confirming capacity remains in the active window.
        active_times.append(now)
        self._request_times[client_key] = active_times
        used = len(active_times)
        return RateLimitDecision(
            allowed=True,
            requests_used=used,
            requests_remaining=max(0, self.max_requests - used),
            retry_after_seconds=0,
        )


class RecordInputValidator:
    """
    R4: Enforces backend validation for record payloads so API callers cannot bypass UI restrictions.

    Why it exists:
    - the story explicitly requires server-side input validation

    Inputs:
    - payload: dict-like request body represented as a Python dictionary

    Output:
    - sanitized payload dictionary safe for downstream processing

    Errors raised:
    - SecurityValidationError when required fields are missing or values break validation rules
    """

    ALLOWED_PRIORITIES = {"LOW", "MEDIUM", "HIGH"}
    EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")

    @classmethod
    def validate_record_payload(cls, payload: Dict[str, object]) -> Dict[str, object]:
        """
        R4: Validate and sanitize record creation input.

        Inputs:
        - payload: expected keys include title, description, priority, ownerEmail and optional tags

        Output:
        - sanitized payload with normalized values

        Errors raised:
        - SecurityValidationError for invalid input
        """
        if not isinstance(payload, dict):
            raise SecurityValidationError("Payload rejected: request body must be a JSON object.")

        required_fields = ["title", "description", "priority", "ownerEmail"]
        missing_fields = [field for field in required_fields if field not in payload]
        if missing_fields:
            raise SecurityValidationError(
                f"Payload rejected: missing required fields: {', '.join(missing_fields)}."
            )

        title = cls._sanitize_text(payload.get("title"), field_name="title", max_length=120)
        description = cls._sanitize_text(payload.get("description"), field_name="description", max_length=2000)
        priority = str(payload.get("priority", "")).strip().upper()
        owner_email = str(payload.get("ownerEmail", "")).strip().lower()
        tags = payload.get("tags", [])

        # R4: priority must stay within approved server-side values even if the UI dropdown is bypassed.
        if priority not in cls.ALLOWED_PRIORITIES:
            raise SecurityValidationError(
                f"Payload rejected: priority must be one of {sorted(cls.ALLOWED_PRIORITIES)}."
            )

        # R4: validate email format server-side rather than trusting browser constraints.
        if not cls.EMAIL_PATTERN.fullmatch(owner_email):
            raise SecurityValidationError("Payload rejected: ownerEmail is invalid.")

        sanitized_tags = cls._validate_tags(tags)

        return {
            "title": title,
            "description": description,
            "priority": priority,
            "ownerEmail": owner_email,
            "tags": sanitized_tags,
        }

    @staticmethod
    def _sanitize_text(value: object, field_name: str, max_length: int) -> str:
        """
        R4: Normalize string fields, trim whitespace and block control characters.
        """
        if not isinstance(value, str):
            raise SecurityValidationError(f"Payload rejected: {field_name} must be a string.")
        sanitized = value.strip()
        if not sanitized:
            raise SecurityValidationError(f"Payload rejected: {field_name} is required.")
        if len(sanitized) > max_length:
            raise SecurityValidationError(
                f"Payload rejected: {field_name} exceeds maximum length of {max_length}."
            )
        if any(ord(char) < 32 and char not in {"\t", "\n", "\r"} for char in sanitized):
            raise SecurityValidationError(
                f"Payload rejected: {field_name} contains unsupported control characters."
            )
        return sanitized

    @staticmethod
    def _validate_tags(tags: object) -> List[str]:
        """
        R4: Validate optional tag lists so direct API callers cannot send malformed collections.
        """
        if tags in (None, ""):
            return []
        if not isinstance(tags, list):
            raise SecurityValidationError("Payload rejected: tags must be a list of strings.")
        sanitized_tags: List[str] = []
        for tag in tags:
            if not isinstance(tag, str):
                raise SecurityValidationError("Payload rejected: each tag must be a string.")
            cleaned = tag.strip()
            if not cleaned:
                raise SecurityValidationError("Payload rejected: tags cannot be blank.")
            if len(cleaned) > 30:
                raise SecurityValidationError("Payload rejected: tags cannot exceed 30 characters.")
            sanitized_tags.append(cleaned)
        return sanitized_tags


class SecurityHeaderFactory:
    """
    AC3: Produces secure response headers to mitigate clickjacking and related browser risks.

    Why it exists:
    - the work item explicitly calls for X-Frame-Options: DENY or CSP frame-ancestors 'none'

    Inputs:
    - none

    Output:
    - dictionary of recommended security headers for response middleware
    """

    @staticmethod
    def default_headers() -> Dict[str, str]:
        """
        AC3: Return recommended headers for clickjacking and browser hardening.
        """
        return {
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Cache-Control": "no-store",
        }


class HttpsPolicyValidator:
    """
    AC4: Framework-agnostic helper to enforce HTTPS-only access policy.

    Why it exists:
    - the work item says HTTP is enabled instead of HTTPS, so the backend must reject or redirect non-HTTPS requests

    Inputs:
    - scheme: request scheme such as http or https
    - forwarded_proto: optional proxy-forwarded protocol header value

    Output:
    - True when request is HTTPS-compliant

    Errors raised:
    - SecurityValidationError when a request is received over HTTP
    """

    @staticmethod
    def ensure_https(scheme: str, forwarded_proto: Optional[str] = None) -> bool:
        """
        AC4: Confirm the request arrived through HTTPS directly or through a trusted reverse proxy.
        """
        effective_scheme = (forwarded_proto or scheme or "").strip().lower()
        if effective_scheme != "https":
            raise SecurityValidationError("Request rejected: HTTPS is required.")
        return True


# ---- Step 4: provide a small demonstration so reviewers can run the file directly and inspect behavior ----
def _demo_upload_validation() -> None:
    """
    Demo helper showing a successful server-side file validation flow.
    """
    validator = FileUploadValidator()
    sample_pdf = b"%PDF-1.7\n%Fake but correctly signed sample content"
    result = validator.validate_upload("quarterly_report.pdf", sample_pdf, "application/pdf")
    print("Upload validation result:", result)


def _demo_cookie_creation() -> None:
    """
    Demo helper showing a secure Set-Cookie header.
    """
    cookie_header = CookieFactory.build_auth_cookie(
        cookie_name="AUTH_TOKEN",
        token_value="example-token-value",
        max_age_seconds=900,
    )
    print("Set-Cookie header:", cookie_header)


def _demo_rate_limiter() -> None:
    """
    Demo helper showing allowed and blocked calls using fail_open=True so the demo can continue printing output.
    """
    limiter = InMemoryRateLimiter(max_requests=2, window_seconds=60, fail_open=True)
    print("Rate limit decision 1:", limiter.check_and_record("demo-user"))
    print("Rate limit decision 2:", limiter.check_and_record("demo-user"))
    print("Rate limit decision 3:", limiter.check_and_record("demo-user"))


def _demo_record_validation() -> None:
    """
    Demo helper showing validated server-side input.
    """
    payload = {
        "title": "Create workflow request",
        "description": "Validated on the server before record creation.",
        "priority": "medium",
        "ownerEmail": "owner@example.test",
        "tags": ["security", "vapt"],
    }
    print("Validated payload:", RecordInputValidator.validate_record_payload(payload))


def _demo_headers_and_https() -> None:
    """
    Demo helper showing clickjacking headers and HTTPS policy validation.
    """
    print("Security headers:", SecurityHeaderFactory.default_headers())
    print("HTTPS allowed:", HttpsPolicyValidator.ensure_https("https"))


if __name__ == "__main__":
    # ---- Step 5: run the walkthrough-style demo when the script is executed directly ----
    print("=== 104091 security controls demonstration ===")
    _demo_upload_validation()
    _demo_cookie_creation()
    _demo_rate_limiter()
    _demo_record_validation()
    _demo_headers_and_https()
    print("=== demonstration complete ===")

/*
 * Story ID: 104091
 * Title: fix medium issue for vapt report
 * Language: Java — the requirement is a backend enterprise security remediation task and repo content was unavailable.
 *
 * What this code does:
 * Provides a single-file Spring-style backend implementation for the actionable backend VAPT findings called out in the work item:
 * 1) server-side file upload validation against dangerous double extensions, MIME types, and file signatures,
 * 2) rate limiting for record creation / workflow queue exhaustion prevention,
 * 3) server-side input validation to prevent bypass of UI restrictions,
 * 4) secure authentication cookie issuance with HttpOnly, Secure, SameSite=Lax, and Path=/,
 * 5) anti-clickjacking and HTTPS-enforcement headers.
 *
 * Most recent requirement note:
 * The latest detailed comment states issue 1 is not reproducible and backend implementation is specifically required for file validation and secure cookie handling; this file follows that latest refinement.
 *
 * Assumptions:
 * - Repo content could not be read, so this is a self-contained Spring-style single-file deliverable.
 * - Supporting DTOs, service classes, in-memory repository, and helper types are included here because they were not available from repo content.
 * - To keep this as one file, all classes are nested or package-private and no public type is used; if integrated into a real repo, rename/move types per project conventions.
 * - SQL/DDL is not required because persistence is represented with an in-memory repository placeholder.
 */

package com.ascendion.aava.security;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.Deque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Pattern;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseCookie;
import org.springframework.http.ResponseEntity;
import org.springframework.util.StringUtils;
import org.springframework.web.bind.annotation.CookieValue;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/vapt-security")
class VaptMediumIssueRemediation {

    // ASSUMPTION: not found in repo content
    private final SecureUploadService secureUploadService = new SecureUploadService();
    // ASSUMPTION: not found in repo content
    private final RecordCreationService recordCreationService = new RecordCreationService(new InMemoryRecordRepository());
    // ASSUMPTION: not found in repo content
    private final AuthCookieService authCookieService = new AuthCookieService();

    @PostMapping(value = "/upload", consumes = MediaType.MULTIPART_FORM_DATA_VALUE, produces = MediaType.APPLICATION_JSON_VALUE)
    ResponseEntity<ApiResponse<FileValidationResult>> uploadSecureDocument(
            @RequestParam("file") final MultipartFile file,
            @RequestHeader(value = "X-Forwarded-Proto", required = false) final String forwardedProto) throws IOException {

        final FileValidationResult result = secureUploadService.validateUpload(file);
        final HttpHeaders headers = SecurityHeaderFactory.buildHeaders(resolveHttps(forwardedProto));
        return new ResponseEntity<>(ApiResponse.success("File accepted for secure processing.", result), headers, HttpStatus.OK);
    }

    @PostMapping(value = "/records", consumes = MediaType.APPLICATION_JSON_VALUE, produces = MediaType.APPLICATION_JSON_VALUE)
    ResponseEntity<ApiResponse<RecordResponse>> createRecord(
            @RequestBody final RecordCreateRequest request,
            @RequestHeader(value = "X-Client-Id", required = false) final String clientId,
            @RequestHeader(value = "X-Forwarded-Proto", required = false) final String forwardedProto,
            final HttpServletRequest httpServletRequest) {

        final String requesterKey = RateLimitKeyResolver.resolve(clientId, httpServletRequest);
        final RecordResponse response = recordCreationService.createRecord(requesterKey, request);
        final HttpHeaders headers = SecurityHeaderFactory.buildHeaders(resolveHttps(forwardedProto));
        return new ResponseEntity<>(ApiResponse.success("Record created successfully.", response), headers, HttpStatus.CREATED);
    }

    @PostMapping(value = "/auth/login", consumes = MediaType.APPLICATION_JSON_VALUE, produces = MediaType.APPLICATION_JSON_VALUE)
    ResponseEntity<ApiResponse<LoginResponse>> login(
            @RequestBody final LoginRequest request,
            @RequestHeader(value = "X-Forwarded-Proto", required = false) final String forwardedProto,
            final HttpServletResponse servletResponse) {

        final boolean secureRequest = resolveHttps(forwardedProto);
        final LoginResponse loginResponse = authCookieService.login(request, servletResponse, secureRequest);
        final HttpHeaders headers = SecurityHeaderFactory.buildHeaders(secureRequest);
        return new ResponseEntity<>(ApiResponse.success("Authentication cookie issued.", loginResponse), headers, HttpStatus.OK);
    }

    @PostMapping(value = "/auth/refresh", produces = MediaType.APPLICATION_JSON_VALUE)
    ResponseEntity<ApiResponse<LoginResponse>> refresh(
            @CookieValue(name = "AAVA_AUTH", required = false) final String authCookie,
            @RequestHeader(value = "X-Forwarded-Proto", required = false) final String forwardedProto,
            final HttpServletResponse servletResponse) {

        final boolean secureRequest = resolveHttps(forwardedProto);
        final LoginResponse loginResponse = authCookieService.refresh(authCookie, servletResponse, secureRequest);
        final HttpHeaders headers = SecurityHeaderFactory.buildHeaders(secureRequest));
        return new ResponseEntity<>(ApiResponse.success("Authentication cookie refreshed.", loginResponse), headers, HttpStatus.OK);
    }

    private boolean resolveHttps(final String forwardedProto) {
        return forwardedProto == null || "https".equalsIgnoreCase(forwardedProto);
    }
}

// ASSUMPTION: not found in repo content
class SecureUploadService {

    private static final Set<String> ALLOWED_EXTENSIONS = Set.of("pdf", "png", "jpg", "jpeg", "csv", "txt");
    private static final Set<String> DANGEROUS_EXTENSIONS = Set.of(
            "exe", "bat", "cmd", "sh", "msi", "js", "jar", "com", "scr", "ps1", "vbs", "hta", "dll");
    private static final Map<String, List<byte[]>> MAGIC_SIGNATURES = createSignatures();
    private static final Map<String, Set<String>> MIME_BY_EXTENSION = createAllowedMimes();

    FileValidationResult validateUpload(final MultipartFile file) throws IOException {
        if (file == null || file.isEmpty()) {
            throw new ValidationException("Uploaded file is required.");
        }

        final String originalFilename = normalizeFileName(file.getOriginalFilename());
        final List<String> segments = splitExtensions(originalFilename);
        if (segments.isEmpty()) {
            throw new ValidationException("Uploaded file must include an allowed extension.");
        }

        final String finalExtension = segments.get(segments.size() - 1);
        if (!ALLOWED_EXTENSIONS.contains(finalExtension)) {
            throw new ValidationException("File extension is not allowed: " + finalExtension);
        }

        if (containsDangerousDoubleExtension(segments)) {
            throw new ValidationException("Dangerous double-extension file names are not allowed.");
        }

        final String declaredMimeType = Optional.ofNullable(file.getContentType()).orElse("").toLowerCase(Locale.ROOT);
        final Set<String> allowedMimes = MIME_BY_EXTENSION.getOrDefault(finalExtension, Collections.emptySet());
        if (!allowedMimes.isEmpty() && !allowedMimes.contains(declaredMimeType)) {
            throw new ValidationException("Declared MIME type does not match allowed values for the file extension.");
        }

        final byte[] bytes = file.getBytes();
        final long size = bytes.length;
        if (size == 0L) {
            throw new ValidationException("Uploaded file is empty.");
        }

        if (!matchesSignature(finalExtension, bytes)) {
            throw new ValidationException("File content signature does not match the provided extension.");
        }

        return new FileValidationResult(originalFilename, finalExtension, declaredMimeType, size, true);
    }

    private static String normalizeFileName(final String originalFilename) {
        final String value = Optional.ofNullable(originalFilename).orElse("").trim();
        if (!StringUtils.hasText(value)) {
            throw new ValidationException("Uploaded file must have a name.");
        }
        if (value.contains("/") || value.contains("\\") || value.contains("..")) {
            throw new ValidationException("Invalid file name.");
        }
        return value.toLowerCase(Locale.ROOT);
    }

    private static List<String> splitExtensions(final String filename) {
        final String[] tokens = filename.split("\\.");
        if (tokens.length < 2) {
            return Collections.emptyList();
        }
        final List<String> extensions = new ArrayList<>();
        for (int index = 1; index < tokens.length; index++) {
            extensions.add(tokens[index]);
        }
        return extensions;
    }

    private static boolean containsDangerousDoubleExtension(final List<String> extensions) {
        if (extensions.size() < 2) {
            return false;
        }
        for (int index = 0; index < extensions.size() - 1; index++) {
            if (DANGEROUS_EXTENSIONS.contains(extensions.get(index))) {
                return true;
            }
        }
        return false;
    }

    private static boolean matchesSignature(final String extension, final byte[] bytes) {
        final List<byte[]> signatures = MAGIC_SIGNATURES.get(extension);
        if (signatures == null || signatures.isEmpty()) {
            return true;
        }
        for (byte[] signature : signatures) {
            if (startsWith(bytes, signature)) {
                return true;
            }
        }
        return false;
    }

    private static boolean startsWith(final byte[] content, final byte[] prefix) {
        if (content.length < prefix.length) {
            return false;
        }
        for (int index = 0; index < prefix.length; index++) {
            if (content[index] != prefix[index]) {
                return false;
            }
        }
        return true;
    }

    private static Map<String, List<byte[]>> createSignatures() {
        final Map<String, List<byte[]>> result = new HashMap<>();
        result.put("pdf", List.of(new byte[]{0x25, 0x50, 0x44, 0x46}));
        result.put("png", List.of(new byte[]{(byte) 0x89, 0x50, 0x4E, 0x47}));
        result.put("jpg", List.of(new byte[]{(byte) 0xFF, (byte) 0xD8, (byte) 0xFF}));
        result.put("jpeg", List.of(new byte[]{(byte) 0xFF, (byte) 0xD8, (byte) 0xFF}));
        result.put("csv", List.of());
        result.put("txt", List.of());
        return result;
    }

    private static Map<String, Set<String>> createAllowedMimes() {
        final Map<String, Set<String>> result = new HashMap<>();
        result.put("pdf", Set.of("application/pdf"));
        result.put("png", Set.of("image/png"));
        result.put("jpg", Set.of("image/jpeg"));
        result.put("jpeg", Set.of("image/jpeg"));
        result.put("csv", Set.of("text/csv", "application/csv", "application/vnd.ms-excel"));
        result.put("txt", Set.of("text/plain"));
        return result;
    }
}

// ASSUMPTION: not found in repo content
class RecordCreationService {

    private static final Pattern RECORD_NAME_PATTERN = Pattern.compile("^[A-Za-z0-9 _-]{3,100}$");
    private static final int WINDOW_LIMIT = 10;
    private static final Duration WINDOW_DURATION = Duration.ofMinutes(1);

    private final InMemoryRateLimiter rateLimiter = new InMemoryRateLimiter(WINDOW_LIMIT, WINDOW_DURATION);
    private final RecordRepository recordRepository;

    RecordCreationService(final RecordRepository recordRepository) {
        this.recordRepository = recordRepository;
    }

    RecordResponse createRecord(final String requesterKey, final RecordCreateRequest request) {
        validateRequest(request);
        rateLimiter.checkLimit("record-create:" + requesterKey);

        final RecordEntity entity = new RecordEntity(
                UUID.randomUUID(),
                request.name().trim(),
                request.type().trim(),
                request.queueName().trim(),
                request.referenceCode().trim(),
                Instant.now());

        recordRepository.save(entity);
        return new RecordResponse(entity.id().toString(), entity.name(), entity.type(), entity.queueName(), entity.referenceCode());
    }

    private static void validateRequest(final RecordCreateRequest request) {
        if (request == null) {
            throw new ValidationException("Request body is required.");
        }
        requirePattern("name", request.name(), RECORD_NAME_PATTERN, "Name may contain only letters, digits, spaces, underscore, and hyphen, with length 3-100.");
        requireAllowed("type", request.type(), Set.of("MANUAL", "AUTOMATED", "REVIEW"));
        requirePattern("queueName", request.queueName(), Pattern.compile("^[A-Za-z0-9_-]{3,50}$"), "Queue name may contain only letters, digits, underscore, and hyphen.");
        requirePattern("referenceCode", request.referenceCode(), Pattern.compile("^[A-Z0-9-]{4,30}$"), "Reference code must be uppercase alphanumeric with hyphen.");
    }

    private static void requirePattern(final String field, final String value, final Pattern pattern, final String message) {
        if (!StringUtils.hasText(value) || !pattern.matcher(value.trim()).matches()) {
            throw new ValidationException(field + " is invalid. " + message);
        }
    }

    private static void requireAllowed(final String field, final String value, final Set<String> allowed) {
        if (!StringUtils.hasText(value) || !allowed.contains(value.trim().toUpperCase(Locale.ROOT))) {
            throw new ValidationException(field + " must be one of: " + allowed);
        }
    }
}

// ASSUMPTION: not found in repo content
class AuthCookieService {

    LoginResponse login(final LoginRequest request, final HttpServletResponse response, final boolean secureRequest) {
        if (request == null || !StringUtils.hasText(request.username()) || !StringUtils.hasText(request.password())) {
            throw new ValidationException("Username and password are required.");
        }

        final String tokenValue = issueToken(request.username().trim());
        addAuthCookie(response, tokenValue, secureRequest);
        return new LoginResponse(request.username().trim(), "AAVA_AUTH", secureRequest, "Lax");
    }

    LoginResponse refresh(final String existingCookie, final HttpServletResponse response, final boolean secureRequest) {
        if (!StringUtils.hasText(existingCookie)) {
            throw new ValidationException("Authentication cookie is required for refresh.");
        }

        final String subject = decodeSubject(existingCookie).orElse("authenticated-user");
        final String newToken = issueToken(subject);
        addAuthCookie(response, newToken, secureRequest);
        return new LoginResponse(subject, "AAVA_AUTH", secureRequest, "Lax");
    }

    private static String issueToken(final String subject) {
        final String payload = subject + ":" + UUID.randomUUID();
        return Base64.getUrlEncoder().withoutPadding().encodeToString(payload.getBytes(StandardCharsets.UTF_8));
    }

    private static Optional<String> decodeSubject(final String token) {
        try {
            final String decoded = new String(Base64.getUrlDecoder().decode(token), StandardCharsets.UTF_8);
            final int delimiter = decoded.indexOf(':');
            if (delimiter > 0) {
                return Optional.of(decoded.substring(0, delimiter));
            }
            return Optional.empty();
        } catch (IllegalArgumentException ex) {
            return Optional.empty();
        }
    }

    private static void addAuthCookie(final HttpServletResponse response, final String tokenValue, final boolean secureRequest) {
        final ResponseCookie cookie = ResponseCookie.from("AAVA_AUTH", tokenValue)
                .httpOnly(true)
                .secure(secureRequest)
                .sameSite("Lax")
                .path("/")
                .maxAge(Duration.ofHours(1))
                .build();
        response.addHeader(HttpHeaders.SET_COOKIE, cookie.toString());
    }
}

// ASSUMPTION: not found in repo content
class SecurityHeaderFactory {

    static HttpHeaders buildHeaders(final boolean secureRequest) {
        final HttpHeaders headers = new HttpHeaders();
        headers.add("X-Frame-Options", "DENY");
        headers.add("Content-Security-Policy", "frame-ancestors 'none'");
        headers.add("X-Content-Type-Options", "nosniff");
        if (secureRequest) {
            headers.add("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
        }
        return headers;
    }
}

// ASSUMPTION: not found in repo content
class HttpsAndClickjackingHeaderFilter extends OncePerRequestFilter {

    @Override
    protected void doFilterInternal(
            final HttpServletRequest request,
            final HttpServletResponse response,
            final FilterChain filterChain) throws ServletException, IOException {

        response.setHeader("X-Frame-Options", "DENY");
        response.setHeader("Content-Security-Policy", "frame-ancestors 'none'");
        response.setHeader("X-Content-Type-Options", "nosniff");

        final String forwardedProto = request.getHeader("X-Forwarded-Proto");
        final boolean secureRequest = forwardedProto == null || "https".equalsIgnoreCase(forwardedProto) || request.isSecure();
        if (secureRequest) {
            response.setHeader("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
        } else {
            final String requestUri = Optional.ofNullable(request.getRequestURI()).orElse("");
            final String query = request.getQueryString();
            final String redirectTarget = "https://" + request.getServerName()
                    + (request.getServerPort() == 80 ? "" : ":" + request.getServerPort())
                    + requestUri
                    + (query == null ? "" : "?" + query);
            response.setStatus(HttpStatus.PERMANENT_REDIRECT.value());
            response.setHeader(HttpHeaders.LOCATION, redirectTarget);
            return;
        }

        filterChain.doFilter(request, response);
    }
}

// ASSUMPTION: not found in repo content
class InMemoryRateLimiter {

    private final int maxRequests;
    private final Duration duration;
    private final Map<String, Deque<Instant>> requestStore = new ConcurrentHashMap<>();

    InMemoryRateLimiter(final int maxRequests, final Duration duration) {
        this.maxRequests = maxRequests;
        this.duration = duration;
    }

    void checkLimit(final String key) {
        final Instant now = Instant.now();
        final Deque<Instant> timestamps = requestStore.computeIfAbsent(key, unused -> new ArrayDeque<>());
        synchronized (timestamps) {
            while (!timestamps.isEmpty() && timestamps.peekFirst().isBefore(now.minus(duration))) {
                timestamps.pollFirst();
            }
            if (timestamps.size() >= maxRequests) {
                throw new RateLimitException("Rate limit exceeded. Try again later.");
            }
            timestamps.addLast(now);
        }
    }
}

// ASSUMPTION: not found in repo content
class RateLimitKeyResolver {

    static String resolve(final String clientIdHeader, final HttpServletRequest request) {
        if (StringUtils.hasText(clientIdHeader)) {
            return clientIdHeader.trim();
        }
        final String forwardedFor = request.getHeader("X-Forwarded-For");
        if (StringUtils.hasText(forwardedFor)) {
            return forwardedFor.split(",")[0].trim();
        }
        return Optional.ofNullable(request.getRemoteAddr()).orElse("unknown-client");
    }
}

// ASSUMPTION: not found in repo content
interface RecordRepository {
    void save(RecordEntity entity);
}

// ASSUMPTION: not found in repo content
class InMemoryRecordRepository implements RecordRepository {

    private final Map<UUID, RecordEntity> store = new ConcurrentHashMap<>();

    @Override
    public void save(final RecordEntity entity) {
        store.put(entity.id(), entity);
    }
}

// ASSUMPTION: not found in repo content
record FileValidationResult(String fileName, String extension, String mimeType, long size, boolean accepted) {
}

// ASSUMPTION: not found in repo content
record RecordCreateRequest(String name, String type, String queueName, String referenceCode) {
}

// ASSUMPTION: not found in repo content
record RecordResponse(String id, String name, String type, String queueName, String referenceCode) {
}

// ASSUMPTION: not found in repo content
record RecordEntity(UUID id, String name, String type, String queueName, String referenceCode, Instant createdAt) {
}

// ASSUMPTION: not found in repo content
record LoginRequest(String username, String password) {
}

// ASSUMPTION: not found in repo content
record LoginResponse(String username, String cookieName, boolean secure, String sameSite) {
}

// ASSUMPTION: not found in repo content
record ApiResponse<T>(boolean success, String message, T data) {
    static <T> ApiResponse<T> success(final String message, final T data) {
        return new ApiResponse<>(true, message, data);
    }
}

// ASSUMPTION: not found in repo content
class ValidationException extends RuntimeException {
    ValidationException(final String message) {
        super(message);
    }
}

// ASSUMPTION: not found in repo content
class RateLimitException extends RuntimeException {
    RateLimitException(final String message) {
        super(message);
    }
}

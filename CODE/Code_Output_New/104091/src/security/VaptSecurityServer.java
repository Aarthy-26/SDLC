package security;

/*
 * User Story     : 104091 - fix medium issue for vapt report
 * Version        : 104091 (CODE/Code_Output_New/104091/src/security/VaptSecurityServer.java)
 * File           : VaptSecurityServer.java - Standalone Java HTTP server that demonstrates backend VAPT fixes.
 * Requirements Covered :
 *   - R1 [WI] via FileValidationService.validateUpload and UploadHandler.handle
 *   - R2 [WI-COMMENT] via FileValidationService.validateUpload
 *   - R3 [WI] via RateLimiter.allowRequest and RecordHandler.handle
 *   - R4 [WI] via InputValidationService.validateRecordRequest
 *   - R5 [WI] via AuthHandler.handle and SecurityHeadersUtil.buildAuthCookie
 *   - R6 [WI-COMMENT] via AuthHandler.handle
 *   - R7 [WI] via main and SecurityHeadersUtil.applyBaseHeaders
 *   - R8 [WI] via SecurityHeadersUtil.applyBaseHeaders
 *   - AC1 [WI-COMMENT] via FileValidationService.hasDangerousDoubleExtension
 *   - AC2 [WI-COMMENT] via FileValidationService.detectSignature and validateUpload
 *   - AC3 [WI] via RateLimiter.allowRequest
 *   - AC4 [WI] via InputValidationService.validateRecordRequest
 *   - AC5 [WI-COMMENT] via SecurityHeadersUtil.buildAuthCookie
 *   - AC6 [WI] via SecurityHeadersUtil.applyBaseHeaders
 *   - AC7 [WI] via main and SecurityHeadersUtil.applyBaseHeaders
 * Where To Put This File : Place under a backend Java source folder such as src/main/java/security when integrating into a Java service,
 *                          because the logic belongs to the server-side authentication, validation, upload and rate limiting layer.
 * Before You Run :
 *   1. Install Java 17 or later.
 *   2. Compile with: javac -d out src/security/VaptSecurityServer.java
 *   3. Optionally set environment variables: APP_PORT, APP_PUBLIC_BASE_URL, AUTH_COOKIE_NAME.
 *   4. No database setup is required for this standalone demonstration.
 *   5. If integrating into an existing repo, move the handlers into that repo's controller/filter/service structure.
 * How To Run     :
 *   1. javac -d out src/security/VaptSecurityServer.java
 *   2. java -cp out security.VaptSecurityServer
 *   3. Example login request:
 *      curl -i -X POST http://localhost:8080/auth/login -H "Content-Type: application/json" -d '{"username":"reviewer@example.test","password":"Password123!"}'
 *   4. Example record request:
 *      curl -i -X POST http://localhost:8080/api/records -H "Content-Type: application/json" -d '{"name":"Quarterly Governance Scan","priority":"MEDIUM","ownerEmail":"owner@example.test","description":"Queue one governance workflow item."}'
 *   5. Example upload request:
 *      curl -i -X POST "http://localhost:8080/api/upload?filename=report.pdf" -H "Content-Type: application/pdf" --data-binary @sample.pdf
 * Expected Result: The server starts, applies clickjacking/security headers to responses, issues secure cookies on login,
 *                  rejects dangerous upload files, validates input on the server, and throttles repeated record creation.
 * Next Steps     :
 *   1. Replace the in-memory stores with repo-standard persistence and distributed rate limiting.
 *   2. Move shared header logic into a framework filter/interceptor if the target repo provides one.
 *   3. Integrate with real authentication and upload queue services.
 *   4. Enforce HTTPS at infrastructure level and keep Secure cookies enabled in all non-local environments.
 * Assumptions    :
 *   - ASSUMPTION: not found in repo - Azure DevOps repo reads failed, so no existing classes could be safely reused.
 *   - ASSUMPTION: not found in repo - A standalone Java server is used to demonstrate backend behavior requested by the work item.
 *   - The protected shell visibility finding is treated as not reproducible based on the latest substantive work item comment.
 *   - Exact request/response contracts were not defined in the work item, so minimal JSON endpoints were introduced for demonstration.
 */

import com.sun.net.httpserver.Headers;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Deque;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Starts the standalone HTTP server and wires all handlers required to demonstrate the VAPT fixes.
 * Why it exists: implements R3, R5, R7, and R8 by exposing server-side endpoints where the rules can be validated.
 * Inputs: environment variables APP_PORT, APP_PUBLIC_BASE_URL, AUTH_COOKIE_NAME.
 * Output: a running HTTP server.
 * Errors raised: IllegalArgumentException if the configured port is invalid, IOException if the server cannot start.
 */
public class VaptSecurityServer {

    /** Shared file validation service for upload endpoint rules. */
    private static final FileValidationService FILE_VALIDATION_SERVICE = new FileValidationService();

    /** Shared input validation service for record creation rules. */
    private static final InputValidationService INPUT_VALIDATION_SERVICE = new InputValidationService();

    /** In-memory rate limiter for protecting record creation. */
    private static final RateLimiter RATE_LIMITER = new RateLimiter(5, Duration.ofMinutes(1));

    /** Public base URL used to signal secure deployment expectations. */
    private static final String PUBLIC_BASE_URL = Optional.ofNullable(System.getenv("APP_PUBLIC_BASE_URL"))
            .filter(value -> !value.isBlank())
            .orElse("https://localhost:8443");

    /** Cookie name configured through environment, never hardcoded to a production value. */
    private static final String AUTH_COOKIE_NAME = Optional.ofNullable(System.getenv("AUTH_COOKIE_NAME"))
            .filter(value -> !value.isBlank())
            .orElse("AAVA_SESSION");

    /**
     * Application entry point.
     * Why it exists: creates the server, registers handlers, and ensures responses include secure defaults.
     * Inputs: none directly; reads environment variables.
     * Output: server starts and listens on the configured port.
     * Errors raised: IOException if binding the server fails.
     */
    public static void main(String[] args) throws IOException {
        // R7: Default to a configurable port while keeping the runtime simple and environment-driven.
        int port = parsePort(Optional.ofNullable(System.getenv("APP_PORT")).orElse("8080"));
        HttpServer server = HttpServer.create(new InetSocketAddress(port), 0);

        // ---- Step 1: register functional endpoints required by the story ----
        server.createContext("/health", new HealthHandler());
        server.createContext("/auth/login", new AuthHandler(AUTH_COOKIE_NAME));
        server.createContext("/api/records", new RecordHandler(INPUT_VALIDATION_SERVICE, RATE_LIMITER));
        server.createContext("/api/upload", new UploadHandler(FILE_VALIDATION_SERVICE));

        // Use a small executor so the sample remains responsive without extra dependencies.
        server.setExecutor(Executors.newFixedThreadPool(8));
        server.start();

        System.out.println("VAPT security server started on port " + port);
        System.out.println("Public base URL expectation: " + PUBLIC_BASE_URL);
        System.out.println("Available endpoints: /health, /auth/login, /api/records, /api/upload");
    }

    /**
     * Parses a numeric port safely.
     * Why it exists: protects startup from invalid configuration values.
     * Inputs: raw port text from environment variables.
     * Output: valid port integer.
     * Errors raised: IllegalArgumentException for invalid or out-of-range values.
     */
    private static int parsePort(String rawPort) {
        try {
            int port = Integer.parseInt(rawPort.trim());
            if (port < 1 || port > 65535) {
                throw new IllegalArgumentException("APP_PORT must be between 1 and 65535.");
            }
            return port;
        } catch (NumberFormatException exception) {
            throw new IllegalArgumentException("APP_PORT must be a valid integer.", exception);
        }
    }

    /**
     * Health endpoint handler.
     * Why it exists: gives reviewers a simple endpoint to verify the server is running.
     * Inputs: HTTP GET request.
     * Output: JSON health payload.
     * Errors raised: IOException on response write failure.
     */
    static final class HealthHandler implements HttpHandler {
        @Override
        public void handle(HttpExchange exchange) throws IOException {
            // ---- Step 1: reject unsupported methods to keep the endpoint explicit ----
            if (!"GET".equalsIgnoreCase(exchange.getRequestMethod())) {
                ResponseWriter.writeJson(exchange, 405, JsonUtil.message("Only GET is allowed."));
                return;
            }

            Map<String, Object> body = new LinkedHashMap<>();
            body.put("status", "UP");
            body.put("publicBaseUrl", PUBLIC_BASE_URL);
            body.put("httpsConfigured", PUBLIC_BASE_URL.toLowerCase(Locale.ROOT).startsWith("https://"));
            ResponseWriter.writeJson(exchange, 200, body);
        }
    }

    /**
     * Authentication demo handler.
     * Why it exists: implements R5/R6 by issuing cookies with secure attributes from the server side.
     * Inputs: POST JSON body containing username and password.
     * Output: success JSON and Set-Cookie header.
     * Errors raised: IOException on request parsing or response writing.
     */
    static final class AuthHandler implements HttpHandler {
        private final String cookieName;

        AuthHandler(String cookieName) {
            this.cookieName = Objects.requireNonNull(cookieName, "cookieName must not be null");
        }

        @Override
        public void handle(HttpExchange exchange) throws IOException {
            if (!"POST".equalsIgnoreCase(exchange.getRequestMethod())) {
                ResponseWriter.writeJson(exchange, 405, JsonUtil.message("Only POST is allowed."));
                return;
            }

            String contentType = Optional.ofNullable(exchange.getRequestHeaders().getFirst("Content-Type")).orElse("");
            if (!contentType.toLowerCase(Locale.ROOT).contains("application/json")) {
                ResponseWriter.writeJson(exchange, 400, JsonUtil.message("Content-Type must be application/json."));
                return;
            }

            Map<String, String> payload = JsonUtil.parseSimpleObject(RequestUtil.readBodyAsString(exchange));
            List<String> errors = new ArrayList<>();

            // R4: enforce server-side required fields even if clients skip UI validation.
            String username = payload.getOrDefault("username", "").trim();
            String password = payload.getOrDefault("password", "");
            if (username.isEmpty() || !ValidationPatterns.EMAIL_PATTERN.matcher(username).matches()) {
                errors.add("username must be a valid email address.");
            }
            if (password.length() < 8) {
                errors.add("password must contain at least 8 characters.");
            }
            if (!errors.isEmpty()) {
                ResponseWriter.writeJson(exchange, 400, JsonUtil.errors(errors));
                return;
            }

            // R5/R6: cookies must be issued from the backend with secure attributes.
            Headers headers = exchange.getResponseHeaders();
            headers.add("Set-Cookie", SecurityHeadersUtil.buildAuthCookie(cookieName, "demo-token-12345"));

            Map<String, Object> response = new LinkedHashMap<>();
            response.put("message", "Authentication cookie issued with secure attributes.");
            response.put("user", username);
            response.put("cookieName", cookieName);
            ResponseWriter.writeJson(exchange, 200, response);
        }
    }

    /**
     * Record creation handler.
     * Why it exists: implements server-side input validation and rate limiting for record creation.
     * Inputs: POST JSON body with record data.
     * Output: accepted record payload or validation/rate-limit errors.
     * Errors raised: IOException on request parsing or response writing.
     */
    static final class RecordHandler implements HttpHandler {
        private final InputValidationService inputValidationService;
        private final RateLimiter rateLimiter;

        RecordHandler(InputValidationService inputValidationService, RateLimiter rateLimiter) {
            this.inputValidationService = inputValidationService;
            this.rateLimiter = rateLimiter;
        }

        @Override
        public void handle(HttpExchange exchange) throws IOException {
            if (!"POST".equalsIgnoreCase(exchange.getRequestMethod())) {
                ResponseWriter.writeJson(exchange, 405, JsonUtil.message("Only POST is allowed."));
                return;
            }

            String contentType = Optional.ofNullable(exchange.getRequestHeaders().getFirst("Content-Type")).orElse("");
            if (!contentType.toLowerCase(Locale.ROOT).contains("application/json")) {
                ResponseWriter.writeJson(exchange, 400, JsonUtil.message("Content-Type must be application/json."));
                return;
            }

            // R3/AC3: rate limit by the caller's IP so automated bursts cannot flood queue creation.
            String clientKey = RequestUtil.getClientAddress(exchange);
            if (!rateLimiter.allowRequest(clientKey)) {
                Map<String, Object> response = new LinkedHashMap<>();
                response.put("message", "Rate limit exceeded. Retry later.");
                response.put("clientKey", clientKey);
                response.put("limit", rateLimiter.getLimit());
                response.put("windowSeconds", rateLimiter.getWindow().toSeconds());
                ResponseWriter.writeJson(exchange, 429, response);
                return;
            }

            Map<String, String> payload = JsonUtil.parseSimpleObject(RequestUtil.readBodyAsString(exchange));
            List<String> errors = inputValidationService.validateRecordRequest(payload);
            if (!errors.isEmpty()) {
                ResponseWriter.writeJson(exchange, 400, JsonUtil.errors(errors));
                return;
            }

            Map<String, Object> response = new LinkedHashMap<>();
            response.put("message", "Record accepted for secure processing.");
            response.put("record", payload);
            response.put("createdAt", Instant.now().toString());
            ResponseWriter.writeJson(exchange, 201, response);
        }
    }

    /**
     * Upload handler.
     * Why it exists: implements backend upload validation for dangerous names, MIME types and file signatures.
     * Inputs: POST request body bytes and a `filename` query parameter.
     * Output: accepted upload metadata or rejection details.
     * Errors raised: IOException on body read or response write failure.
     */
    static final class UploadHandler implements HttpHandler {
        private final FileValidationService fileValidationService;

        UploadHandler(FileValidationService fileValidationService) {
            this.fileValidationService = fileValidationService;
        }

        @Override
        public void handle(HttpExchange exchange) throws IOException {
            if (!"POST".equalsIgnoreCase(exchange.getRequestMethod())) {
                ResponseWriter.writeJson(exchange, 405, JsonUtil.message("Only POST is allowed."));
                return;
            }

            Map<String, String> query = RequestUtil.parseQuery(exchange.getRequestURI());
            String fileName = query.getOrDefault("filename", "").trim();
            String contentType = Optional.ofNullable(exchange.getRequestHeaders().getFirst("Content-Type")).orElse("").trim();
            byte[] fileBytes = RequestUtil.readBodyAsBytes(exchange.getRequestBody());

            ValidationResult result = fileValidationService.validateUpload(fileName, contentType, fileBytes);
            if (!result.isValid()) {
                ResponseWriter.writeJson(exchange, 400, JsonUtil.errors(result.errors()));
                return;
            }

            Map<String, Object> response = new LinkedHashMap<>();
            response.put("message", "Upload accepted for secure processing.");
            response.put("fileName", fileName);
            response.put("declaredContentType", contentType);
            response.put("detectedType", result.detectedType());
            response.put("sizeBytes", fileBytes.length);
            ResponseWriter.writeJson(exchange, 200, response);
        }
    }

    /**
     * Encapsulates file validation rules required by the VAPT finding.
     * Why it exists: R1/R2 and AC1/AC2 require dangerous double-extension checks plus MIME and signature validation.
     * Inputs: filename, declared MIME type, file bytes.
     * Output: validation result with optional errors and detected file type.
     * Errors raised: none; validation failures are returned as structured messages.
     */
    static final class FileValidationService {
        private static final List<String> ALLOWED_EXTENSIONS = List.of("pdf", "png", "jpg", "jpeg", "txt");
        private static final List<String> DANGEROUS_EXTENSIONS = List.of("exe", "bat", "cmd", "sh", "js", "jar", "msi", "com", "scr");
        private static final int MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024;

        /**
         * Validates an upload before the file can be queued or processed.
         * Why it exists: directly enforces the work item comment that server checks must happen before processing.
         * Inputs: file name, declared content type, and file bytes.
         * Output: ValidationResult describing success or failure.
         * Errors raised: none; failures are reported in the result.
         */
        ValidationResult validateUpload(String fileName, String declaredContentType, byte[] fileBytes) {
            List<String> errors = new ArrayList<>();

            // ---- Step 1: reject missing basics before deeper inspection ----
            if (fileName == null || fileName.isBlank()) {
                errors.add("filename query parameter is required.");
            }
            if (fileBytes == null || fileBytes.length == 0) {
                errors.add("file body must not be empty.");
            }
            if (fileBytes != null && fileBytes.length > MAX_FILE_SIZE_BYTES) {
                errors.add("file size exceeds the 5 MB limit.");
            }
            if (!errors.isEmpty()) {
                return new ValidationResult(false, errors, "UNKNOWN");
            }

            String normalizedName = fileName.toLowerCase(Locale.ROOT);
            if (hasDangerousDoubleExtension(normalizedName)) {
                // AC1: explicitly reject names like .exe.pdf or .bat.pdf.
                errors.add("Dangerous double-extension files are not allowed.");
            }

            String extension = extractExtension(normalizedName);
            if (!ALLOWED_EXTENSIONS.contains(extension)) {
                errors.add("File extension '" + extension + "' is not allowed.");
            }

            // AC2: verify the actual file signature instead of trusting client-provided metadata.
            String detectedType = detectSignature(fileBytes);
            if ("UNKNOWN".equals(detectedType)) {
                errors.add("File signature is not recognized as an allowed type.");
            }

            if (!isMimeTypeAllowedForExtension(extension, declaredContentType)) {
                errors.add("Declared MIME type does not match the allowed values for the file extension.");
            }

            if (!isDetectedTypeCompatible(extension, detectedType)) {
                errors.add("Detected file signature does not match the file extension.");
            }

            return new ValidationResult(errors.isEmpty(), errors, detectedType);
        }

        /**
         * Detects dangerous inner extensions that are hidden behind an allowed outer extension.
         * Why it exists: AC1 explicitly calls out patterns like .exe.pdf and .bat.pdf.
         * Inputs: lower-case file name.
         * Output: true if the file name includes a blocked inner extension.
         * Errors raised: none.
         */
        boolean hasDangerousDoubleExtension(String normalizedName) {
            String[] parts = normalizedName.split("\\.");
            if (parts.length < 3) {
                return false;
            }

            // Inspect every inner extension before the last allowed one.
            for (int index = 1; index < parts.length - 1; index++) {
                if (DANGEROUS_EXTENSIONS.contains(parts[index])) {
                    return true;
                }
            }
            return false;
        }

        /**
         * Extracts the trailing extension from a file name.
         * Why it exists: validation decisions depend on the final user-visible extension.
         * Inputs: normalized file name.
         * Output: extension or empty string.
         * Errors raised: none.
         */
        String extractExtension(String normalizedName) {
            int lastDot = normalizedName.lastIndexOf('.');
            if (lastDot < 0 || lastDot == normalizedName.length() - 1) {
                return "";
            }
            return normalizedName.substring(lastDot + 1);
        }

        /**
         * Detects the content signature using simple magic-byte checks.
         * Why it exists: AC2 requires file signatures to be validated server-side.
         * Inputs: file bytes.
         * Output: PDF, PNG, JPG, TXT, or UNKNOWN.
         * Errors raised: none.
         */
        String detectSignature(byte[] fileBytes) {
            if (startsWith(fileBytes, "%PDF".getBytes(StandardCharsets.US_ASCII))) {
                return "PDF";
            }
            if (startsWith(fileBytes, new byte[]{(byte) 0x89, 0x50, 0x4E, 0x47})) {
                return "PNG";
            }
            if (startsWith(fileBytes, new byte[]{(byte) 0xFF, (byte) 0xD8, (byte) 0xFF})) {
                return "JPG";
            }
            if (isMostlyPrintableText(fileBytes)) {
                return "TXT";
            }
            return "UNKNOWN";
        }

        /**
         * Checks whether the declared content type is allowed for a given extension.
         * Why it exists: R2 requires MIME validation in addition to extension validation.
         * Inputs: extension and declared MIME type.
         * Output: true when the combination is acceptable.
         * Errors raised: none.
         */
        boolean isMimeTypeAllowedForExtension(String extension, String declaredContentType) {
            String mime = declaredContentType == null ? "" : declaredContentType.toLowerCase(Locale.ROOT);
            return switch (extension) {
                case "pdf" -> mime.equals("application/pdf");
                case "png" -> mime.equals("image/png");
                case "jpg", "jpeg" -> mime.equals("image/jpeg");
                case "txt" -> mime.equals("text/plain");
                default -> false;
            };
        }

        /**
         * Confirms the detected signature is compatible with the final file extension.
         * Why it exists: prevents renaming an executable payload to a trusted extension.
         * Inputs: extension and detected type.
         * Output: true when compatible.
         * Errors raised: none.
         */
        boolean isDetectedTypeCompatible(String extension, String detectedType) {
            return switch (extension) {
                case "pdf" -> "PDF".equals(detectedType);
                case "png" -> "PNG".equals(detectedType);
                case "jpg", "jpeg" -> "JPG".equals(detectedType);
                case "txt" -> "TXT".equals(detectedType);
                default -> false;
            };
        }

        /**
         * Byte-prefix comparison helper.
         * Why it exists: keeps signature detection readable and dependency-free.
         * Inputs: full file bytes and expected prefix.
         * Output: true if the bytes start with the prefix.
         * Errors raised: none.
         */
        boolean startsWith(byte[] bytes, byte[] prefix) {
            if (bytes == null || prefix == null || bytes.length < prefix.length) {
                return false;
            }
            for (int index = 0; index < prefix.length; index++) {
                if (bytes[index] != prefix[index]) {
                    return false;
                }
            }
            return true;
        }

        /**
         * Lightweight text detection used for `.txt` files.
         * Why it exists: the demo needs a standard-library-only way to validate plain text uploads.
         * Inputs: file bytes.
         * Output: true when nearly all bytes are printable text characters.
         * Errors raised: none.
         */
        boolean isMostlyPrintableText(byte[] bytes) {
            if (bytes == null || bytes.length == 0) {
                return false;
            }
            int printable = 0;
            for (byte value : bytes) {
                int current = value & 0xFF;
                if (current == 9 || current == 10 || current == 13 || (current >= 32 && current <= 126)) {
                    printable++;
                }
            }
            return printable >= (bytes.length * 0.95);
        }
    }

    /**
     * Validates record creation payloads on the server side.
     * Why it exists: R4/AC4 require backend validation even when UI rules are bypassed.
     * Inputs: parsed JSON key-value map.
     * Output: validation error list.
     * Errors raised: none.
     */
    static final class InputValidationService {
        private static final List<String> ALLOWED_PRIORITIES = List.of("LOW", "MEDIUM", "HIGH");

        /**
         * Validates the record payload.
         * Why it exists: enforces required fields, lengths, pattern checks, and allowed values.
         * Inputs: payload map.
         * Output: list of validation messages; empty when valid.
         * Errors raised: none.
         */
        List<String> validateRecordRequest(Map<String, String> payload) {
            List<String> errors = new ArrayList<>();

            String name = payload.getOrDefault("name", "").trim();
            String priority = payload.getOrDefault("priority", "").trim().toUpperCase(Locale.ROOT);
            String ownerEmail = payload.getOrDefault("ownerEmail", "").trim();
            String description = payload.getOrDefault("description", "").trim();

            // R4: do not trust UI-only restrictions; enforce all required checks on the backend.
            if (name.isEmpty()) {
                errors.add("name is required.");
            } else if (name.length() > 100) {
                errors.add("name must be 100 characters or fewer.");
            } else if (!ValidationPatterns.SAFE_TEXT_PATTERN.matcher(name).matches()) {
                errors.add("name contains unsupported characters.");
            }

            if (!ALLOWED_PRIORITIES.contains(priority)) {
                errors.add("priority must be one of LOW, MEDIUM, or HIGH.");
            }

            if (ownerEmail.isEmpty() || !ValidationPatterns.EMAIL_PATTERN.matcher(ownerEmail).matches()) {
                errors.add("ownerEmail must be a valid email address.");
            }

            if (description.isEmpty()) {
                errors.add("description is required.");
            } else if (description.length() > 500) {
                errors.add("description must be 500 characters or fewer.");
            } else if (containsScriptLikeContent(description)) {
                errors.add("description contains blocked script-like content.");
            }

            return errors;
        }

        /**
         * Detects obviously dangerous script-like payload fragments.
         * Why it exists: demonstrates backend protection against bypassing UI restrictions.
         * Inputs: free-text field content.
         * Output: true when blocked content is present.
         * Errors raised: none.
         */
        boolean containsScriptLikeContent(String value) {
            String normalized = value.toLowerCase(Locale.ROOT);
            return normalized.contains("<script") || normalized.contains("javascript:") || normalized.contains("onerror=") || normalized.contains("onload=");
        }
    }

    /**
     * Simple in-memory sliding-window rate limiter.
     * Why it exists: R3/AC3 require a backend guard against unlimited record creation.
     * Inputs: client key, request limit, and time window.
     * Output: whether the current request is allowed.
     * Errors raised: none.
     */
    static final class RateLimiter {
        private final int limit;
        private final Duration window;
        private final ConcurrentHashMap<String, Deque<Instant>> requestsByClient = new ConcurrentHashMap<>();

        RateLimiter(int limit, Duration window) {
            this.limit = limit;
            this.window = window;
        }

        /**
         * Checks and records whether the client may perform another action in the current window.
         * Why it exists: prevents repeated create requests from exhausting queues.
         * Inputs: client identifier, usually the remote address.
         * Output: true if allowed; false if throttled.
         * Errors raised: none.
         */
        boolean allowRequest(String clientKey) {
            Instant now = Instant.now();
            Deque<Instant> timestamps = requestsByClient.computeIfAbsent(clientKey, ignored -> new ArrayDeque<>());
            synchronized (timestamps) {
                // AC3: forget timestamps that are outside the active rate-limit window.
                while (!timestamps.isEmpty() && timestamps.peekFirst().isBefore(now.minus(window))) {
                    timestamps.removeFirst();
                }
                if (timestamps.size() >= limit) {
                    return false;
                }
                timestamps.addLast(now);
                return true;
            }
        }

        int getLimit() {
            return limit;
        }

        Duration getWindow() {
            return window;
        }
    }

    /**
     * Shared security header and cookie utilities.
     * Why it exists: centralizes clickjacking protection, cache prevention for auth flows, and secure cookie construction.
     * Inputs: response headers and cookie values.
     * Output: updated headers or a Set-Cookie string.
     * Errors raised: none.
     */
    static final class SecurityHeadersUtil {

        /**
         * Adds security headers to every response.
         * Why it exists: R7/R8 require HTTPS-oriented behavior and clickjacking protections.
         * Inputs: exchange whose response headers should be updated.
         * Output: none.
         * Errors raised: none.
         */
        static void applyBaseHeaders(HttpExchange exchange) {
            Headers headers = exchange.getResponseHeaders();

            // R8: deny framing entirely and reinforce with CSP frame-ancestors.
            headers.set("X-Frame-Options", "DENY");
            headers.set("Content-Security-Policy", "frame-ancestors 'none'");

            // R7: HSTS belongs on HTTPS responses in production; kept as guidance here with secure policy defaults.
            headers.set("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
            headers.set("X-Content-Type-Options", "nosniff");
            headers.set("Referrer-Policy", "same-origin");
            headers.set("Cache-Control", "no-store");

            if (!PUBLIC_BASE_URL.toLowerCase(Locale.ROOT).startsWith("https://")) {
                headers.set("Warning", "199 - Configure APP_PUBLIC_BASE_URL with HTTPS in non-local environments.");
            }
        }

        /**
         * Builds the secure authentication cookie required by the work item comment.
         * Why it exists: AC5 explicitly requires HttpOnly, Secure, SameSite=Lax, and Path=/.
         * Inputs: cookie name and value.
         * Output: Set-Cookie header value.
         * Errors raised: none.
         */
        static String buildAuthCookie(String cookieName, String value) {
            return cookieName + "=" + value + "; Path=/; HttpOnly; Secure; SameSite=Lax";
        }
    }

    /**
     * Central response writer.
     * Why it exists: keeps consistent JSON output and guarantees security headers are applied before sending.
     * Inputs: exchange, status code, and serializable response object.
     * Output: JSON HTTP response.
     * Errors raised: IOException on write failures.
     */
    static final class ResponseWriter {

        /**
         * Writes a JSON response and closes the exchange output stream.
         * Why it exists: all handlers need consistent serialization and headers.
         * Inputs: exchange, status code, and body object.
         * Output: serialized JSON response.
         * Errors raised: IOException on network or stream errors.
         */
        static void writeJson(HttpExchange exchange, int statusCode, Object body) throws IOException {
            SecurityHeadersUtil.applyBaseHeaders(exchange);
            byte[] responseBytes = JsonUtil.toJson(body).getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
            exchange.sendResponseHeaders(statusCode, responseBytes.length);
            try (OutputStream outputStream = exchange.getResponseBody()) {
                outputStream.write(responseBytes);
            }
        }
    }

    /**
     * Request helper utilities.
     * Why it exists: keeps body reading, client IP extraction, and query parsing out of business logic.
     * Inputs: request data from HttpExchange.
     * Output: parsed strings, byte arrays, or maps.
     * Errors raised: IOException for stream read failures.
     */
    static final class RequestUtil {

        /**
         * Reads the request body as a UTF-8 string.
         * Why it exists: JSON handlers need text payload access.
         * Inputs: exchange.
         * Output: request body text.
         * Errors raised: IOException if the body cannot be read.
         */
        static String readBodyAsString(HttpExchange exchange) throws IOException {
            return new String(readBodyAsBytes(exchange.getRequestBody()), StandardCharsets.UTF_8);
        }

        /**
         * Reads the request body bytes from an input stream.
         * Why it exists: upload validation must inspect raw file signatures.
         * Inputs: input stream.
         * Output: full byte array.
         * Errors raised: IOException if the stream cannot be read.
         */
        static byte[] readBodyAsBytes(InputStream inputStream) throws IOException {
            try (InputStream in = inputStream; ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
                byte[] chunk = new byte[4096];
                int bytesRead;
                while ((bytesRead = in.read(chunk)) != -1) {
                    buffer.write(chunk, 0, bytesRead);
                }
                return buffer.toByteArray();
            }
        }

        /**
         * Returns a stable client identifier for rate limiting.
         * Why it exists: the rate limiter needs a consistent key per caller.
         * Inputs: exchange.
         * Output: IP address string.
         * Errors raised: none.
         */
        static String getClientAddress(HttpExchange exchange) {
            return exchange.getRemoteAddress().getAddress().getHostAddress();
        }

        /**
         * Parses URI query parameters into a string map.
         * Why it exists: upload validation requires a filename query parameter.
         * Inputs: request URI.
         * Output: decoded key-value map.
         * Errors raised: none.
         */
        static Map<String, String> parseQuery(URI uri) {
            String query = uri.getRawQuery();
            if (query == null || query.isBlank()) {
                return Collections.emptyMap();
            }

            Map<String, String> result = new HashMap<>();
            for (String pair : query.split("&")) {
                String[] parts = pair.split("=", 2);
                String key = UrlCodec.decode(parts[0]);
                String value = parts.length > 1 ? UrlCodec.decode(parts[1]) : "";
                result.put(key, value);
            }
            return result;
        }
    }

    /**
     * Minimal URL decoding helper.
     * Why it exists: keeps the sample self-contained without external libraries.
     * Inputs: raw query string token.
     * Output: decoded string.
     * Errors raised: none.
     */
    static final class UrlCodec {

        /**
         * Decodes `%XX` and `+` encodings used in query strings.
         * Why it exists: query parameters may include spaces or special characters.
         * Inputs: encoded text.
         * Output: decoded text.
         * Errors raised: none; malformed percent sequences are preserved as-is.
         */
        static String decode(String value) {
            StringBuilder builder = new StringBuilder();
            for (int index = 0; index < value.length(); index++) {
                char current = value.charAt(index);
                if (current == '+') {
                    builder.append(' ');
                } else if (current == '%' && index + 2 < value.length()) {
                    String hex = value.substring(index + 1, index + 3);
                    try {
                        builder.append((char) Integer.parseInt(hex, 16));
                        index += 2;
                    } catch (NumberFormatException exception) {
                        builder.append(current);
                    }
                } else {
                    builder.append(current);
                }
            }
            return builder.toString();
        }
    }

    /**
     * Lightweight JSON helper tailored to flat request objects.
     * Why it exists: the task forbids unnecessary dependencies, so simple parsing/serialization is kept in-source.
     * Inputs: strings, maps, lists and scalar values.
     * Output: parsed key-value maps or JSON text.
     * Errors raised: IllegalArgumentException when the incoming JSON is not a simple object.
     */
    static final class JsonUtil {
        private static final Pattern SIMPLE_PAIR_PATTERN = Pattern.compile("\\s*\"([^\\"]+)\"\\s*:\\s*(\"((?:\\\\.|[^\\"])*)\"|true|false|null|-?\\d+(?:\\.\\d+)?)\\s*");

        /**
         * Parses a minimal flat JSON object into a string map.
         * Why it exists: login and record creation accept simple JSON structures only.
         * Inputs: JSON text.
         * Output: key-value map.
         * Errors raised: IllegalArgumentException if the payload is not a JSON object.
         */
        static Map<String, String> parseSimpleObject(String json) {
            String trimmed = json == null ? "" : json.trim();
            if (trimmed.isEmpty()) {
                return Collections.emptyMap();
            }
            if (!trimmed.startsWith("{") || !trimmed.endsWith("}")) {
                throw new IllegalArgumentException("Request body must be a JSON object.");
            }

            String inner = trimmed.substring(1, trimmed.length() - 1).trim();
            if (inner.isEmpty()) {
                return Collections.emptyMap();
            }

            List<String> tokens = splitTopLevel(inner);
            Map<String, String> values = new LinkedHashMap<>();
            for (String token : tokens) {
                Matcher matcher = SIMPLE_PAIR_PATTERN.matcher(token);
                if (!matcher.matches()) {
                    throw new IllegalArgumentException("Unsupported JSON structure in request body.");
                }
                String key = matcher.group(1);
                String rawValue = matcher.group(2);
                String value;
                if (rawValue.startsWith("\"")) {
                    value = unescapeJsonString(matcher.group(3));
                } else {
                    value = rawValue;
                }
                values.put(key, value);
            }
            return values;
        }

        /**
         * Creates a simple message payload.
         * Why it exists: keeps error and informational responses consistent.
         * Inputs: message text.
         * Output: map containing a `message` field.
         * Errors raised: none.
         */
        static Map<String, Object> message(String message) {
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("message", message);
            return body;
        }

        /**
         * Creates a validation error payload.
         * Why it exists: multiple handlers need a common shape for error reporting.
         * Inputs: error list.
         * Output: map containing an `errors` array.
         * Errors raised: none.
         */
        static Map<String, Object> errors(List<String> errors) {
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("errors", errors);
            return body;
        }

        /**
         * Serializes supported Java structures to JSON.
         * Why it exists: avoids adding third-party dependencies in a standalone deliverable.
         * Inputs: maps, lists, strings, numbers, booleans, and null.
         * Output: JSON string.
         * Errors raised: IllegalArgumentException for unsupported object types.
         */
        static String toJson(Object value) {
            if (value == null) {
                return "null";
            }
            if (value instanceof String stringValue) {
                return '"' + escapeJson(stringValue) + '"';
            }
            if (value instanceof Number || value instanceof Boolean) {
                return String.valueOf(value);
            }
            if (value instanceof Map<?, ?> map) {
                StringBuilder builder = new StringBuilder("{");
                boolean first = true;
                for (Map.Entry<?, ?> entry : map.entrySet()) {
                    if (!first) {
                        builder.append(',');
                    }
                    builder.append(toJson(String.valueOf(entry.getKey())));
                    builder.append(':');
                    builder.append(toJson(entry.getValue()));
                    first = false;
                }
                builder.append('}');
                return builder.toString();
            }
            if (value instanceof Iterable<?> iterable) {
                StringBuilder builder = new StringBuilder("[");
                boolean first = true;
                for (Object item : iterable) {
                    if (!first) {
                        builder.append(',');
                    }
                    builder.append(toJson(item));
                    first = false;
                }
                builder.append(']');
                return builder.toString();
            }
            if (value.getClass().isArray()) {
                return toJson(Arrays.asList((Object[]) value));
            }
            throw new IllegalArgumentException("Unsupported JSON value type: " + value.getClass().getName());
        }

        /**
         * Splits a flat JSON object into top-level comma-separated tokens.
         * Why it exists: quoted strings may contain commas, so plain split is unsafe.
         * Inputs: inner object text.
         * Output: token list.
         * Errors raised: none.
         */
        static List<String> splitTopLevel(String inner) {
            List<String> parts = new ArrayList<>();
            StringBuilder current = new StringBuilder();
            boolean inQuotes = false;
            boolean escaping = false;
            for (int index = 0; index < inner.length(); index++) {
                char ch = inner.charAt(index);
                current.append(ch);
                if (escaping) {
                    escaping = false;
                    continue;
                }
                if (ch == '\\') {
                    escaping = true;
                    continue;
                }
                if (ch == '"') {
                    inQuotes = !inQuotes;
                    continue;
                }
                if (ch == ',' && !inQuotes) {
                    current.setLength(current.length() - 1);
                    parts.add(current.toString());
                    current = new StringBuilder();
                }
            }
            parts.add(current.toString());
            return parts;
        }

        /**
         * Unescapes JSON string content.
         * Why it exists: request parsing needs the text value without escape sequences.
         * Inputs: escaped string content without outer quotes.
         * Output: plain Java string.
         * Errors raised: none.
         */
        static String unescapeJsonString(String value) {
            return value
                    .replace("\\\"", "\"")
                    .replace("\\n", "\n")
                    .replace("\\r", "\r")
                    .replace("\\t", "\t")
                    .replace("\\\\", "\\");
        }

        /**
         * Escapes a Java string for JSON serialization.
         * Why it exists: response bodies must remain valid JSON.
         * Inputs: plain string.
         * Output: escaped string.
         * Errors raised: none.
         */
        static String escapeJson(String value) {
            return value
                    .replace("\\", "\\\\")
                    .replace("\"", "\\\"")
                    .replace("\n", "\\n")
                    .replace("\r", "\\r")
                    .replace("\t", "\\t");
        }
    }

    /**
     * Shared validation patterns.
     * Why it exists: keeps commonly reused regular expressions in one place.
     * Inputs: none.
     * Output: compiled regex patterns.
     * Errors raised: none.
     */
    static final class ValidationPatterns {
        static final Pattern EMAIL_PATTERN = Pattern.compile("^[A-Za-z0-9+_.-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$");
        static final Pattern SAFE_TEXT_PATTERN = Pattern.compile("^[A-Za-z0-9 _.,()&/-]+$");
    }

    /**
     * Immutable file validation result.
     * Why it exists: transports the outcome of upload validation in a clear, typed structure.
     * Inputs: validity flag, error list, and detected type.
     * Output: record instance.
     * Errors raised: none.
     */
    record ValidationResult(boolean isValid, List<String> errors, String detectedType) {
    }
}

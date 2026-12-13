package com.aava.dpai.tablescript.model;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/model/TableScriptException.java
 * File           : TableScriptException.java - Lightweight runtime exception carrying HTTP-like status and story error code.
 * Requirements Covered :
 *   - AC2 [WI] via status 409 and TABLE_DDL_EXECUTE_DISABLED.
 *   - AC3 [WI] via status 400 and TABLE_SCRIPT_INVALID.
 * Where To Put This File : Place in the shared model/error package so service and controller logic can standardize failures.
 * Before You Run : Compile as part of the Java sources.
 * How To Run     : Used indirectly by the service layer.
 * Expected Result: Validation and mode errors return stable status and code metadata.
 * Next Steps     : Replace with the repo's standard exception hierarchy if one exists.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public class TableScriptException extends RuntimeException {
    private final int status;
    private final ErrorCode errorCode;

    /**
     * Creates a structured exception for story-specific validation and execution rules.
     * Why it exists: controller-facing code needs status and error code without depending on a framework.
     * Inputs: HTTP-like status, error code and human-readable message.
     * Output: initialized exception instance.
     * Errors raised: none beyond the exception itself being created.
     */
    public TableScriptException(int status, ErrorCode errorCode, String message) {
        super(message);
        this.status = status;
        this.errorCode = errorCode;
    }

    public int getStatus() {
        return status;
    }

    public ErrorCode getErrorCode() {
        return errorCode;
    }
}

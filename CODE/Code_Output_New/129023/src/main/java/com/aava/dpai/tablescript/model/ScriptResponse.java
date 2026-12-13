package com.aava.dpai.tablescript.model;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/model/ScriptResponse.java
 * File           : ScriptResponse.java - Standard response for script mode and placeholder execute mode outcomes.
 * Requirements Covered :
 *   - R2 [WI] via ddl and fileName fields.
 *   - R3 [WI] via full Liquibase SQL content returned to the caller.
 *   - AC1 [WI] via generated create response structure.
 * Where To Put This File : Place in the shared response model package for create, alter, drop and execute-mode responses.
 * Before You Run : Compile as part of the Java sources.
 * How To Run     : Returned by controller methods.
 * Expected Result: Callers receive status, mode, filename and SQL or informational message in one object.
 * Next Steps     : Map this to the repo's API envelope type if one already exists.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public record ScriptResponse(
        String appId,
        String operation,
        String mode,
        int status,
        String fileName,
        String ddl,
        String message
) {
}

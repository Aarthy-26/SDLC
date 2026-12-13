package com.aava.dpai.tablescript.model;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/model/TableDropRequest.java
 * File           : TableDropRequest.java - Input model for drop-table requests with script or execute mode support.
 * Requirements Covered :
 *   - R1 [WI] via mode and serial support for DELETE operations.
 *   - R2 [WI] via table identity used to build drop-table script output.
 *   - R3 [WI] via rollback-capable drop script input.
 * Where To Put This File : Place in the request/model package for delete table endpoint handling.
 * Before You Run : Compile as part of the Java sources.
 * How To Run     : Used by TableDdlController.dropTable.
 * Expected Result: A validated drop request can be translated to Liquibase SQL safely.
 * Next Steps     : Add snapshot/table-definition metadata if future rollback generation needs full table recreation.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public record TableDropRequest(
        String schemaName,
        String tableName,
        OperationMode mode,
        Integer serial
) {

    /**
     * Validates drop-table input before script creation or execute-mode acceptance.
     * Why it exists: invalid table identifiers would create unusable DDL.
     * Inputs: none.
     * Output: none.
     * Errors raised: TableScriptException for invalid request state.
     */
    public void validate() {
        if (schemaName == null || schemaName.isBlank() || tableName == null || tableName.isBlank()) {
            throw new TableScriptException(400, ErrorCode.TABLE_REQUEST_INVALID, "Schema name and table name are required.");
        }
        if (mode == OperationMode.SCRIPT && serial == null) {
            throw new TableScriptException(400, ErrorCode.TABLE_SCRIPT_SERIAL_REQUIRED, "Serial is required when mode=script.");
        }
    }
}

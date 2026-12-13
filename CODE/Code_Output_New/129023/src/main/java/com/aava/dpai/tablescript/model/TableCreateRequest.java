package com.aava.dpai.tablescript.model;

import java.util.List;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/model/TableCreateRequest.java
 * File           : TableCreateRequest.java - Input model for create-table requests supporting execute and script modes.
 * Requirements Covered :
 *   - R1 [WI] via mode and serial fields.
 *   - R2 [WI] via schema, table name and columns used to build the script output.
 *   - AC1 [WI] via script-mode create request payload.
 * Where To Put This File : Place in the API request/model package so the create endpoint can bind request bodies consistently.
 * Before You Run : Compile as part of the Java sources.
 * How To Run     : Used by TableDdlController.createTable.
 * Expected Result: A validated request object supplies all data needed for create-table script generation.
 * Next Steps     : Align field names with the repo DTOs if integrating into an existing controller layer.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public record TableCreateRequest(
        String schemaName,
        String tableName,
        java.util.List<ColumnDefinition> columns,
        OperationMode mode,
        Integer serial
) {

    /**
     * Applies the business validation needed before generating or executing table creation.
     * Why it exists: invalid names or missing serial in script mode would violate R2 and AC1.
     * Inputs: none.
     * Output: none.
     * Errors raised: TableScriptException for invalid input.
     */
    public void validate() {
        if (schemaName == null || schemaName.isBlank() || tableName == null || tableName.isBlank()) {
            throw new TableScriptException(400, ErrorCode.TABLE_REQUEST_INVALID, "Schema name and table name are required.");
        }
        if (columns == null || columns.isEmpty()) {
            throw new TableScriptException(400, ErrorCode.TABLE_REQUEST_INVALID, "At least one column is required.");
        }
        for (ColumnDefinition column : columns) {
            column.validate();
        }
        if (mode == OperationMode.SCRIPT && serial == null) {
            throw new TableScriptException(400, ErrorCode.TABLE_SCRIPT_SERIAL_REQUIRED, "Serial is required when mode=script.");
        }
    }
}

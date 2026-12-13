package com.aava.dpai.tablescript.model;

import java.util.List;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/model/TableAlterRequest.java
 * File           : TableAlterRequest.java - Input model for alter-table requests with additive and removable column changes.
 * Requirements Covered :
 *   - R1 [WI] via mode and serial support for PUT operations.
 *   - R2 [WI] via schema/table and column deltas used to generate alter scripts.
 *   - R3 [WI] via change lists enabling one changeset per change.
 * Where To Put This File : Place in the request/model package for update table endpoint handling.
 * Before You Run : Compile as part of the Java sources.
 * How To Run     : Used by TableDdlController.alterTable.
 * Expected Result: A validated alter request provides deterministic script input.
 * Next Steps     : Extend with rename/change-type operations if future stories require them.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public record TableAlterRequest(
        String schemaName,
        String tableName,
        java.util.List<ColumnDefinition> addColumns,
        java.util.List<String> dropColumns,
        OperationMode mode,
        Integer serial
) {

    /**
     * Validates alter-table input before any script generation occurs.
     * Why it exists: R3 requires precise per-change changesets, which needs valid column and table metadata.
     * Inputs: none.
     * Output: none.
     * Errors raised: TableScriptException for invalid request state.
     */
    public void validate() {
        if (schemaName == null || schemaName.isBlank() || tableName == null || tableName.isBlank()) {
            throw new TableScriptException(400, ErrorCode.TABLE_REQUEST_INVALID, "Schema name and table name are required.");
        }
        boolean hasAdd = addColumns != null && !addColumns.isEmpty();
        boolean hasDrop = dropColumns != null && !dropColumns.isEmpty();
        if (!hasAdd && !hasDrop) {
            throw new TableScriptException(400, ErrorCode.TABLE_REQUEST_INVALID, "At least one add or drop column change is required.");
        }
        if (hasAdd) {
            for (ColumnDefinition column : addColumns) {
                column.validate();
            }
        }
        if (hasDrop) {
            for (String columnName : dropColumns) {
                if (columnName == null || columnName.isBlank()) {
                    throw new TableScriptException(400, ErrorCode.TABLE_REQUEST_INVALID, "Drop column names must not be blank.");
                }
            }
        }
        if (mode == OperationMode.SCRIPT && serial == null) {
            throw new TableScriptException(400, ErrorCode.TABLE_SCRIPT_SERIAL_REQUIRED, "Serial is required when mode=script.");
        }
    }
}

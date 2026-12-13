package com.aava.dpai.tablescript.service;

import com.aava.dpai.tablescript.config.ScriptSettings;
import com.aava.dpai.tablescript.model.ColumnDefinition;
import com.aava.dpai.tablescript.model.ScriptResponse;
import com.aava.dpai.tablescript.model.TableAlterRequest;
import com.aava.dpai.tablescript.model.TableCreateRequest;
import com.aava.dpai.tablescript.model.TableDropRequest;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.stream.Collectors;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/service/TableLiquibaseScriptService.java
 * File           : TableLiquibaseScriptService.java - Generates Liquibase-compatible PostgreSQL SQL with per-change rollback, comments and validation queries.
 * Requirements Covered :
 *   - R2 [WI] via generateCreateScript/generateAlterScript/generateDropScript.
 *   - R3 [WI] via one changeset per change, rollback blocks, comments, select query and validation lines.
 *   - AC1 [WI] via script-mode create output.
 *   - AC4 [WI] via PostgreSQL 16-friendly SQL structure for update, rollback and update again workflows.
 * Where To Put This File : Place in the service layer that translates table requests into Liquibase SQL artifacts.
 * Before You Run :
 *   1. Use Java 17 or later.
 *   2. Set script settings environment variables if you want non-default studio/release metadata.
 * How To Run     : Used by TableOperationService through the standalone App or integrated controller.
 * Expected Result: Valid SQL text is returned with a Liquibase-style filename and rollback instructions per change.
 * Next Steps     : Extend the generated SQL if the target platform requires grants, indexes or comments on columns.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public class TableLiquibaseScriptService {
    private static final DateTimeFormatter AUTHOR_SUFFIX = DateTimeFormatter.ofPattern("yyyyMMddHHmmss", Locale.ROOT);
    private final ScriptSettings settings;

    public TableLiquibaseScriptService(ScriptSettings settings) {
        this.settings = settings;
    }

    /**
     * Builds the create-table response expected in script mode.
     * Why it exists: AC1 requires no DDL execution and instead returns the DDL plus rollback-capable script content.
     * Inputs: app identifier and validated create request.
     * Output: script response containing file name and generated SQL.
     * Errors raised: none once the request is validated by the caller.
     */
    public ScriptResponse generateCreateScript(String appId, TableCreateRequest request) {
        List<String> changes = buildCreateChanges(request);
        String ddl = buildScriptEnvelope(request.serial(), request.schemaName(), request.tableName(), "create", changes);
        return new ScriptResponse(appId, "CREATE_TABLE", "script", 200, buildFileName(request.serial(), request.tableName()), ddl,
                "Liquibase create-table script generated successfully.");
    }

    /**
     * Builds the alter-table response for add/drop column changes.
     * Why it exists: R2 and R3 require script output for PUT with one changeset per individual change.
     * Inputs: app identifier and validated alter request.
     * Output: script response containing file name and generated SQL.
     * Errors raised: none once the request is validated by the caller.
     */
    public ScriptResponse generateAlterScript(String appId, TableAlterRequest request) {
        List<String> changes = buildAlterChanges(request);
        String ddl = buildScriptEnvelope(request.serial(), request.schemaName(), request.tableName(), "alter", changes);
        return new ScriptResponse(appId, "ALTER_TABLE", "script", 200, buildFileName(request.serial(), request.tableName()), ddl,
                "Liquibase alter-table script generated successfully.");
    }

    /**
     * Builds the drop-table response with rollback guidance.
     * Why it exists: R2 and R3 require delete operations to return a script rather than execute DDL in script mode.
     * Inputs: app identifier and validated drop request.
     * Output: script response containing file name and generated SQL.
     * Errors raised: none once the request is validated by the caller.
     */
    public ScriptResponse generateDropScript(String appId, TableDropRequest request) {
        List<String> changes = buildDropChanges(request);
        String ddl = buildScriptEnvelope(request.serial(), request.schemaName(), request.tableName(), "drop", changes);
        return new ScriptResponse(appId, "DROP_TABLE", "script", 200, buildFileName(request.serial(), request.tableName()), ddl,
                "Liquibase drop-table script generated successfully.");
    }

    private List<String> buildCreateChanges(TableCreateRequest request) {
        List<String> lines = new ArrayList<>();
        String fullTableName = qualifiedName(request.schemaName(), request.tableName());
        String allColumnsSql = request.columns().stream().map(this::buildColumnSql).collect(Collectors.joining(",\n    "));
        String rollbackDrop = "DROP TABLE IF EXISTS " + fullTableName + ";";

        lines.add(buildChangeset(request.serial(), 1, "Create table " + fullTableName,
                "CREATE TABLE " + fullTableName + " (\n    " + allColumnsSql + "\n);",
                rollbackDrop));
        return lines;
    }

    private List<String> buildAlterChanges(TableAlterRequest request) {
        List<String> lines = new ArrayList<>();
        String fullTableName = qualifiedName(request.schemaName(), request.tableName());
        int sequence = 1;

        if (request.addColumns() != null) {
            for (ColumnDefinition column : request.addColumns()) {
                String forward = "ALTER TABLE " + fullTableName + " ADD COLUMN " + buildColumnSql(column) + ";";
                String rollback = "ALTER TABLE " + fullTableName + " DROP COLUMN IF EXISTS \"" + sanitizeIdentifier(column.name()) + "\";";
                lines.add(buildChangeset(request.serial(), sequence++, "Add column " + column.name() + " to " + fullTableName, forward, rollback));
            }
        }

        if (request.dropColumns() != null) {
            for (String columnName : request.dropColumns()) {
                String sanitized = sanitizeIdentifier(columnName);
                String forward = "ALTER TABLE " + fullTableName + " DROP COLUMN IF EXISTS \"" + sanitized + "\";";
                String rollback = "-- Rollback note: recreate dropped column \"" + sanitized + "\" with its original type before running rollback.";
                lines.add(buildChangeset(request.serial(), sequence++, "Drop column " + sanitized + " from " + fullTableName, forward, rollback));
            }
        }
        return lines;
    }

    private List<String> buildDropChanges(TableDropRequest request) {
        String fullTableName = qualifiedName(request.schemaName(), request.tableName());
        List<String> lines = new ArrayList<>();
        lines.add(buildChangeset(request.serial(), 1, "Drop table " + fullTableName,
                "DROP TABLE IF EXISTS " + fullTableName + ";",
                "-- Rollback note: recreate table " + fullTableName + " using the prior approved DDL before rollback."));
        return lines;
    }

    private String buildScriptEnvelope(int serial, String schemaName, String tableName, String operation, List<String> changes) {
        String fullTableName = qualifiedName(schemaName, tableName);
        StringBuilder builder = new StringBuilder();

        // AC4: include clear comments and validation steps for Liquibase update, rollback and update-again workflow.
        builder.append("-- Liquibase SQL script generated for User Story 129023\n");
        builder.append("-- Release: ").append(settings.getRelease()).append("\n");
        builder.append("-- Studio: ").append(settings.getStudio()).append("\n");
        builder.append("-- Studio folder: ").append(settings.getStudioFolder()).append("\n");
        builder.append("-- Grant property: ").append(settings.getGrantProperty()).append("\n");
        builder.append("-- Operation: ").append(operation).append("\n");
        builder.append("-- Serial: ").append(serial).append("\n");
        builder.append("-- Table: ").append(fullTableName).append("\n\n");
        builder.append("-- Validation query before deployment\n");
        builder.append("SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema = '")
                .append(escapeSqlLiteral(schemaName))
                .append("' AND table_name = '")
                .append(escapeSqlLiteral(tableName))
                .append("';\n\n");

        for (String change : changes) {
            builder.append(change).append("\n\n");
        }

        builder.append("-- Post-deployment validation lines\n");
        builder.append("SELECT column_name, data_type, is_nullable\n");
        builder.append("FROM information_schema.columns\n");
        builder.append("WHERE table_schema = '").append(escapeSqlLiteral(schemaName)).append("'\n");
        builder.append("  AND table_name = '").append(escapeSqlLiteral(tableName)).append("'\n");
        builder.append("ORDER BY ordinal_position;\n\n");

        builder.append("-- Liquibase usage note\n");
        builder.append("-- 1. Run liquibase update using this SQL changelog wrapper or converted changesets.\n");
        builder.append("-- 2. Run liquibase rollbackCount 1 (or the required count) to verify rollback.\n");
        builder.append("-- 3. Run liquibase update again to verify repeatable deployment on PostgreSQL 16.\n");

        return builder.toString();
    }

    private String buildChangeset(int serial, int sequence, String comment, String forwardSql, String rollbackSql) {
        String author = "agent1-" + LocalDateTime.now().format(AUTHOR_SUFFIX);
        return "--changeset " + author + ":" + serial + "-" + sequence + "\n"
                + "--comment " + comment + "\n"
                + forwardSql + "\n"
                + "--rollback " + rollbackSql;
    }

    private String buildColumnSql(ColumnDefinition column) {
        StringBuilder builder = new StringBuilder();
        builder.append("\"").append(sanitizeIdentifier(column.name())).append("\"")
                .append(" ")
                .append(column.dataType().trim());

        if (column.defaultValue() != null && !column.defaultValue().isBlank()) {
            builder.append(" DEFAULT ").append(column.defaultValue().trim());
        }

        if (!column.nullable()) {
            builder.append(" NOT NULL");
        }

        if (column.primaryKey()) {
            builder.append(" PRIMARY KEY");
        }
        return builder.toString();
    }

    private String buildFileName(int serial, String tableName) {
        return serial + "-AAVA-" + settings.getStudio() + "-" + normalizeFileToken(tableName) + "-DDL.sql";
    }

    private String qualifiedName(String schemaName, String tableName) {
        return "\"" + sanitizeIdentifier(schemaName) + "\".\"" + sanitizeIdentifier(tableName) + "\"";
    }

    private String sanitizeIdentifier(String identifier) {
        return identifier.trim().replace("\"", "");
    }

    private String normalizeFileToken(String token) {
        return token.trim().replaceAll("[^A-Za-z0-9]+", "_").toUpperCase(Locale.ROOT);
    }

    private String escapeSqlLiteral(String value) {
        return value.replace("'", "''");
    }
}

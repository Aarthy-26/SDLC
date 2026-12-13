package com.aava.dpai.tablescript.service;

import com.aava.dpai.tablescript.config.ScriptSettings;
import com.aava.dpai.tablescript.model.ErrorCode;
import com.aava.dpai.tablescript.model.OperationMode;
import com.aava.dpai.tablescript.model.ScriptResponse;
import com.aava.dpai.tablescript.model.TableAlterRequest;
import com.aava.dpai.tablescript.model.TableCreateRequest;
import com.aava.dpai.tablescript.model.TableDropRequest;
import com.aava.dpai.tablescript.model.TableScriptException;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/service/TableOperationService.java
 * File           : TableOperationService.java - Validates mode-specific behavior and dispatches to script generation or execute placeholders.
 * Requirements Covered :
 *   - R1 [WI] via createTable/alterTable/dropTable supporting execute and script modes.
 *   - R2 [WI] via delegation to script service when mode=script.
 *   - AC1 [WI] via create in script mode skipping execution.
 *   - AC2 [WI] via validateExecuteAllowed returning TABLE_DDL_EXECUTE_DISABLED semantics.
 *   - AC3 [WI] via reliance on validated OperationMode.
 * Where To Put This File : Place in the application/service layer between controllers and DDL execution or script generation components.
 * Before You Run : Compile as part of the Java sources and configure environment variables as needed.
 * How To Run     : Used by TableDdlController and the standalone App.
 * Expected Result: Requests are validated and produce either a script response or an execute-mode placeholder response.
 * Next Steps     : Replace execute placeholders with the actual repository-backed DDL execution path when integrating.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public class TableOperationService {
    private final ScriptSettings settings;
    private final TableLiquibaseScriptService scriptService;

    public TableOperationService(ScriptSettings settings, TableLiquibaseScriptService scriptService) {
        this.settings = settings;
        this.scriptService = scriptService;
    }

    /**
     * Processes create-table requests according to the requested mode.
     * Why it exists: R1 and AC1 require script mode to return DDL instead of executing it.
     * Inputs: app identifier and create request.
     * Output: script response or execute placeholder response.
     * Errors raised: TableScriptException for invalid requests or disabled execute mode.
     */
    public ScriptResponse createTable(String appId, TableCreateRequest request) {
        request.validate();
        if (request.mode() == OperationMode.SCRIPT) {
            return scriptService.generateCreateScript(appId, request);
        }
        validateExecuteAllowed();
        return executePlaceholder(appId, "CREATE_TABLE", request.tableName());
    }

    /**
     * Processes alter-table requests according to the requested mode.
     * Why it exists: R1 and R2 require PUT to support both execute and script behavior.
     * Inputs: app identifier and alter request.
     * Output: script response or execute placeholder response.
     * Errors raised: TableScriptException for invalid requests or disabled execute mode.
     */
    public ScriptResponse alterTable(String appId, TableAlterRequest request) {
        request.validate();
        if (request.mode() == OperationMode.SCRIPT) {
            return scriptService.generateAlterScript(appId, request);
        }
        validateExecuteAllowed();
        return executePlaceholder(appId, "ALTER_TABLE", request.tableName());
    }

    /**
     * Processes drop-table requests according to the requested mode.
     * Why it exists: R1 and R2 require DELETE to support both execute and script behavior.
     * Inputs: app identifier and drop request.
     * Output: script response or execute placeholder response.
     * Errors raised: TableScriptException for invalid requests or disabled execute mode.
     */
    public ScriptResponse dropTable(String appId, TableDropRequest request) {
        request.validate();
        if (request.mode() == OperationMode.SCRIPT) {
            return scriptService.generateDropScript(appId, request);
        }
        validateExecuteAllowed();
        return executePlaceholder(appId, "DROP_TABLE", request.tableName());
    }

    /**
     * Enforces the story rule that execute mode must be blocked when the config disables it.
     * Why it exists: AC2 explicitly requires 409 TABLE_DDL_EXECUTE_DISABLED.
     * Inputs: none.
     * Output: none.
     * Errors raised: TableScriptException with status 409.
     */
    public void validateExecuteAllowed() {
        if (!settings.isExecuteEnabled()) {
            throw new TableScriptException(409, ErrorCode.TABLE_DDL_EXECUTE_DISABLED,
                    "Execute mode is disabled by APP_TABLE_DDL_EXECUTE_ENABLED.");
        }
    }

    private ScriptResponse executePlaceholder(String appId, String operation, String tableName) {
        return new ScriptResponse(appId, operation, "execute", 200, null, null,
                "Execute mode accepted for table " + tableName + ", but actual DDL execution must be wired to the target repository service.");
    }
}

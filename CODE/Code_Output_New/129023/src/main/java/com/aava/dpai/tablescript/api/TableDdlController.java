package com.aava.dpai.tablescript.api;

import com.aava.dpai.tablescript.config.ScriptSettings;
import com.aava.dpai.tablescript.model.ErrorCode;
import com.aava.dpai.tablescript.model.OperationMode;
import com.aava.dpai.tablescript.model.ScriptResponse;
import com.aava.dpai.tablescript.model.TableAlterRequest;
import com.aava.dpai.tablescript.model.TableCreateRequest;
import com.aava.dpai.tablescript.model.TableDropRequest;
import com.aava.dpai.tablescript.model.TableScriptException;
import com.aava.dpai.tablescript.model.TableScriptSettingsResponse;
import com.aava.dpai.tablescript.service.TableOperationService;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/api/TableDdlController.java
 * File           : TableDdlController.java - Thin controller-style facade for create, alter, drop and script-settings operations.
 * Requirements Covered :
 *   - R1 [WI] via createTable/alterTable/dropTable.
 *   - R4 [WI] via getScriptSettings.
 *   - AC2 [WI] via propagation of execute-disabled behavior.
 *   - AC3 [WI] via mode parsing and invalid-mode rejection.
 * Where To Put This File : Place in the API/controller layer and bind each method to the matching HTTP endpoint in the target service.
 * Before You Run : Compile as part of the Java sources. When integrating, map HTTP request bodies and query params to these methods.
 * How To Run     : Used by App or a real web framework adapter.
 * Expected Result: Valid requests return structured responses; invalid mode or disabled execute paths raise structured exceptions.
 * Next Steps     : Add framework annotations such as Spring MVC or JAX-RS annotations in the target repository.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public class TableDdlController {
    private final TableOperationService operationService;
    private final ScriptSettings settings;

    public TableDdlController(TableOperationService operationService, ScriptSettings settings) {
        this.operationService = operationService;
        this.settings = settings;
    }

    /**
     * Handles POST /api/apps/{appId}/tables in controller-style form.
     * Why it exists: R1 requires create to support execute and script modes.
     * Inputs: application id and request body.
     * Output: script or execute response.
     * Errors raised: TableScriptException for invalid mode or invalid request state.
     */
    public ScriptResponse createTable(String appId, TableCreateRequest request) {
        TableCreateRequest normalized = new TableCreateRequest(
                request.schemaName(),
                request.tableName(),
                request.columns(),
                normalizeMode(request.mode()),
                request.serial()
        );
        return operationService.createTable(appId, normalized);
    }

    /**
     * Handles PUT /api/apps/{appId}/tables in controller-style form.
     * Why it exists: R1 requires alter to support execute and script modes.
     * Inputs: application id and request body.
     * Output: script or execute response.
     * Errors raised: TableScriptException for invalid mode or invalid request state.
     */
    public ScriptResponse alterTable(String appId, TableAlterRequest request) {
        TableAlterRequest normalized = new TableAlterRequest(
                request.schemaName(),
                request.tableName(),
                request.addColumns(),
                request.dropColumns(),
                normalizeMode(request.mode()),
                request.serial()
        );
        return operationService.alterTable(appId, normalized);
    }

    /**
     * Handles DELETE /api/apps/{appId}/tables in controller-style form.
     * Why it exists: R1 requires drop to support execute and script modes.
     * Inputs: application id and request body.
     * Output: script or execute response.
     * Errors raised: TableScriptException for invalid mode or invalid request state.
     */
    public ScriptResponse dropTable(String appId, TableDropRequest request) {
        TableDropRequest normalized = new TableDropRequest(
                request.schemaName(),
                request.tableName(),
                normalizeMode(request.mode()),
                request.serial()
        );
        return operationService.dropTable(appId, normalized);
    }

    /**
     * Handles GET /api/apps/{appId}/tables/script-settings.
     * Why it exists: R4 requires the UI to discover what script and execute behavior is enabled.
     * Inputs: application id, unused in this standalone sample but retained to match endpoint semantics.
     * Output: settings response object.
     * Errors raised: none.
     */
    public TableScriptSettingsResponse getScriptSettings(String appId) {
        return settings.toResponse();
    }

    private OperationMode normalizeMode(OperationMode mode) {
        if (mode == null) {
            return OperationMode.EXECUTE;
        }
        if (mode != OperationMode.EXECUTE && mode != OperationMode.SCRIPT) {
            throw new TableScriptException(400, ErrorCode.TABLE_SCRIPT_INVALID, "Unsupported mode.");
        }
        return mode;
    }
}

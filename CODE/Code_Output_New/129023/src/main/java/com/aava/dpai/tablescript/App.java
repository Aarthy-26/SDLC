package com.aava.dpai.tablescript;

import com.aava.dpai.tablescript.api.TableDdlController;
import com.aava.dpai.tablescript.config.ScriptSettings;
import com.aava.dpai.tablescript.model.ColumnDefinition;
import com.aava.dpai.tablescript.model.OperationMode;
import com.aava.dpai.tablescript.model.TableCreateRequest;
import com.aava.dpai.tablescript.service.TableLiquibaseScriptService;
import com.aava.dpai.tablescript.service.TableOperationService;

import java.util.List;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/App.java
 * File           : App.java - Standalone demo entry point that shows how to generate Liquibase SQL for table DDL requests.
 * Requirements Covered :
 *   - R1 [WI] via App.main calling controller methods configured for mode handling.
 *   - R2 [WI] via App.main demonstrating script generation and file naming.
 *   - R4 [WI] via App.main printing script settings.
 *   - AC1 [WI] via App.main showing create in script mode returns DDL content.
 * Where To Put This File : Place under src/main/java/com/aava/dpai/tablescript in a standalone Java module or merge into the API service source root as a sample runner.
 * Before You Run :
 *   1. Use Java 17 or later.
 *   2. Compile all Java files under src/main/java.
 *   3. Optionally set environment variables APP_TABLE_DDL_EXECUTE_ENABLED, APP_TABLE_SCRIPT_STUDIO, APP_TABLE_SCRIPT_RELEASE, APP_TABLE_SCRIPT_STUDIO_FOLDER, APP_TABLE_SCRIPT_GRANT_PROPERTY.
 *   4. No database setup is required for this standalone demonstration because script mode does not execute DDL.
 * How To Run     : javac -d out $(find src/main/java -name "*.java") && java -cp out com.aava.dpai.tablescript.App
 * Expected Result: The console prints script settings plus a generated Liquibase create-table SQL file name and SQL body.
 * Next Steps     : Wire the controller methods to real HTTP endpoints and replace the execute placeholder with the repository's real DDL execution service.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read safely; this file is a standalone demo bootstrap.
 */
public class App {

    /**
     * Demonstrates the story end-to-end with a create-table request in script mode.
     * Why it exists: to provide a runnable example for R1, R2, R4 and AC1.
     * Inputs: command-line arguments are ignored in this demo.
     * Output: prints generated settings and SQL to standard output.
     * Errors raised: any configuration or validation errors surface as runtime exceptions.
     */
    public static void main(String[] args) {
        // ---- Step 1: build dependencies exactly once for the standalone flow ----
        ScriptSettings settings = ScriptSettings.fromEnvironment();
        TableLiquibaseScriptService scriptService = new TableLiquibaseScriptService(settings);
        TableOperationService operationService = new TableOperationService(settings, scriptService);
        TableDdlController controller = new TableDdlController(operationService, settings);

        // ---- Step 2: prepare a create-table request that uses fake, non-PII sample data ----
        TableCreateRequest request = new TableCreateRequest(
                "analytics",
                "customer_profile",
                List.of(
                        new ColumnDefinition("id", "BIGINT", false, true, null),
                        new ColumnDefinition("email", "VARCHAR(255)", false, false, null),
                        new ColumnDefinition("status", "VARCHAR(30)", false, false, "'ACTIVE'"),
                        new ColumnDefinition("created_at", "TIMESTAMP", false, false, "CURRENT_TIMESTAMP")
                ),
                OperationMode.SCRIPT,
                101
        );

        // ---- Step 3: expose settings for the UI-facing endpoint requirement (R4) ----
        System.out.println("Script settings:");
        System.out.println(controller.getScriptSettings("demo-app"));

        // ---- Step 4: generate a Liquibase script instead of executing DDL (AC1) ----
        System.out.println("\nGenerated create-table script response:");
        System.out.println(controller.createTable("demo-app", request));
    }
}

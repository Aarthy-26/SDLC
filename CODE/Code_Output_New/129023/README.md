# 129023 - Table DDL as Liquibase script (API)

## What This Does
This output adds a standalone Java 17 implementation that generates Liquibase SQL scripts for table create, alter and drop operations instead of executing DDL directly when the request mode is `script`. It also exposes script settings and validates execution mode against configuration.

The implementation is intentionally standalone because the Azure DevOps repository content could not be read due to authentication failure, so no existing project classes could be safely reused.

## Requirement Summary
- R1 [WI] Support `mode=execute` (default) and `mode=script` for table create, alter and delete operations.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/api/TableDdlController.java -> createTable/alterTable/dropTable`
- R2 [WI] In `script` mode, do not execute DDL; return generated DDL and filename `<NNN>-AAVA-<STUDIO>-<TABLE>-DDL.sql`.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/service/TableLiquibaseScriptService.java -> generateCreateScript/generateAlterScript/generateDropScript`
- R3 [WI] Each generated script must include one changeset per change, rollback for each, comments, select query and validation lines.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/service/TableLiquibaseScriptService.java -> buildCreateChanges/buildAlterChanges/buildDropChanges/buildScriptEnvelope`
- R4 [WI] Provide `GET /api/apps/{appId}/tables/script-settings` for UI settings.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/api/TableDdlController.java -> getScriptSettings`
- R5 [WI] Read config values: `APP_TABLE_DDL_EXECUTE_ENABLED`, `APP_TABLE_SCRIPT_STUDIO`, `APP_TABLE_SCRIPT_RELEASE`, `APP_TABLE_SCRIPT_STUDIO_FOLDER`, `APP_TABLE_SCRIPT_GRANT_PROPERTY`.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/config/ScriptSettings.java -> fromEnvironment`
- AC1 [WI] Given `mode=script`, when a table is created, then no DDL runs and the answer holds the DDL and Liquibase file with a rollback.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/service/TableOperationService.java -> createTable`
- AC2 [WI] Given `APP_TABLE_DDL_EXECUTE_ENABLED=false`, when execute mode is requested, then the answer is `409 TABLE_DDL_EXECUTE_DISABLED`.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/service/TableOperationService.java -> validateExecuteAllowed`
- AC3 [WI] Given an unknown mode, then the answer is `400 TABLE_SCRIPT_INVALID`.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/model/OperationMode.java -> fromValue`
- AC4 [WI] A generated create / alter / drop script passes Liquibase update, rollback and update again on PostgreSQL 16.
  - Mapped to `src/main/java/com/aava/dpai/tablescript/service/TableLiquibaseScriptService.java -> buildScriptEnvelope`

## Folder Structure
```text
129023/
├── README.md                                  - This guide and requirement mapping
├── src/main/java/com/aava/dpai/tablescript/App.java                           - Demo entry point for standalone execution
├── src/main/java/com/aava/dpai/tablescript/api/TableDdlController.java        - Thin controller-style facade for table operations
├── src/main/java/com/aava/dpai/tablescript/config/ScriptSettings.java         - Reads script and execution settings from environment
├── src/main/java/com/aava/dpai/tablescript/model/ColumnDefinition.java        - Column metadata for create and alter requests
├── src/main/java/com/aava/dpai/tablescript/model/ErrorCode.java               - Error codes required by the story
├── src/main/java/com/aava/dpai/tablescript/model/OperationMode.java           - Supported execution modes with validation
├── src/main/java/com/aava/dpai/tablescript/model/ScriptResponse.java          - Response payload containing ddl and file metadata
├── src/main/java/com/aava/dpai/tablescript/model/TableAlterRequest.java       - Input model for alter table requests
├── src/main/java/com/aava/dpai/tablescript/model/TableCreateRequest.java      - Input model for create table requests
├── src/main/java/com/aava/dpai/tablescript/model/TableDropRequest.java        - Input model for drop table requests
├── src/main/java/com/aava/dpai/tablescript/model/TableScriptSettingsResponse.java - UI-facing script settings payload
├── src/main/java/com/aava/dpai/tablescript/service/TableLiquibaseScriptService.java - Builds Liquibase SQL with rollbacks and validation
└── src/main/java/com/aava/dpai/tablescript/service/TableOperationService.java - Orchestrates mode validation and script generation
```

## Where To Place Each File
| Output file | Place in repo/project at | NEW / MODIFIED |
|---|---|---|
| README.md | Root of the generated story folder for implementation guidance | NEW |
| src/main/java/com/aava/dpai/tablescript/App.java | Java source root in API service or standalone module | NEW |
| src/main/java/com/aava/dpai/tablescript/api/TableDdlController.java | API/controller layer handling table endpoints | NEW |
| src/main/java/com/aava/dpai/tablescript/config/ScriptSettings.java | Config layer for environment-based settings | NEW |
| src/main/java/com/aava/dpai/tablescript/model/*.java | Domain/request-response models package | NEW |
| src/main/java/com/aava/dpai/tablescript/service/*.java | Service layer for validation and Liquibase script generation | NEW |

## Setup
1. Use Java 17 or later.
2. Place the generated folder into the target project or keep it standalone.
3. Set environment variables as needed:
   - `APP_TABLE_DDL_EXECUTE_ENABLED`
   - `APP_TABLE_SCRIPT_STUDIO`
   - `APP_TABLE_SCRIPT_RELEASE`
   - `APP_TABLE_SCRIPT_STUDIO_FOLDER`
   - `APP_TABLE_SCRIPT_GRANT_PROPERTY`
4. If integrating into an existing API, wire `TableDdlController` methods to the real POST/PUT/DELETE and GET routes.
5. If using standalone mode, compile the source files with `javac`.

## How To Run
### Standalone demo
```bash
cd CODE/Code_Output_New/129023
javac -d out $(find src/main/java -name "*.java")
java -cp out com.aava.dpai.tablescript.App
```

## Expected Result
The demo prints:
- script settings loaded from the environment,
- a generated Liquibase create-table SQL script,
- the generated filename in the format `<NNN>-AAVA-<STUDIO>-<TABLE>-DDL.sql`.

## Next Steps
1. Replace the demo entry point with real controller wiring in the target API service.
2. Connect the request models to the existing DTO layer if the repo already provides one.
3. Add persistence metadata lookup if alter-table operations should compare current database state.
4. Add unit and integration tests in the target repo.

## Assumptions
- ASSUMPTION: Repository content could not be read because the provided Azure DevOps repo access failed with authentication error.
- ASSUMPTION: A standalone Java implementation is safer than pretending to modify unknown existing classes.
- ASSUMPTION: `script-settings` should return current config and whether execute mode is enabled.
- ASSUMPTION: `serial` is mandatory for `script` mode so the output filename can match the required pattern.
- ASSUMPTION: PostgreSQL 16 compatible SQL means standard quoted identifiers and transactional-safe DDL comments/validation output.
- ASSUMPTION: Execute mode is represented but intentionally does not execute database DDL in this standalone output; instead it returns a placeholder success message when enabled, because no repository/database execution layer was available to reuse safely.

## Inputs Used
- Work item 129023 from Azure DevOps backlog URL.
- Repo link provided, but content could not be read due to authentication failure.
- No doc given.

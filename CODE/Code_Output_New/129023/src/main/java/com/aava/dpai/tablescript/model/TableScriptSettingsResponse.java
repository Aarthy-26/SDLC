package com.aava.dpai.tablescript.model;

/**
 * User Story     : 129023 - Table DDL as Liquibase script (API)
 * Version        : CODE/Code_Output_New/129023/src/main/java/com/aava/dpai/tablescript/model/TableScriptSettingsResponse.java
 * File           : TableScriptSettingsResponse.java - UI-facing response that tells the client what script settings are active.
 * Requirements Covered :
 *   - R4 [WI] via the script-settings response contract.
 *   - R5 [WI] via exact config-derived fields.
 * Where To Put This File : Place in the model/DTO package shared by the script-settings endpoint.
 * Before You Run : Compile as part of the Java sources.
 * How To Run     : Used by ScriptSettings.toResponse and the controller getScriptSettings method.
 * Expected Result: The UI can discover execute enablement, studio, release, folder and grant property values.
 * Next Steps     : Add JSON annotations if the target framework needs explicit property naming.
 * Assumptions    : ASSUMPTION: not found in repo because repository content could not be read.
 */
public record TableScriptSettingsResponse(
        boolean executeEnabled,
        String studio,
        String release,
        String studioFolder,
        String grantProperty
) {
}

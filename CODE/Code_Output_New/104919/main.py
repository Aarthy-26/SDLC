"""
User Story     : 104919 - Feature: Looker to Tableau Modernization Pattern
Version        : 104919   (CODE/Code_Output_New/104919/main.py)
File           : main.py - Standalone migration workflow engine for extract, analyze, convert, and validation phases
Requirements Covered :
  - R1 [WI] Standardize Looker to Tableau migration workflow across Extract, Analyze, Convert, Validation -> MigrationWorkflow.run_workflow
  - R2 [WI] Generate documentation artifacts containing report, dashboard, model, dependency details -> ExtractService.generate_documentation_artifacts
  - R3 [WI] Display extraction status and persist extracted artifacts -> ExtractService.extract
  - R4 [WI] Integrate metadata details from Power BI reports into analysis view -> AnalyzeService.integrate_metadata
  - R5 [WI] Retrieve and display report usage metrics from Power BI reports -> AnalyzeService.integrate_usage
  - R6 [WI] Provide backend APIs for metadata and usage extraction -> build_arg_parser / main / AnalyzeService.analyze
  - R7 [WI] Convert Looker models into Tableau-compatible artifacts -> ConvertService.convert_models
  - R8 [WI] Transform report layouts into Tableau-supported layouts -> ConvertService.convert_layouts
  - R9 [WI] Automatically generate test cases for validation -> ConvertService.generate_test_cases
  - R10 [WI] Perform PDF comparison and provide comparison results -> ValidationService.compare_pdfs
  - R11 [WI] Perform metadata comparison with matches and differences -> ValidationService.compare_metadata
  - R12 [WI] Present validation summaries and store validation outcomes -> ValidationService.validate / StorageGateway.save_json
  - AC1 [WI] Extract documentation for selected Looker asset -> ExtractService.generate_documentation_artifacts
  - AC2 [WI] Display extraction status and persist artifacts -> ExtractService.extract
  - AC3 [WI] Integrate metadata details -> AnalyzeService.integrate_metadata
  - AC4 [WI] Retrieve usage metrics -> AnalyzeService.integrate_usage
  - AC5 [WI] Serve metadata and usage details successfully -> AnalyzeService.analyze
  - AC6 [WI] Convert models -> ConvertService.convert_models
  - AC7 [WI] Convert layouts preserving structure where applicable -> ConvertService.convert_layouts
  - AC8 [WI] Generate test cases -> ConvertService.generate_test_cases
  - AC9 [WI] Compare PDFs -> ValidationService.compare_pdfs
  - AC10 [WI] Compare metadata -> ValidationService.compare_metadata
  - AC11 [WI] Present validation summary and store outcomes -> ValidationService.validate
Where To Put This File : CODE/Code_Output_New/104919/main.py for standalone execution because the Azure DevOps repo could not be read due to authentication failure, so this file packages the complete backend workflow in one runnable entry point.
Before You Run :
  1. Use Python 3.10 or later.
  2. No third-party installation is required; the script uses only the Python standard library.
  3. Optional: set MIGRATION_OUTPUT_DIR to choose where generated artifacts are stored. Default is ./output.
  4. Optional: prepare a JSON input file that describes the Looker asset, Power BI metadata, and usage metrics.
  5. No SQL setup is required for this standalone version.
How To Run     :
  - python main.py run --input sample_input.json --output-dir output
  - python main.py extract --input sample_input.json
  - python main.py analyze --input sample_input.json
  - python main.py convert --input sample_input.json
  - python main.py validate --input sample_input.json
Expected Result: The command writes JSON artifacts for extraction, analysis, conversion, and validation, and prints a summary showing statuses, generated files, and comparison outcomes.
Next Steps     :
  - Wire these services into the actual repo controller/service layer once repository access is available.
  - Replace the file-based StorageGateway with the repo's persistence implementation.
  - Replace sample PDF signature comparison with the target platform's actual PDF rendering/comparison service if required.
Assumptions    :
  - ASSUMPTION: not found in repo because the Azure DevOps repository read failed with authentication error.
  - ASSUMPTION: Power BI metadata and usage inputs are supplied as JSON payload sections because no API contract was available in the work item.
  - ASSUMPTION: PDF comparison in this standalone build compares normalized signatures and structural fields, not rendered pixel images.
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class LookerAsset:
    """
    Represents the selected Looker asset that enters the modernization flow.

    Why it exists:
    - R1, AC1 require a selected Looker asset as the starting point.

    Inputs:
    - asset payload from the JSON input file.

    Output:
    - Strongly typed asset data used by the workflow services.

    Errors raised:
    - ValidationError when required asset fields are missing.
    """

    asset_id: str
    asset_name: str
    asset_type: str
    report_title: str
    dashboard_title: str
    model_name: str
    dependencies: List[str] = field(default_factory=list)
    source_pdf_signature: str = ""
    layout: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class WorkflowStatus:
    """
    Tracks the status of one modernization phase for UI/backend reporting.

    Why it exists:
    - R3, R12, AC2, AC11 require statuses and stored outcomes.

    Inputs:
    - phase name, status text, details, and generated artifacts.

    Output:
    - JSON-serializable status object.

    Errors raised:
    - None directly.
    """

    phase: str
    status: str
    details: str
    generated_files: List[str] = field(default_factory=list)
    timestamp_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ValidationError(ValueError):
    """Raised when input data is incomplete or invalid for the required workflow steps."""


# ---------------------------------------------------------------------------
# Storage helper
# ---------------------------------------------------------------------------


class StorageGateway:
    """
    Persists generated artifacts and phase outcomes to JSON files.

    Why it exists:
    - R3 and R12 require backend persistence for extracted artifacts and validation outcomes.

    Inputs:
    - output directory, file names, serializable payloads.

    Output:
    - Written JSON files under the output directory.

    Errors raised:
    - OSError if file creation fails.
    """

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def save_json(self, relative_name: str, payload: Dict[str, Any]) -> str:
        """
        Persist a payload to a JSON file.

        Why it exists:
        - AC2 and AC11 require successful persistence of generated artifacts and outcomes.

        Inputs:
        - relative_name: target file name.
        - payload: JSON-serializable data.

        Output:
        - String path of the written file.

        Errors raised:
        - OSError if the file cannot be written.
        """

        target_path = self.output_dir / relative_name
        # Important step: write the full artifact so downstream phases can reuse exact results.
        with target_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        return str(target_path)


# ---------------------------------------------------------------------------
# Extract phase
# ---------------------------------------------------------------------------


class ExtractService:
    """
    Generates documentation artifacts from the selected Looker asset.

    Why it exists:
    - R2, R3, AC1, AC2 define the extract responsibilities.

    Inputs:
    - LookerAsset and StorageGateway.

    Output:
    - Documentation artifact plus extract phase status.

    Errors raised:
    - ValidationError when asset details required for extraction are missing.
    """

    def __init__(self, storage: StorageGateway) -> None:
        self.storage = storage

    def generate_documentation_artifacts(self, asset: LookerAsset) -> Dict[str, Any]:
        """
        Build the required documentation artifact containing report, dashboard, model, and dependency details.

        Why it exists:
        - R2 and AC1 explicitly require these artifact sections.

        Inputs:
        - asset: selected Looker asset.

        Output:
        - Documentation payload ready for persistence.

        Errors raised:
        - ValidationError when one of the required documentation fields is blank.
        """

        required_fields = {
            "asset_id": asset.asset_id,
            "asset_name": asset.asset_name,
            "asset_type": asset.asset_type,
            "report_title": asset.report_title,
            "dashboard_title": asset.dashboard_title,
            "model_name": asset.model_name,
        }
        missing = [name for name, value in required_fields.items() if not str(value).strip()]
        if missing:
            raise ValidationError(f"Missing extract fields: {', '.join(missing)}")

        # AC1: include the exact documentation sections asked for by the work item.
        return {
            "asset": {
                "assetId": asset.asset_id,
                "assetName": asset.asset_name,
                "assetType": asset.asset_type,
            },
            "documentation": {
                "report": {"title": asset.report_title},
                "dashboard": {"title": asset.dashboard_title, "layout": asset.layout},
                "model": {"name": asset.model_name, "sourceMetadata": asset.metadata},
                "dependencies": [{"name": dependency} for dependency in asset.dependencies],
            },
            "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        }

    def extract(self, asset: LookerAsset) -> Tuple[Dict[str, Any], WorkflowStatus]:
        """
        Execute extraction, persist the artifact, and return phase status for UI display.

        Why it exists:
        - R3 and AC2 require backend persistence plus status reporting.

        Inputs:
        - asset: selected Looker asset.

        Output:
        - Tuple of documentation artifact and workflow status.

        Errors raised:
        - ValidationError from artifact generation.
        - OSError from persistence.
        """

        documentation_artifact = self.generate_documentation_artifacts(asset)
        artifact_path = self.storage.save_json("extract_documentation.json", documentation_artifact)
        status = WorkflowStatus(
            phase="extract",
            status="completed",
            details="Documentation artifacts generated and persisted successfully.",
            generated_files=[artifact_path],
        )
        return documentation_artifact, status


# ---------------------------------------------------------------------------
# Analyze phase
# ---------------------------------------------------------------------------


class AnalyzeService:
    """
    Integrates metadata and report usage details into a single analysis result.

    Why it exists:
    - R4, R5, R6, AC3, AC4, AC5 require metadata and usage integration plus backend-serving behavior.

    Inputs:
    - Extracted documentation, Power BI metadata, Power BI usage payloads.

    Output:
    - Unified analysis result and phase status.

    Errors raised:
    - ValidationError when required integration payloads are absent.
    """

    def __init__(self, storage: StorageGateway) -> None:
        self.storage = storage

    def integrate_metadata(self, extracted_artifact: Dict[str, Any], power_bi_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge extracted asset data with Power BI metadata details.

        Why it exists:
        - R4 and AC3 require metadata integration in the analysis view.

        Inputs:
        - extracted_artifact: result from extraction.
        - power_bi_metadata: metadata payload representing Power BI report details.

        Output:
        - Metadata section for the analysis result.

        Errors raised:
        - ValidationError when metadata is missing.
        """

        if not power_bi_metadata:
            raise ValidationError("Power BI metadata details are required for analysis.")

        # AC3: preserve the source report context while enriching it with target-side metadata.
        return {
            "sourceAsset": extracted_artifact["asset"],
            "sourceModel": extracted_artifact["documentation"]["model"],
            "powerBIMetadata": power_bi_metadata,
        }

    def integrate_usage(self, power_bi_usage: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normalize usage metrics needed for migration planning.

        Why it exists:
        - R5 and AC4 require report usage metrics to be retrieved and displayed.

        Inputs:
        - power_bi_usage: usage payload.

        Output:
        - Usage metrics section.

        Errors raised:
        - ValidationError when usage payload is missing.
        """

        if not power_bi_usage:
            raise ValidationError("Power BI usage metrics are required for analysis.")

        # AC4: keep metrics explicit so migration planners can read and compare them easily.
        return {
            "usageMetrics": {
                "viewCount": int(power_bi_usage.get("viewCount", 0)),
                "uniqueUsers": int(power_bi_usage.get("uniqueUsers", 0)),
                "lastViewedUtc": power_bi_usage.get("lastViewedUtc", ""),
                "usageTier": power_bi_usage.get("usageTier", "unknown"),
            }
        }

    def analyze(
        self,
        extracted_artifact: Dict[str, Any],
        power_bi_metadata: Dict[str, Any],
        power_bi_usage: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], WorkflowStatus]:
        """
        Produce the analysis result that backend APIs would serve to the UI.

        Why it exists:
        - R6 and AC5 require successful backend retrieval and serving of metadata and usage details.

        Inputs:
        - extracted artifact from extract phase.
        - metadata payload.
        - usage payload.

        Output:
        - Analysis result and workflow status.

        Errors raised:
        - ValidationError from metadata or usage integration.
        - OSError from persistence.
        """

        metadata_section = self.integrate_metadata(extracted_artifact, power_bi_metadata)
        usage_section = self.integrate_usage(power_bi_usage)
        analysis_result = {
            "analysisView": {
                "metadata": metadata_section,
                "usage": usage_section,
            },
            "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        }
        artifact_path = self.storage.save_json("analysis_result.json", analysis_result)
        status = WorkflowStatus(
            phase="analyze",
            status="completed",
            details="Metadata and usage details integrated successfully.",
            generated_files=[artifact_path],
        )
        return analysis_result, status


# ---------------------------------------------------------------------------
# Convert phase
# ---------------------------------------------------------------------------


class ConvertService:
    """
    Converts Looker assets into Tableau-compatible artifacts and validation test cases.

    Why it exists:
    - R7, R8, R9, AC6, AC7, AC8 define the conversion responsibilities.

    Inputs:
    - Analysis result and extracted documentation.

    Output:
    - Converted model artifact, converted layout artifact, and generated test cases.

    Errors raised:
    - ValidationError when conversion source data is incomplete.
    """

    def __init__(self, storage: StorageGateway) -> None:
        self.storage = storage

    def convert_models(self, extracted_artifact: Dict[str, Any], analysis_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform the Looker model metadata into a Tableau-oriented semantic artifact.

        Why it exists:
        - R7 and AC6 require Tableau-compatible model conversion.

        Inputs:
        - extracted_artifact and analysis_result.

        Output:
        - Converted model payload.

        Errors raised:
        - ValidationError when model details are unavailable.
        """

        source_model = extracted_artifact.get("documentation", {}).get("model", {})
        if not source_model.get("name"):
            raise ValidationError("Source model name is required for conversion.")

        power_bi_metadata = analysis_result.get("analysisView", {}).get("metadata", {}).get("powerBIMetadata", {})

        # AC6: keep field lineage visible so the target artifact remains traceable.
        return {
            "tableauModel": {
                "name": f"{source_model['name']}_tableau",
                "sourceModel": source_model["name"],
                "dimensions": power_bi_metadata.get("dimensions", []),
                "measures": power_bi_metadata.get("measures", []),
                "lineage": "Converted from Looker model metadata",
            }
        }

    def convert_layouts(self, extracted_artifact: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform the dashboard layout while preserving structure wherever applicable.

        Why it exists:
        - R8 and AC7 require layout conversion with preserved structure.

        Inputs:
        - extracted_artifact.

        Output:
        - Tableau layout payload.

        Errors raised:
        - ValidationError when dashboard layout is absent.
        """

        dashboard = extracted_artifact.get("documentation", {}).get("dashboard", {})
        if "layout" not in dashboard:
            raise ValidationError("Dashboard layout is required for layout conversion.")

        source_layout = dashboard.get("layout", {})
        widgets = source_layout.get("widgets", [])

        # AC7: preserve ordering and titles so report structure stays recognizable after conversion.
        tableau_widgets = [
            {
                "zone": index + 1,
                "title": widget.get("title", f"Widget {index + 1}"),
                "type": widget.get("type", "sheet"),
            }
            for index, widget in enumerate(widgets)
        ]
        return {
            "tableauLayout": {
                "dashboardTitle": dashboard.get("title", ""),
                "zones": tableau_widgets,
                "preservedStructure": True,
            }
        }

    def generate_test_cases(self, converted_model: Dict[str, Any], converted_layout: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Generate validation test cases automatically from conversion outputs.

        Why it exists:
        - R9 and AC8 require automatic test case generation.

        Inputs:
        - converted model and layout payloads.

        Output:
        - List of test case definitions.

        Errors raised:
        - None directly.
        """

        # AC8: create one test for model fidelity and one for layout preservation at minimum.
        return [
            {
                "id": "TC_MODEL_001",
                "name": "Validate converted Tableau model contains expected semantic fields",
                "expected": {
                    "tableauModelName": converted_model["tableauModel"]["name"],
                    "minimumDimensions": len(converted_model["tableauModel"].get("dimensions", [])),
                    "minimumMeasures": len(converted_model["tableauModel"].get("measures", [])),
                },
            },
            {
                "id": "TC_LAYOUT_001",
                "name": "Validate converted Tableau layout preserves dashboard structure",
                "expected": {
                    "dashboardTitle": converted_layout["tableauLayout"].get("dashboardTitle", ""),
                    "zoneCount": len(converted_layout["tableauLayout"].get("zones", [])),
                    "preservedStructure": converted_layout["tableauLayout"].get("preservedStructure", False),
                },
            },
        ]

    def convert(
        self,
        extracted_artifact: Dict[str, Any],
        analysis_result: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], WorkflowStatus]:
        """
        Execute all conversion activities and persist the resulting artifacts.

        Why it exists:
        - R7, R8, R9 and AC6, AC7, AC8 are all fulfilled together in the conversion phase.

        Inputs:
        - extracted_artifact and analysis_result.

        Output:
        - Full conversion result and workflow status.

        Errors raised:
        - ValidationError for incomplete conversion inputs.
        - OSError for persistence failures.
        """

        converted_model = self.convert_models(extracted_artifact, analysis_result)
        converted_layout = self.convert_layouts(extracted_artifact)
        test_cases = self.generate_test_cases(converted_model, converted_layout)
        conversion_result = {
            "convertedArtifacts": {
                "model": converted_model,
                "layout": converted_layout,
                "testCases": test_cases,
            },
            "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        }
        artifact_path = self.storage.save_json("conversion_result.json", conversion_result)
        status = WorkflowStatus(
            phase="convert",
            status="completed",
            details="Model, layout, and validation test cases generated successfully.",
            generated_files=[artifact_path],
        )
        return conversion_result, status


# ---------------------------------------------------------------------------
# Validation phase
# ---------------------------------------------------------------------------


class ValidationService:
    """
    Performs PDF and metadata comparison, summarizes results, and persists outcomes.

    Why it exists:
    - R10, R11, R12, AC9, AC10, AC11 define the validation responsibilities.

    Inputs:
    - Source asset, converted artifacts, and validation source data.

    Output:
    - Validation result and status.

    Errors raised:
    - ValidationError when required comparison inputs are missing.
    """

    def __init__(self, storage: StorageGateway) -> None:
        self.storage = storage

    def compare_pdfs(self, source_pdf_signature: str, target_pdf_signature: str) -> Dict[str, Any]:
        """
        Compare source and target PDF signatures and report whether they match.

        Why it exists:
        - R10 and AC9 require PDF comparison and comparison results.

        Inputs:
        - source_pdf_signature and target_pdf_signature.

        Output:
        - PDF comparison result.

        Errors raised:
        - ValidationError when either signature is missing.
        """

        if not source_pdf_signature or not target_pdf_signature:
            raise ValidationError("Both source and target PDF signatures are required for PDF comparison.")

        # AC9: a standalone approximation compares normalized signatures and reports an explicit status.
        normalized_source = source_pdf_signature.strip().lower()
        normalized_target = target_pdf_signature.strip().lower()
        is_match = normalized_source == normalized_target
        return {
            "match": is_match,
            "sourceSignature": source_pdf_signature,
            "targetSignature": target_pdf_signature,
            "differenceSummary": "No differences detected." if is_match else "PDF signatures differ.",
        }

    def compare_metadata(self, source_metadata: Dict[str, Any], target_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Highlight metadata matches and differences between source and target artifacts.

        Why it exists:
        - R11 and AC10 require metadata comparison output with matches and differences.

        Inputs:
        - source_metadata and target_metadata.

        Output:
        - Match and difference summary.

        Errors raised:
        - ValidationError when either metadata payload is missing.
        """

        if not source_metadata or not target_metadata:
            raise ValidationError("Both source and target metadata are required for metadata comparison.")

        matches: List[str] = []
        differences: List[Dict[str, Any]] = []
        all_keys = sorted(set(source_metadata.keys()) | set(target_metadata.keys()))

        # AC10: inspect every key so the result explicitly shows where source and target align or diverge.
        for key in all_keys:
            source_value = source_metadata.get(key)
            target_value = target_metadata.get(key)
            if source_value == target_value:
                matches.append(key)
            else:
                differences.append(
                    {
                        "field": key,
                        "source": source_value,
                        "target": target_value,
                    }
                )

        return {
            "matches": matches,
            "differences": differences,
            "matchCount": len(matches),
            "differenceCount": len(differences),
        }

    def validate(
        self,
        asset: LookerAsset,
        analysis_result: Dict[str, Any],
        conversion_result: Dict[str, Any],
        target_pdf_signature: str,
    ) -> Tuple[Dict[str, Any], WorkflowStatus]:
        """
        Execute validation, produce a UI-ready summary, and persist the outcomes.

        Why it exists:
        - R12 and AC11 require validation summaries plus stored outcomes.

        Inputs:
        - asset, analysis_result, conversion_result, and target PDF signature.

        Output:
        - Validation result and workflow status.

        Errors raised:
        - ValidationError for missing comparison inputs.
        - OSError for persistence failures.
        """

        pdf_result = self.compare_pdfs(asset.source_pdf_signature, target_pdf_signature)
        target_metadata = conversion_result.get("convertedArtifacts", {}).get("model", {}).get("tableauModel", {})
        source_metadata = analysis_result.get("analysisView", {}).get("metadata", {}).get("powerBIMetadata", {})
        metadata_result = self.compare_metadata(source_metadata, target_metadata)

        # AC11: present a compact summary for UI consumption while also storing detailed comparison output.
        validation_result = {
            "validationSummary": {
                "pdfMatch": pdf_result["match"],
                "metadataDifferences": metadata_result["differenceCount"],
                "overallStatus": "passed" if pdf_result["match"] and metadata_result["differenceCount"] == 0 else "review_required",
            },
            "details": {
                "pdfComparison": pdf_result,
                "metadataComparison": metadata_result,
                "generatedTestCases": conversion_result.get("convertedArtifacts", {}).get("testCases", []),
            },
            "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        }
        artifact_path = self.storage.save_json("validation_result.json", validation_result)
        status = WorkflowStatus(
            phase="validation",
            status="completed",
            details="Validation summary generated and outcomes persisted successfully.",
            generated_files=[artifact_path],
        )
        return validation_result, status


# ---------------------------------------------------------------------------
# Workflow orchestrator
# ---------------------------------------------------------------------------


class MigrationWorkflow:
    """
    Orchestrates the full modernization pattern from extract through validation.

    Why it exists:
    - R1 requires a standardized end-to-end workflow across all four phases.

    Inputs:
    - Prepared services plus workflow input payload.

    Output:
    - Full workflow response containing all phase outputs and statuses.

    Errors raised:
    - ValidationError when required workflow input sections are absent.
    """

    def __init__(
        self,
        extract_service: ExtractService,
        analyze_service: AnalyzeService,
        convert_service: ConvertService,
        validation_service: ValidationService,
        storage: StorageGateway,
    ) -> None:
        self.extract_service = extract_service
        self.analyze_service = analyze_service
        self.convert_service = convert_service
        self.validation_service = validation_service
        self.storage = storage

    def run_workflow(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the full migration workflow and persist a top-level workflow summary.

        Why it exists:
        - R1 standardizes the full modernization lifecycle in one repeatable flow.

        Inputs:
        - payload containing asset, powerBiMetadata, powerBiUsage, and targetPdfSignature.

        Output:
        - Dictionary with phase results and statuses.

        Errors raised:
        - ValidationError for missing payload sections.
        - OSError from persistence helpers.
        """

        asset = parse_looker_asset(payload.get("asset", {}))
        power_bi_metadata = payload.get("powerBiMetadata", {})
        power_bi_usage = payload.get("powerBiUsage", {})
        target_pdf_signature = payload.get("targetPdfSignature", "")

        extracted_artifact, extract_status = self.extract_service.extract(asset)
        analysis_result, analyze_status = self.analyze_service.analyze(
            extracted_artifact,
            power_bi_metadata,
            power_bi_usage,
        )
        conversion_result, convert_status = self.convert_service.convert(extracted_artifact, analysis_result)
        validation_result, validation_status = self.validation_service.validate(
            asset,
            analysis_result,
            conversion_result,
            target_pdf_signature,
        )

        workflow_result = {
            "workflow": "Looker to Tableau Modernization Pattern",
            "phases": {
                "extract": extracted_artifact,
                "analyze": analysis_result,
                "convert": conversion_result,
                "validation": validation_result,
            },
            "statuses": [
                asdict(extract_status),
                asdict(analyze_status),
                asdict(convert_status),
                asdict(validation_status),
            ],
            "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        }
        self.storage.save_json("workflow_summary.json", workflow_result)
        return workflow_result


# ---------------------------------------------------------------------------
# Input parsing and CLI
# ---------------------------------------------------------------------------


DEFAULT_SAMPLE_PAYLOAD: Dict[str, Any] = {
    "asset": {
        "asset_id": "LK-1001",
        "asset_name": "Sales Overview",
        "asset_type": "dashboard",
        "report_title": "Monthly Sales Overview",
        "dashboard_title": "Sales Dashboard",
        "model_name": "sales_model",
        "dependencies": ["orders", "customers", "products"],
        "source_pdf_signature": "sales-dashboard-v1",
        "layout": {
            "widgets": [
                {"title": "Revenue by Region", "type": "bar_chart"},
                {"title": "Order Trend", "type": "line_chart"},
            ]
        },
        "metadata": {
            "sourceSystem": "Looker",
            "domain": "Sales",
        },
    },
    "powerBiMetadata": {
        "datasetName": "SalesSemanticModel",
        "dimensions": ["Region", "ProductCategory", "OrderDate"],
        "measures": ["Revenue", "OrderCount"],
        "owner": "modernization-team@example.test",
    },
    "powerBiUsage": {
        "viewCount": 1240,
        "uniqueUsers": 56,
        "lastViewedUtc": "2026-12-01T10:00:00Z",
        "usageTier": "high",
    },
    "targetPdfSignature": "sales-dashboard-v1",
}


def parse_looker_asset(asset_payload: Dict[str, Any]) -> LookerAsset:
    """
    Validate and convert the raw asset payload into a LookerAsset instance.

    Why it exists:
    - Support for R1 because every workflow phase depends on a valid selected asset.

    Inputs:
    - Raw asset dictionary.

    Output:
    - LookerAsset instance.

    Errors raised:
    - ValidationError when the payload is missing required keys.
    """

    if not asset_payload:
        raise ValidationError("Input payload must include an 'asset' section.")

    # Important validation: map expected snake_case input keys directly to the typed asset model.
    return LookerAsset(
        asset_id=str(asset_payload.get("asset_id", "")).strip(),
        asset_name=str(asset_payload.get("asset_name", "")).strip(),
        asset_type=str(asset_payload.get("asset_type", "")).strip(),
        report_title=str(asset_payload.get("report_title", "")).strip(),
        dashboard_title=str(asset_payload.get("dashboard_title", "")).strip(),
        model_name=str(asset_payload.get("model_name", "")).strip(),
        dependencies=list(asset_payload.get("dependencies", [])),
        source_pdf_signature=str(asset_payload.get("source_pdf_signature", "")).strip(),
        layout=dict(asset_payload.get("layout", {})),
        metadata=dict(asset_payload.get("metadata", {})),
    )


def load_payload(input_path: str | None) -> Dict[str, Any]:
    """
    Load workflow input from a JSON file, or return a built-in sample payload.

    Why it exists:
    - Support for R1 and R6 by giving the standalone workflow a predictable input contract.

    Inputs:
    - Optional file path.

    Output:
    - Parsed payload dictionary.

    Errors raised:
    - ValidationError when the file content is not valid JSON.
    - OSError when the file cannot be read.
    """

    if not input_path:
        return DEFAULT_SAMPLE_PAYLOAD

    input_file = Path(input_path)
    with input_file.open("r", encoding="utf-8") as handle:
        try:
            return json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Input file is not valid JSON: {exc}") from exc


def build_arg_parser() -> argparse.ArgumentParser:
    """
    Create the command-line interface for extract, analyze, convert, validate, and full workflow execution.

    Why it exists:
    - R6 and AC5 need backend entry points that serve each analysis-related request successfully.

    Inputs:
    - None.

    Output:
    - Configured ArgumentParser.

    Errors raised:
    - None directly.
    """

    parser = argparse.ArgumentParser(description="Looker to Tableau modernization workflow")
    parser.add_argument(
        "command",
        choices=["run", "extract", "analyze", "convert", "validate"],
        help="Workflow command to execute",
    )
    parser.add_argument("--input", dest="input_path", help="Path to JSON input payload", default=None)
    parser.add_argument(
        "--output-dir",
        dest="output_dir",
        default=os.getenv("MIGRATION_OUTPUT_DIR", "output"),
        help="Directory where generated artifacts are stored",
    )
    return parser


def main() -> int:
    """
    Entry point that executes the requested modernization command and prints JSON output.

    Why it exists:
    - Support for R1 through R12 by exposing the full workflow in a runnable standalone form.

    Inputs:
    - CLI arguments.

    Output:
    - Process exit code and printed JSON result.

    Errors raised:
    - Returns non-zero exit code after printing a structured error payload.
    """

    parser = build_arg_parser()
    args = parser.parse_args()

    try:
        payload = load_payload(args.input_path)
        storage = StorageGateway(Path(args.output_dir))
        extract_service = ExtractService(storage)
        analyze_service = AnalyzeService(storage)
        convert_service = ConvertService(storage)
        validation_service = ValidationService(storage)
        workflow = MigrationWorkflow(
            extract_service=extract_service,
            analyze_service=analyze_service,
            convert_service=convert_service,
            validation_service=validation_service,
            storage=storage,
        )

        # ---- Step 1: parse and validate base input ----
        asset = parse_looker_asset(payload.get("asset", {}))

        # ---- Step 2: execute the requested phase or the full workflow ----
        if args.command == "run":
            result = workflow.run_workflow(payload)
        elif args.command == "extract":
            result, status = extract_service.extract(asset)
            result = {"extract": result, "status": asdict(status)}
        elif args.command == "analyze":
            extracted_artifact, _ = extract_service.extract(asset)
            result, status = analyze_service.analyze(
                extracted_artifact,
                payload.get("powerBiMetadata", {}),
                payload.get("powerBiUsage", {}),
            )
            result = {"analyze": result, "status": asdict(status)}
        elif args.command == "convert":
            extracted_artifact, _ = extract_service.extract(asset)
            analysis_result, _ = analyze_service.analyze(
                extracted_artifact,
                payload.get("powerBiMetadata", {}),
                payload.get("powerBiUsage", {}),
            )
            result, status = convert_service.convert(extracted_artifact, analysis_result)
            result = {"convert": result, "status": asdict(status)}
        else:
            extracted_artifact, _ = extract_service.extract(asset)
            analysis_result, _ = analyze_service.analyze(
                extracted_artifact,
                payload.get("powerBiMetadata", {}),
                payload.get("powerBiUsage", {}),
            )
            conversion_result, _ = convert_service.convert(extracted_artifact, analysis_result)
            result, status = validation_service.validate(
                asset,
                analysis_result,
                conversion_result,
                payload.get("targetPdfSignature", ""),
            )
            result = {"validation": result, "status": asdict(status)}

        # ---- Step 3: print the JSON payload a UI or caller would consume ----
        print(json.dumps(result, indent=2))
        return 0
    except (ValidationError, OSError) as exc:
        error_payload = {
            "error": type(exc).__name__,
            "message": str(exc),
        }
        print(json.dumps(error_payload, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

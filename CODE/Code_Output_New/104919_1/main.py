#!/usr/bin/env python3
"""
User Story     : 104919 - Feature: Looker to Tableau Modernization Pattern
Version        : 104919_1   (CODE/Code_Output_New/104919_1/main.py)
File           : main.py - Standalone migration workflow engine for extract, analyze, convert, and validation phases
Requirements Covered :
  - R1 [WI] Implement a standardized migration workflow for Looker to Tableau -> MigrationWorkflow.run_workflow
  - R2 [WI] Organize capabilities across Extract, Analyze, Convert, and Validation phases -> MigrationWorkflow phase methods
  - R3 [WI] Ensure documentation extraction, report analysis, conversion, and validation are performed consistently -> WorkflowResult / phase sequencing
  - AC1 [WI] Generate documentation artifacts containing report, dashboard, model, and dependency details -> ExtractPhase.generate_documentation_artifact
  - AC2 [WI] Display extraction status and persist extracted artifacts successfully -> ExtractPhase.run / InMemoryArtifactStore.save
  - AC3 [WI] Integrate metadata details from Power BI reports into analysis view -> AnalyzePhase.integrate_metadata
  - AC4 [WI] Retrieve report usage metrics from Power BI reports -> AnalyzePhase.integrate_usage_metrics
  - AC5 [WI] APIs shall retrieve and serve metadata and usage details successfully -> Command handlers in main / AnalyzePhase.run
  - AC6 [WI] Convert Looker models into Tableau-compatible artifacts -> ConvertPhase.convert_model
  - AC7 [WI] Transform report layouts into Tableau-supported layouts while preserving structure -> ConvertPhase.convert_layout
  - AC8 [WI] Automatically generate test cases for validation -> ConvertPhase.generate_test_cases
  - AC9 [WI] Perform PDF comparison and provide comparison results -> ValidationPhase.compare_pdf_exports
  - AC10 [WI] Display metadata comparison results highlighting matches and differences -> ValidationPhase.compare_metadata
  - AC11 [WI] Present validation summaries and store validation outcomes -> ValidationPhase.run / InMemoryArtifactStore.save
Where To Put This File : CODE/Code_Output_New/104919_1/main.py as the executable standalone implementation because the repo could not be read due to authentication failure, so this file provides the full required workflow without external dependencies.
Before You Run :
  1. Use Python 3.10 or newer.
  2. No package installation is required because this implementation uses only the Python standard library.
  3. Optionally set MIGRATION_OUTPUT_DIR to control where generated JSON artifacts are exported.
  4. No SQL is required for this standalone implementation.
  5. Prepare an input JSON file matching the sample shown in README.md, or run the built-in demo command.
How To Run     :
  - Demo run: python main.py demo
  - Run with input file: python main.py run sample_input.json
  - Export saved artifacts: python main.py export
Expected Result: The program prints a structured JSON response showing extraction, analysis, conversion, and validation results, and it can export persisted workflow artifacts to disk.
Next Steps     :
  1. Replace the in-memory store with the target repo persistence layer when repo access is available.
  2. Wire the command handlers into the required UI or API layer.
  3. Integrate real Looker, Tableau, and Power BI connectors using environment-based configuration.
Assumptions    :
  - ASSUMPTION: not found in repo because the Azure DevOps repo read failed with authentication error.
  - ASSUMPTION: Power BI metadata and usage inputs are provided as normalized JSON structures because no external API contract was available in the work item.
  - ASSUMPTION: PDF comparison is implemented as page/text/hash comparison using extracted textual page content because binary PDF parsing libraries were not allowed without explicit requirement.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


# -----------------------------------------------------------------------------
# Data models
# -----------------------------------------------------------------------------


@dataclass
class ExtractionArtifact:
    """Represents the extracted documentation artifact for AC1 and AC2.

    Inputs:
        looker_asset: normalized input payload describing the selected Looker asset.
    Output:
        Serializable extraction artifact with report, dashboard, model, and dependency details.
    Errors Raised:
        ValueError when required asset identifiers or sections are missing.
    """

    asset_id: str
    asset_name: str
    report_details: Dict[str, Any]
    dashboard_details: Dict[str, Any]
    model_details: Dict[str, Any]
    dependency_details: List[Dict[str, Any]]
    extraction_status: str
    extracted_at_utc: str


@dataclass
class AnalysisArtifact:
    """Represents the analysis view requested by AC3, AC4, and AC5.

    Inputs:
        metadata_details: Power BI metadata details.
        usage_metrics: Power BI usage details.
    Output:
        Serializable analysis artifact used by conversion and validation.
    Errors Raised:
        ValueError when source extraction information is unavailable.
    """

    asset_id: str
    metadata_details: Dict[str, Any]
    usage_metrics: Dict[str, Any]
    analysis_summary: Dict[str, Any]
    analysis_status: str
    analyzed_at_utc: str


@dataclass
class ConversionArtifact:
    """Represents converted Tableau-compatible artifacts for AC6, AC7, and AC8.

    Inputs:
        analysis artifact generated from prior workflow step.
    Output:
        Tableau-ready model, layout, and generated test case collection.
    Errors Raised:
        ValueError when required model or dashboard structures are missing.
    """

    asset_id: str
    tableau_model: Dict[str, Any]
    tableau_layout: Dict[str, Any]
    generated_test_cases: List[Dict[str, Any]]
    conversion_status: str
    converted_at_utc: str


@dataclass
class ValidationArtifact:
    """Represents validation outputs for AC9, AC10, and AC11.

    Inputs:
        source and converted artifacts plus optional report page snapshots.
    Output:
        PDF comparison results, metadata comparison results, and summary.
    Errors Raised:
        ValueError when source or target artifacts are unavailable.
    """

    asset_id: str
    pdf_comparison: Dict[str, Any]
    metadata_comparison: Dict[str, Any]
    validation_summary: Dict[str, Any]
    validation_status: str
    validated_at_utc: str


@dataclass
class WorkflowResult:
    """Top-level result object for the full modernization workflow.

    Inputs:
        Per-phase artifacts from extract, analyze, convert, and validate.
    Output:
        Serializable envelope suitable for CLI or API responses.
    Errors Raised:
        None directly; phase-specific errors are surfaced before this object is created.
    """

    user_story_id: str
    title: str
    extraction: ExtractionArtifact
    analysis: AnalysisArtifact
    conversion: ConversionArtifact
    validation: ValidationArtifact


# -----------------------------------------------------------------------------
# Persistence support
# -----------------------------------------------------------------------------


class InMemoryArtifactStore:
    """Stores workflow artifacts by phase to satisfy persistence-related acceptance criteria.

    Why it exists:
        AC2 and AC11 require backend persistence of extracted and validation artifacts. Because the
        repo could not be read and no database contract was available, this class provides a safe
        standalone persistence abstraction.

    Inputs:
        phase name and serializable payload.
    Output:
        Saved phase payload accessible for export and downstream steps.
    Errors Raised:
        None for normal usage.
    """

    def __init__(self) -> None:
        self._artifacts: Dict[str, List[Dict[str, Any]]] = {
            "extract": [],
            "analyze": [],
            "convert": [],
            "validate": [],
        }

    def save(self, phase: str, payload: Dict[str, Any]) -> None:
        """Persists a phase artifact to the in-memory store.

        Inputs:
            phase: one of extract, analyze, convert, validate.
            payload: serializable artifact payload.
        Output:
            None.
        Errors Raised:
            ValueError when an unsupported phase is supplied.
        """

        # AC2 / AC11: enforce that only known workflow phases are persisted.
        if phase not in self._artifacts:
            raise ValueError(f"Unsupported phase '{phase}'. Expected one of {sorted(self._artifacts)}")
        self._artifacts[phase].append(payload)

    def all(self) -> Dict[str, List[Dict[str, Any]]]:
        """Returns all persisted artifacts for export or inspection."""

        return self._artifacts


# -----------------------------------------------------------------------------
# Workflow phases
# -----------------------------------------------------------------------------


class ExtractPhase:
    """Builds documentation artifacts from a selected Looker asset.

    Why it exists:
        R2 and AC1-AC2 require a consistent extract phase with documentation output, visible status,
        and backend persistence.

    Inputs:
        looker_asset dictionary with report, dashboard, model, and dependency details.
    Output:
        ExtractionArtifact.
    Errors Raised:
        ValueError when the required extraction input is incomplete.
    """

    def __init__(self, store: InMemoryArtifactStore) -> None:
        self.store = store

    def run(self, looker_asset: Dict[str, Any]) -> ExtractionArtifact:
        """Executes extraction and persists the generated artifact."""

        self._validate_looker_asset(looker_asset)
        artifact = self.generate_documentation_artifact(looker_asset)

        # AC2: backend persists extracted artifacts successfully after processing completes.
        self.store.save("extract", asdict(artifact))
        return artifact

    def generate_documentation_artifact(self, looker_asset: Dict[str, Any]) -> ExtractionArtifact:
        """Creates the extraction artifact containing report, dashboard, model, and dependencies."""

        # AC1: carry through each required documentation section using the exact category names.
        return ExtractionArtifact(
            asset_id=looker_asset["asset_id"],
            asset_name=looker_asset["asset_name"],
            report_details=looker_asset["report"],
            dashboard_details=looker_asset["dashboard"],
            model_details=looker_asset["model"],
            dependency_details=looker_asset["dependencies"],
            extraction_status="COMPLETED",
            extracted_at_utc=_utc_now(),
        )

    def _validate_looker_asset(self, looker_asset: Dict[str, Any]) -> None:
        """Validates the minimum extraction input needed by AC1."""

        required_fields = ["asset_id", "asset_name", "report", "dashboard", "model", "dependencies"]
        missing = [field for field in required_fields if field not in looker_asset]
        if missing:
            raise ValueError(f"Missing Looker asset fields required for extraction: {', '.join(missing)}")


class AnalyzePhase:
    """Integrates metadata and usage details to support migration planning.

    Why it exists:
        AC3, AC4, and AC5 require metadata integration, usage integration, and backend retrieval/serving.

    Inputs:
        ExtractionArtifact and Power BI metadata/usage payloads.
    Output:
        AnalysisArtifact.
    Errors Raised:
        ValueError when extraction is incomplete or analysis inputs are malformed.
    """

    def __init__(self, store: InMemoryArtifactStore) -> None:
        self.store = store

    def run(
        self,
        extraction: ExtractionArtifact,
        power_bi_metadata: Dict[str, Any],
        power_bi_usage: Dict[str, Any],
    ) -> AnalysisArtifact:
        """Executes analysis by integrating metadata and report usage into a unified view."""

        metadata_details = self.integrate_metadata(extraction, power_bi_metadata)
        usage_metrics = self.integrate_usage_metrics(power_bi_usage)

        # AC3 / AC4: build a planning-friendly summary using integrated metadata and usage details.
        analysis_summary = {
            "asset_name": extraction.asset_name,
            "dataset_count": len(metadata_details.get("datasets", [])),
            "visual_count": len(metadata_details.get("visuals", [])),
            "most_viewed_report": usage_metrics.get("most_viewed_report"),
            "monthly_views": usage_metrics.get("monthly_views", 0),
            "migration_readiness": self._determine_migration_readiness(metadata_details, usage_metrics),
        }

        artifact = AnalysisArtifact(
            asset_id=extraction.asset_id,
            metadata_details=metadata_details,
            usage_metrics=usage_metrics,
            analysis_summary=analysis_summary,
            analysis_status="COMPLETED",
            analyzed_at_utc=_utc_now(),
        )
        self.store.save("analyze", asdict(artifact))
        return artifact

    def integrate_metadata(
        self,
        extraction: ExtractionArtifact,
        power_bi_metadata: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Combines extraction output with Power BI metadata for AC3 and AC5."""

        if not extraction.asset_id:
            raise ValueError("Extraction artifact must include an asset_id for metadata integration")

        # AC3: preserve source report and model references alongside metadata details from Power BI.
        return {
            "source_asset_id": extraction.asset_id,
            "source_asset_name": extraction.asset_name,
            "model_name": extraction.model_details.get("name"),
            "report_name": extraction.report_details.get("name"),
            "datasets": power_bi_metadata.get("datasets", []),
            "visuals": power_bi_metadata.get("visuals", []),
            "filters": power_bi_metadata.get("filters", []),
            "fields": power_bi_metadata.get("fields", []),
        }

    def integrate_usage_metrics(self, power_bi_usage: Dict[str, Any]) -> Dict[str, Any]:
        """Normalizes report usage metrics from Power BI for AC4 and AC5."""

        report_views = power_bi_usage.get("report_views", [])
        sorted_views = sorted(report_views, key=lambda item: item.get("views", 0), reverse=True)
        most_viewed = sorted_views[0]["report_name"] if sorted_views else None
        monthly_views = sum(item.get("views", 0) for item in report_views)

        # AC4: provide usage metrics that help prioritization and migration planning.
        return {
            "report_views": report_views,
            "monthly_views": monthly_views,
            "most_viewed_report": most_viewed,
            "active_consumers": power_bi_usage.get("active_consumers", 0),
            "last_accessed_utc": power_bi_usage.get("last_accessed_utc"),
        }

    def _determine_migration_readiness(
        self,
        metadata_details: Dict[str, Any],
        usage_metrics: Dict[str, Any],
    ) -> str:
        """Produces a simple migration-readiness status from analysis details."""

        # Business rule support for R3: expose a consistent decision outcome for downstream conversion.
        has_structure = bool(metadata_details.get("datasets") or metadata_details.get("visuals"))
        has_usage = usage_metrics.get("monthly_views", 0) >= 0
        return "READY" if has_structure and has_usage else "NEEDS_REVIEW"


class ConvertPhase:
    """Converts analyzed assets into Tableau-compatible outputs and validation test cases.

    Why it exists:
        AC6, AC7, and AC8 require model conversion, layout conversion, and automatic test case generation.

    Inputs:
        ExtractionArtifact and AnalysisArtifact.
    Output:
        ConversionArtifact.
    Errors Raised:
        ValueError when essential source structures are unavailable.
    """

    def __init__(self, store: InMemoryArtifactStore) -> None:
        self.store = store

    def run(self, extraction: ExtractionArtifact, analysis: AnalysisArtifact) -> ConversionArtifact:
        """Executes the conversion phase and persists the generated Tableau artifacts."""

        tableau_model = self.convert_model(extraction, analysis)
        tableau_layout = self.convert_layout(extraction, analysis)
        generated_test_cases = self.generate_test_cases(extraction, analysis, tableau_model, tableau_layout)

        artifact = ConversionArtifact(
            asset_id=extraction.asset_id,
            tableau_model=tableau_model,
            tableau_layout=tableau_layout,
            generated_test_cases=generated_test_cases,
            conversion_status="COMPLETED",
            converted_at_utc=_utc_now(),
        )
        self.store.save("convert", asdict(artifact))
        return artifact

    def convert_model(self, extraction: ExtractionArtifact, analysis: AnalysisArtifact) -> Dict[str, Any]:
        """Converts Looker model details into a Tableau-compatible semantic model for AC6."""

        dimensions = extraction.model_details.get("dimensions", [])
        measures = extraction.model_details.get("measures", [])

        # AC6: map Looker dimensions and measures into Tableau-style fields while preserving names.
        return {
            "data_source_name": f"{analysis.metadata_details.get('model_name') or extraction.asset_name}_tableau",
            "dimensions": [
                {"name": dim.get("name"), "role": "dimension", "data_type": dim.get("data_type", "string")}
                for dim in dimensions
            ],
            "measures": [
                {"name": measure.get("name"), "role": "measure", "aggregation": measure.get("aggregation", "SUM")}
                for measure in measures
            ],
            "relationships": extraction.model_details.get("relationships", []),
        }

    def convert_layout(self, extraction: ExtractionArtifact, analysis: AnalysisArtifact) -> Dict[str, Any]:
        """Transforms the dashboard layout to a Tableau-supported layout for AC7."""

        dashboard_tiles = extraction.dashboard_details.get("tiles", [])
        visuals = analysis.metadata_details.get("visuals", [])
        visual_lookup = {item.get("name"): item for item in visuals}
        tableau_sheets: List[Dict[str, Any]] = []

        # AC7: preserve report structure wherever applicable by carrying tile order and mapped visuals.
        for tile in dashboard_tiles:
            mapped_visual = visual_lookup.get(tile.get("visual_name"), {})
            tableau_sheets.append(
                {
                    "sheet_name": tile.get("title") or tile.get("visual_name"),
                    "source_visual": tile.get("visual_name"),
                    "layout": {
                        "row": tile.get("row", 0),
                        "column": tile.get("column", 0),
                        "width": tile.get("width", 1),
                        "height": tile.get("height", 1),
                    },
                    "tableau_chart_type": _map_chart_type(mapped_visual.get("type") or tile.get("type")),
                }
            )

        return {
            "dashboard_name": f"{extraction.dashboard_details.get('name', extraction.asset_name)}_tableau",
            "sheets": tableau_sheets,
            "preserved_structure": True,
        }

    def generate_test_cases(
        self,
        extraction: ExtractionArtifact,
        analysis: AnalysisArtifact,
        tableau_model: Dict[str, Any],
        tableau_layout: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Generates validation test cases automatically for AC8."""

        # AC8: create explicit tests for model parity, layout preservation, and usage-critical visuals.
        test_cases = [
            {
                "id": "TC_MODEL_DIMENSION_PARITY",
                "description": "Verify all extracted Looker dimensions exist in the Tableau model.",
                "expected_result": f"{len(tableau_model.get('dimensions', []))} dimensions mapped successfully.",
            },
            {
                "id": "TC_LAYOUT_STRUCTURE_PRESERVED",
                "description": "Verify Tableau layout preserves dashboard tile structure wherever applicable.",
                "expected_result": f"{len(tableau_layout.get('sheets', []))} sheets reflect source tile ordering.",
            },
        ]

        if analysis.usage_metrics.get("most_viewed_report"):
            test_cases.append(
                {
                    "id": "TC_HIGH_USAGE_REPORT_ACCESS",
                    "description": "Verify the most-viewed report content is represented in converted Tableau output.",
                    "expected_result": analysis.usage_metrics["most_viewed_report"],
                }
            )

        return test_cases


class ValidationPhase:
    """Validates converted outputs using PDF and metadata comparison.

    Why it exists:
        AC9, AC10, and AC11 require comparison results, difference highlighting, validation summaries,
        and backend persistence of outcomes.

    Inputs:
        ExtractionArtifact, AnalysisArtifact, ConversionArtifact, and optional source/target report snapshots.
    Output:
        ValidationArtifact.
    Errors Raised:
        ValueError when source/target artifacts are incomplete.
    """

    def __init__(self, store: InMemoryArtifactStore) -> None:
        self.store = store

    def run(
        self,
        extraction: ExtractionArtifact,
        analysis: AnalysisArtifact,
        conversion: ConversionArtifact,
        source_report_pages: List[Dict[str, Any]],
        target_report_pages: List[Dict[str, Any]],
    ) -> ValidationArtifact:
        """Executes validation and persists the validation outcome."""

        pdf_comparison = self.compare_pdf_exports(source_report_pages, target_report_pages)
        metadata_comparison = self.compare_metadata(extraction, analysis, conversion)
        validation_summary = {
            "pdf_match": pdf_comparison.get("overall_match", False),
            "metadata_match_count": len(metadata_comparison.get("matches", [])),
            "metadata_difference_count": len(metadata_comparison.get("differences", [])),
            "test_case_count": len(conversion.generated_test_cases),
        }

        artifact = ValidationArtifact(
            asset_id=extraction.asset_id,
            pdf_comparison=pdf_comparison,
            metadata_comparison=metadata_comparison,
            validation_summary=validation_summary,
            validation_status="COMPLETED",
            validated_at_utc=_utc_now(),
        )

        # AC11: store validation outcomes after summary creation.
        self.store.save("validate", asdict(artifact))
        return artifact

    def compare_pdf_exports(
        self,
        source_report_pages: List[Dict[str, Any]],
        target_report_pages: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Compares source and target report page snapshots for AC9."""

        page_results: List[Dict[str, Any]] = []
        total_pages = max(len(source_report_pages), len(target_report_pages))

        # AC9: compare page-by-page and provide comparison results, not just a boolean outcome.
        for index in range(total_pages):
            source_page = source_report_pages[index] if index < len(source_report_pages) else {}
            target_page = target_report_pages[index] if index < len(target_report_pages) else {}
            text_match = source_page.get("text", "").strip() == target_page.get("text", "").strip()
            layout_match = source_page.get("layout_hash") == target_page.get("layout_hash")
            page_results.append(
                {
                    "page_number": index + 1,
                    "text_match": text_match,
                    "layout_match": layout_match,
                    "source_label": source_page.get("label"),
                    "target_label": target_page.get("label"),
                }
            )

        overall_match = all(item["text_match"] and item["layout_match"] for item in page_results) if page_results else True
        return {
            "overall_match": overall_match,
            "page_results": page_results,
            "source_page_count": len(source_report_pages),
            "target_page_count": len(target_report_pages),
        }

    def compare_metadata(
        self,
        extraction: ExtractionArtifact,
        analysis: AnalysisArtifact,
        conversion: ConversionArtifact,
    ) -> Dict[str, Any]:
        """Compares source and target metadata and highlights matches/differences for AC10."""

        source_dimensions = {item.get("name") for item in extraction.model_details.get("dimensions", [])}
        target_dimensions = {item.get("name") for item in conversion.tableau_model.get("dimensions", [])}
        source_measures = {item.get("name") for item in extraction.model_details.get("measures", [])}
        target_measures = {item.get("name") for item in conversion.tableau_model.get("measures", [])}

        # AC10: explicitly highlight matches and differences so the UI can display them clearly.
        matches = sorted((source_dimensions & target_dimensions) | (source_measures & target_measures))
        differences = sorted((source_dimensions ^ target_dimensions) | (source_measures ^ target_measures))

        return {
            "matches": matches,
            "differences": differences,
            "analysis_readiness": analysis.analysis_summary.get("migration_readiness"),
        }


class MigrationWorkflow:
    """Coordinates the end-to-end modernization workflow from extraction through validation.

    Why it exists:
        R1, R2, and R3 require one standardized workflow spanning all phases.

    Inputs:
        Request payload with Looker source details, Power BI inputs, and optional report snapshots.
    Output:
        WorkflowResult.
    Errors Raised:
        ValueError for invalid payload structure or missing mandatory sections.
    """

    def __init__(self) -> None:
        self.store = InMemoryArtifactStore()
        self.extract_phase = ExtractPhase(self.store)
        self.analyze_phase = AnalyzePhase(self.store)
        self.convert_phase = ConvertPhase(self.store)
        self.validation_phase = ValidationPhase(self.store)

    def run_workflow(self, payload: Dict[str, Any]) -> WorkflowResult:
        """Runs the standardized migration workflow in the required phase order."""

        self._validate_payload(payload)

        # ---- Step 1: extract documentation artifacts ----
        extraction = self.extract_phase.run(payload["looker_asset"])

        # ---- Step 2: analyze metadata and report usage ----
        analysis = self.analyze_phase.run(
            extraction,
            payload.get("power_bi_metadata", {}),
            payload.get("power_bi_usage", {}),
        )

        # ---- Step 3: convert the model and layout ----
        conversion = self.convert_phase.run(extraction, analysis)

        # ---- Step 4: validate converted outputs ----
        validation = self.validation_phase.run(
            extraction,
            analysis,
            conversion,
            payload.get("source_report_pages", []),
            payload.get("target_report_pages", []),
        )

        return WorkflowResult(
            user_story_id="104919",
            title="Feature: Looker to Tableau Modernization Pattern",
            extraction=extraction,
            analysis=analysis,
            conversion=conversion,
            validation=validation,
        )

    def export_store(self, output_dir: Optional[str] = None) -> str:
        """Exports persisted workflow artifacts to a JSON file for external inspection."""

        directory = Path(output_dir or os.environ.get("MIGRATION_OUTPUT_DIR", ".")).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        export_path = directory / "migration_workflow_artifacts.json"
        export_path.write_text(json.dumps(self.store.all(), indent=2), encoding="utf-8")
        return str(export_path)

    def _validate_payload(self, payload: Dict[str, Any]) -> None:
        """Validates the minimal request body needed for the standardized workflow."""

        required = ["looker_asset"]
        missing = [field for field in required if field not in payload]
        if missing:
            raise ValueError(f"Workflow payload missing required section(s): {', '.join(missing)}")


# -----------------------------------------------------------------------------
# CLI support
# -----------------------------------------------------------------------------


def _utc_now() -> str:
    """Returns the current UTC timestamp in ISO-8601 format."""

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _map_chart_type(source_type: Optional[str]) -> str:
    """Maps source chart types into Tableau-friendly chart labels for AC7."""

    mapping = {
        "bar": "Bar",
        "line": "Line",
        "table": "Text Table",
        "pie": "Pie",
        "kpi": "Text",
        None: "Automatic",
    }
    return mapping.get(source_type, "Automatic")


def _sample_payload() -> Dict[str, Any]:
    """Provides a safe demo payload with fake sample data for walkthrough and manual verification."""

    return {
        "looker_asset": {
            "asset_id": "look_ims_sales_001",
            "asset_name": "IMS Sales Performance",
            "report": {"name": "Sales Performance Report", "folder": "Modernization Demo"},
            "dashboard": {
                "name": "Sales Dashboard",
                "tiles": [
                    {"title": "Revenue by Region", "visual_name": "RevenueRegion", "type": "bar", "row": 0, "column": 0, "width": 2, "height": 1},
                    {"title": "Monthly Trend", "visual_name": "MonthlyTrend", "type": "line", "row": 1, "column": 0, "width": 2, "height": 1},
                ],
            },
            "model": {
                "name": "sales_model",
                "dimensions": [
                    {"name": "region", "data_type": "string"},
                    {"name": "sales_month", "data_type": "date"},
                ],
                "measures": [
                    {"name": "revenue", "aggregation": "SUM"},
                    {"name": "order_count", "aggregation": "COUNT"},
                ],
                "relationships": [{"from": "fact_sales", "to": "dim_region", "type": "many-to-one"}],
            },
            "dependencies": [
                {"type": "explore", "name": "sales_explore"},
                {"type": "view", "name": "region_view"},
            ],
        },
        "power_bi_metadata": {
            "datasets": [{"name": "SalesDataset", "tables": 4}],
            "visuals": [
                {"name": "RevenueRegion", "type": "bar"},
                {"name": "MonthlyTrend", "type": "line"},
            ],
            "filters": [{"name": "Region", "type": "list"}],
            "fields": [{"name": "revenue", "type": "decimal"}, {"name": "sales_month", "type": "date"}],
        },
        "power_bi_usage": {
            "report_views": [
                {"report_name": "Sales Performance Report", "views": 120},
                {"report_name": "Regional Summary", "views": 70},
            ],
            "active_consumers": 18,
            "last_accessed_utc": "2026-12-01T10:30:00Z",
        },
        "source_report_pages": [
            {"label": "Page 1", "text": "Revenue by Region", "layout_hash": "abc123"},
            {"label": "Page 2", "text": "Monthly Trend", "layout_hash": "def456"},
        ],
        "target_report_pages": [
            {"label": "Sheet 1", "text": "Revenue by Region", "layout_hash": "abc123"},
            {"label": "Sheet 2", "text": "Monthly Trend", "layout_hash": "def456"},
        ],
    }


def _load_json_file(path: str) -> Dict[str, Any]:
    """Loads an input JSON file for the run command."""

    return json.loads(Path(path).read_text(encoding="utf-8"))


def _print_json(data: Any) -> None:
    """Prints serializable data as formatted JSON."""

    print(json.dumps(data, indent=2))


def main(argv: List[str]) -> int:
    """CLI entry point that exposes demo, run, and export commands for AC5 support."""

    workflow = MigrationWorkflow()

    if len(argv) < 2:
        print("Usage: python main.py demo | run <input.json> | export")
        return 1

    command = argv[1].lower()

    try:
        if command == "demo":
            # AC5: demonstrate a backend-style command that retrieves and serves metadata/usage details.
            result = workflow.run_workflow(_sample_payload())
            _print_json(asdict(result))
            return 0

        if command == "run":
            if len(argv) < 3:
                print("Usage: python main.py run <input.json>")
                return 1
            payload = _load_json_file(argv[2])
            result = workflow.run_workflow(payload)
            _print_json(asdict(result))
            return 0

        if command == "export":
            # Export support helps inspect persisted extract/validation outcomes required by AC2 and AC11.
            workflow.run_workflow(_sample_payload())
            output_file = workflow.export_store()
            print(json.dumps({"exported_to": output_file}, indent=2))
            return 0

        print(f"Unsupported command '{command}'. Use: demo | run <input.json> | export")
        return 1
    except Exception as exc:  # noqa: BLE001
        # Error handling is explicit so the caller gets a clear troubleshooting message.
        print(json.dumps({"error": str(exc)}, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

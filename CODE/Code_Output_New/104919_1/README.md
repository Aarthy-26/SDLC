# 104919 - Feature: Looker to Tableau Modernization Pattern

## What This Code Does
This folder contains a standalone Python implementation of a standardized Looker to Tableau migration workflow. It covers the four required phases from the work item: Extract, Analyze, Convert, and Validation. The code accepts a normalized input payload, generates documentation artifacts, integrates Power BI metadata and usage details, converts Looker model and dashboard structures into Tableau-compatible outputs, creates validation test cases, and produces validation results including PDF-style page comparison and metadata comparison.

## How It Works
1. `MigrationWorkflow.run_workflow` starts the full modernization flow in the required phase order.
2. `ExtractPhase.run` validates the selected Looker asset and generates documentation artifacts for report, dashboard, model, and dependencies.
3. `AnalyzePhase.run` integrates Power BI metadata and report usage details into an analysis view and summary.
4. `ConvertPhase.run` converts the Looker model into a Tableau-style semantic model, transforms dashboard tiles into Tableau sheets, and generates validation test cases.
5. `ValidationPhase.run` compares source and target report page snapshots, compares source and target metadata, builds a validation summary, and stores the outcome.
6. `InMemoryArtifactStore` persists workflow artifacts in memory so extraction and validation persistence requirements are represented in the standalone solution.
7. `main` exposes CLI commands to run a demo, execute the workflow with an input JSON file, or export saved artifacts.

## Files In This Folder
```text
104919_1/
├── main.py     # START HERE - standalone executable workflow implementation for extract, analyze, convert, validate
└── README.md   # Documentation, setup, usage, requirement mapping, assumptions, and placement guidance
```

## Requirement Summary
- R1 [WI] Implement a standardized migration workflow for Looker to Tableau.
  - `main.py -> MigrationWorkflow -> run_workflow`
- R2 [WI] Organize capabilities across Extract, Analyze, Convert, and Validation phases.
  - `main.py -> ExtractPhase/AnalyzePhase/ConvertPhase/ValidationPhase`
- R3 [WI] Ensure extraction, analysis, conversion, and validation are performed consistently and efficiently.
  - `main.py -> WorkflowResult / phase sequencing / InMemoryArtifactStore`
- AC1 [WI] Generate documentation artifacts containing report, dashboard, model, and dependency details.
  - `main.py -> ExtractPhase -> generate_documentation_artifact`
- AC2 [WI] Display extraction status and persist extracted artifacts successfully.
  - `main.py -> ExtractPhase -> run`
  - `main.py -> InMemoryArtifactStore -> save`
- AC3 [WI] Integrate metadata details from Power BI reports and display them in the analysis view.
  - `main.py -> AnalyzePhase -> integrate_metadata`
- AC4 [WI] Retrieve report usage metrics from Power BI reports to support migration planning.
  - `main.py -> AnalyzePhase -> integrate_usage_metrics`
- AC5 [WI] Backend APIs shall retrieve and serve metadata and usage details successfully.
  - `main.py -> AnalyzePhase -> run`
  - `main.py -> main`
- AC6 [WI] Convert Looker models into Tableau-compatible artifacts.
  - `main.py -> ConvertPhase -> convert_model`
- AC7 [WI] Transform report layouts into Tableau-supported layouts while preserving report structure wherever applicable.
  - `main.py -> ConvertPhase -> convert_layout`
- AC8 [WI] Automatically generate test cases for validation purposes.
  - `main.py -> ConvertPhase -> generate_test_cases`
- AC9 [WI] Perform PDF comparison and provide comparison results.
  - `main.py -> ValidationPhase -> compare_pdf_exports`
- AC10 [WI] Display metadata comparison results highlighting matches and differences.
  - `main.py -> ValidationPhase -> compare_metadata`
- AC11 [WI] Present validation summaries and store validation outcomes.
  - `main.py -> ValidationPhase -> run`
  - `main.py -> InMemoryArtifactStore -> save`

## Setup
1. Install Python 3.10 or newer.
2. No dependency installation is required; this code uses only the Python standard library.
3. Optional: set `MIGRATION_OUTPUT_DIR` if you want the `export` command to write artifacts to a specific folder.
4. No SQL or database setup is required in this standalone version.
5. If you want to run with your own input, create a JSON file matching the structure shown below.

## How To Use / Run
Run these commands from inside the `104919_1` folder.

1. Demo execution with built-in sample data:
   ```bash
   python main.py demo
   ```
2. Run with your own input JSON file:
   ```bash
   python main.py run sample_input.json
   ```
3. Export persisted workflow artifacts after a sample run:
   ```bash
   python main.py export
   ```

Expected result:
- The `demo` and `run` commands print a formatted JSON response with extraction, analysis, conversion, and validation outputs.
- The `export` command prints the path of the generated `migration_workflow_artifacts.json` file.

## Inputs And Outputs
### Input JSON shape
```json
{
  "looker_asset": {
    "asset_id": "look_ims_sales_001",
    "asset_name": "IMS Sales Performance",
    "report": {"name": "Sales Performance Report", "folder": "Modernization Demo"},
    "dashboard": {
      "name": "Sales Dashboard",
      "tiles": [
        {"title": "Revenue by Region", "visual_name": "RevenueRegion", "type": "bar", "row": 0, "column": 0, "width": 2, "height": 1}
      ]
    },
    "model": {
      "name": "sales_model",
      "dimensions": [{"name": "region", "data_type": "string"}],
      "measures": [{"name": "revenue", "aggregation": "SUM"}],
      "relationships": [{"from": "fact_sales", "to": "dim_region", "type": "many-to-one"}]
    },
    "dependencies": [{"type": "explore", "name": "sales_explore"}]
  },
  "power_bi_metadata": {
    "datasets": [{"name": "SalesDataset", "tables": 4}],
    "visuals": [{"name": "RevenueRegion", "type": "bar"}],
    "filters": [{"name": "Region", "type": "list"}],
    "fields": [{"name": "revenue", "type": "decimal"}]
  },
  "power_bi_usage": {
    "report_views": [{"report_name": "Sales Performance Report", "views": 120}],
    "active_consumers": 18,
    "last_accessed_utc": "2026-12-01T10:30:00Z"
  },
  "source_report_pages": [
    {"label": "Page 1", "text": "Revenue by Region", "layout_hash": "abc123"}
  ],
  "target_report_pages": [
    {"label": "Sheet 1", "text": "Revenue by Region", "layout_hash": "abc123"}
  ]
}
```

### Output
The workflow returns JSON with these top-level sections:
- `extraction`
- `analysis`
- `conversion`
- `validation`

## Configuration
- `MIGRATION_OUTPUT_DIR`: Optional environment variable used by the `export` command. If not set, the export file is written to the current directory.

## Errors And Troubleshooting
- `Workflow payload missing required section(s)`
  - Cause: the input JSON does not contain `looker_asset`.
  - Fix: add the required section and rerun.
- `Missing Looker asset fields required for extraction`
  - Cause: one or more required extraction fields are absent.
  - Fix: provide `asset_id`, `asset_name`, `report`, `dashboard`, `model`, and `dependencies`.
- `Unsupported command`
  - Cause: the CLI command is not `demo`, `run`, or `export`.
  - Fix: use one of the supported commands shown above.

## Where To Place Each File
| File | Target path in repo/project | NEW / MODIFIED |
| --- | --- | --- |
| `main.py` | Standalone executable under `CODE/Code_Output_New/104919_1/main.py` because repo access failed and no verified target package could be reused safely. | NEW |
| `README.md` | `CODE/Code_Output_New/104919_1/README.md` with usage, mapping, and placement instructions. | NEW |

## Next Steps
1. Replace `InMemoryArtifactStore` with the actual backend persistence implementation once the repo becomes accessible.
2. Expose `MigrationWorkflow.run_workflow` through the target service or API layer used by the modernization UI.
3. Replace normalized sample metadata and usage inputs with real Power BI connector responses.
4. Add actual PDF parsing/integration if the project later approves a library and provides a binary PDF contract.

## Assumptions
- ASSUMPTION: The Azure DevOps repository could not be read because the repo reader returned an authentication failure, so this solution is standalone.
- ASSUMPTION: No document attachment was provided, so only the work item content was used.
- ASSUMPTION: The work item requests workflow logic, not a specific REST framework, package structure, or persistence technology.
- ASSUMPTION: Power BI metadata and report usage information will be supplied in normalized JSON form by an upstream caller.
- ASSUMPTION: PDF comparison can be represented by comparing extracted page text and layout hashes in the standalone solution.

## Inputs Used
- Work item: `104919`
- Doc: none provided
- Repo: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-reporting?path=%2F&version=GBrelease-qe&_a=contents`
- Repo read issue: authentication failed / invalid or unauthorized PAT returned by the repo reader tool

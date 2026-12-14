# 104919 - Feature: Looker to Tableau Modernization Pattern

## What This Code Does
This folder contains a standalone Python implementation of the Looker to Tableau modernization workflow described in the work item. It covers the four required phases: Extract, Analyze, Convert, and Validation. The script reads a JSON payload that describes a selected Looker asset, Power BI metadata, Power BI usage metrics, and a target PDF signature. It then generates extraction artifacts, integrates metadata and usage details, converts the model and layout into Tableau-compatible artifacts, creates validation test cases, compares PDF and metadata results, and stores all outputs as JSON files.

## How It Works
1. `parse_looker_asset` validates the selected Looker asset input.
2. `ExtractService.generate_documentation_artifacts` creates documentation for report, dashboard, model, and dependencies.
3. `ExtractService.extract` persists extraction artifacts and returns extraction status.
4. `AnalyzeService.integrate_metadata` merges extracted details with Power BI metadata.
5. `AnalyzeService.integrate_usage` normalizes Power BI report usage metrics.
6. `AnalyzeService.analyze` writes a combined analysis result for backend/UI consumption.
7. `ConvertService.convert_models` creates a Tableau-compatible semantic model artifact.
8. `ConvertService.convert_layouts` transforms layout widgets into Tableau zones while preserving structure.
9. `ConvertService.generate_test_cases` creates automatic validation test cases.
10. `ValidationService.compare_pdfs` compares source and target PDF signatures.
11. `ValidationService.compare_metadata` lists metadata matches and differences.
12. `ValidationService.validate` writes a validation summary and detailed outcomes.
13. `MigrationWorkflow.run_workflow` orchestrates the full end-to-end process and writes a workflow summary.

## Files In This Folder
```text
104919/
├── main.py     # START HERE - standalone workflow engine and CLI for extract/analyze/convert/validate
└── README.md   # Documentation, setup, usage, requirements mapping, and assumptions
```

## Requirement Summary
- R1 [WI] Standardize a Looker to Tableau migration workflow across Extract, Analyze, Convert, and Validation phases -> `main.py -> MigrationWorkflow -> run_workflow`
- R2 [WI] Generate documentation artifacts containing report, dashboard, model, and dependency details -> `main.py -> ExtractService -> generate_documentation_artifacts`
- R3 [WI] Display extraction status and persist extracted artifacts successfully -> `main.py -> ExtractService -> extract`
- R4 [WI] Integrate metadata details from Power BI reports and display them in the analysis view -> `main.py -> AnalyzeService -> integrate_metadata`
- R5 [WI] Retrieve and display report usage metrics from Power BI reports -> `main.py -> AnalyzeService -> integrate_usage`
- R6 [WI] Backend APIs shall retrieve and serve metadata and usage details successfully -> `main.py -> AnalyzeService -> analyze`, `main.py -> build_arg_parser`, `main.py -> main`
- R7 [WI] Convert Looker models into Tableau-compatible artifacts -> `main.py -> ConvertService -> convert_models`
- R8 [WI] Transform report layouts into Tableau-supported layouts while preserving structure where applicable -> `main.py -> ConvertService -> convert_layouts`
- R9 [WI] Automatically generate test cases for validation purposes -> `main.py -> ConvertService -> generate_test_cases`
- R10 [WI] Perform PDF comparison and provide comparison results -> `main.py -> ValidationService -> compare_pdfs`
- R11 [WI] Display metadata comparison results highlighting matches and differences -> `main.py -> ValidationService -> compare_metadata`
- R12 [WI] Present validation summaries and store validation outcomes -> `main.py -> ValidationService -> validate`
- AC1 [WI] Extract documentation artifacts for selected Looker asset -> `main.py -> ExtractService -> generate_documentation_artifacts`
- AC2 [WI] Show extraction status and persist artifacts -> `main.py -> ExtractService -> extract`
- AC3 [WI] Integrate Power BI metadata details -> `main.py -> AnalyzeService -> integrate_metadata`
- AC4 [WI] Retrieve Power BI usage metrics -> `main.py -> AnalyzeService -> integrate_usage`
- AC5 [WI] Backend processing retrieves and serves metadata and usage details -> `main.py -> AnalyzeService -> analyze`
- AC6 [WI] Convert models -> `main.py -> ConvertService -> convert_models`
- AC7 [WI] Convert layouts while preserving report structure where applicable -> `main.py -> ConvertService -> convert_layouts`
- AC8 [WI] Generate test cases automatically -> `main.py -> ConvertService -> generate_test_cases`
- AC9 [WI] Perform PDF comparison -> `main.py -> ValidationService -> compare_pdfs`
- AC10 [WI] Highlight metadata matches and differences -> `main.py -> ValidationService -> compare_metadata`
- AC11 [WI] Present validation summaries and persist validation outcomes -> `main.py -> ValidationService -> validate`

Conflicts resolved:
- No conflicts were found between work item description and acceptance criteria.
- Repo context could not be read because the repository tool returned an authentication error, so a standalone implementation was produced.

## Setup
1. Use Python 3.10 or later.
2. No package installation is required because the solution uses only the Python standard library.
3. Optional: set environment variable `MIGRATION_OUTPUT_DIR` to override the default `output` folder.
4. Optional: create a JSON file for custom input. If you do not provide one, the script uses a built-in sample payload.
5. No database or SQL setup is required for this standalone version.

## How To Use / Run
Run the commands from inside the `104919` folder.

```bash
python main.py run --input sample_input.json --output-dir output
```

Other phase-specific commands:

```bash
python main.py extract --input sample_input.json
python main.py analyze --input sample_input.json
python main.py convert --input sample_input.json
python main.py validate --input sample_input.json
```

If no `--input` file is supplied, the built-in sample payload is used:

```bash
python main.py run
```

Expected result:
- JSON output is printed to the console.
- JSON artifacts are written to the chosen output directory:
  - `extract_documentation.json`
  - `analysis_result.json`
  - `conversion_result.json`
  - `validation_result.json`
  - `workflow_summary.json`

## Inputs And Outputs
### Inputs
The script accepts a JSON payload with these top-level sections:

```json
{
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
        {"title": "Revenue by Region", "type": "bar_chart"}
      ]
    },
    "metadata": {
      "sourceSystem": "Looker",
      "domain": "Sales"
    }
  },
  "powerBiMetadata": {
    "datasetName": "SalesSemanticModel",
    "dimensions": ["Region", "ProductCategory", "OrderDate"],
    "measures": ["Revenue", "OrderCount"],
    "owner": "modernization-team@example.test"
  },
  "powerBiUsage": {
    "viewCount": 1240,
    "uniqueUsers": 56,
    "lastViewedUtc": "2026-12-01T10:00:00Z",
    "usageTier": "high"
  },
  "targetPdfSignature": "sales-dashboard-v1"
}
```

### Outputs
- Console JSON response for the selected command.
- Persisted JSON artifacts in the output directory.
- Validation summary with:
  - `pdfMatch`
  - `metadataDifferences`
  - `overallStatus`

## Configuration
- `MIGRATION_OUTPUT_DIR`: optional environment variable that controls where the JSON output files are written.
- `--output-dir`: CLI override for the output directory.
- `--input`: path to a JSON payload file.
- Default behavior: if `--input` is omitted, the script runs using a built-in sample payload.

## Errors And Troubleshooting
- `ValidationError: Input payload must include an 'asset' section.`
  - Cause: the JSON file does not contain the required `asset` object.
  - Fix: add the `asset` section with the required fields.
- `ValidationError: Missing extract fields: ...`
  - Cause: one or more required extract fields are blank.
  - Fix: provide `asset_id`, `asset_name`, `asset_type`, `report_title`, `dashboard_title`, and `model_name`.
- `ValidationError: Power BI metadata details are required for analysis.`
  - Cause: `powerBiMetadata` is missing or empty.
  - Fix: add metadata fields needed for the analysis phase.
- `ValidationError: Power BI usage metrics are required for analysis.`
  - Cause: `powerBiUsage` is missing or empty.
  - Fix: add usage metrics for the analysis phase.
- `ValidationError: Both source and target PDF signatures are required for PDF comparison.`
  - Cause: one of the signatures is blank.
  - Fix: provide both `source_pdf_signature` and `targetPdfSignature`.
- File write errors (`OSError`)
  - Cause: the output folder is not writable.
  - Fix: choose a writable directory using `--output-dir` or `MIGRATION_OUTPUT_DIR`.

## Where To Place Each File
- `main.py` -> place at `CODE/Code_Output_New/104919/main.py` as a NEW standalone entry point because repo integration was blocked by repository authentication failure.
- `README.md` -> place at `CODE/Code_Output_New/104919/README.md` as NEW documentation for setup, usage, mapping, and assumptions.

## Next Steps
1. Replace file-based persistence with the actual repository storage or database pattern once repo access is available.
2. Wrap the services in the target API/controller framework used by the product codebase.
3. Replace the simplified PDF signature comparison with the enterprise PDF comparison implementation if a stricter comparison is required.
4. Add actual source-to-target field mapping rules if they are later provided through a document or repo contracts.

## Assumptions
- ASSUMPTION: The repository could not be read because the Azure DevOps repo tool returned `Authentication failed. Invalid or unauthorized PAT.`
- ASSUMPTION: A standalone Python solution is acceptable when repo context is unavailable.
- ASSUMPTION: Power BI metadata and usage are provided as input payloads because no live API contract or schema was included in the work item.
- ASSUMPTION: PDF comparison is represented by signature comparison in this standalone implementation.
- ASSUMPTION: The UI display requirements are satisfied by phase status payloads that a UI layer can render.

## Inputs Used
- Work item: `104919`
- Pasted text: none
- Doc files: none
- Repo link: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-reporting?path=%2F&version=GBrelease-qe&_a=contents`
- Could not read: repo content, due to authentication failure from the repository read tool.

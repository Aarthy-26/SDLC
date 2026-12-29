# 134923 - Tableau to PowerBI - Documentation Agent

## What This Code Does
This folder contains a standalone Python Documentation Agent that reads Tableau workbook `.twb` files, extracts migration-relevant metadata, and generates structured documentation for downstream PowerBI migration work. The generated output includes both technical details such as datasources, joins, columns, calculated fields, filters, worksheets, dashboards, and a functional migration summary that can be reviewed by analysts and engineers.

## How It Works
1. The `main` function reads the `--input` and `--output-dir` arguments.
2. `process_input_path` validates whether the input is a single `.twb` file or a folder containing multiple `.twb` files.
3. `load_tableau_xml` parses each Tableau workbook as XML and strips namespaces for easier processing.
4. `extract_data_sources` gathers datasource, table, column, datatype, join, relationship, calculated field, parameter, and datasource filter metadata.
5. `extract_worksheets` and `extract_dashboards` gather worksheet, mark, filter, dashboard, and layout information.
6. `build_documentation_payload` assembles all extracted metadata into one structured model.
7. `write_output` creates one Markdown report and one JSON report per workbook for both human-readable and machine-readable downstream use.

## Files In This Folder
```text
134923/
├── tableau_powerbi_documentation_agent.py  # START HERE - standalone Tableau metadata extraction and documentation generator (NEW)
└── README.md                               # usage, setup, requirement mapping, and placement guidance (NEW)
```

## Requirement Summary
- R1 [WI] Accept and process required Tableau source files -> `tableau_powerbi_documentation_agent.py` -> `process_input_path`, `load_tableau_xml`, `main`
- R2 [WI] Extract data source details, tables, columns, data types, joins, and relationships -> `tableau_powerbi_documentation_agent.py` -> `extract_data_sources`, `extract_columns`, `extract_relationships`
- R3 [WI] Identify and document calculated fields, parameters, filters, and aggregation logic -> `tableau_powerbi_documentation_agent.py` -> `extract_data_sources`, `extract_datasource_filters`, `extract_worksheet_filters`
- R4 [WI] Extract and document worksheets, dashboards, visualizations, and their associated configurations -> `tableau_powerbi_documentation_agent.py` -> `extract_worksheets`, `extract_dashboards`
- R5 [WI] Generate comprehensive technical and functional documentation in a structured and consistent format -> `tableau_powerbi_documentation_agent.py` -> `build_documentation_payload`, `build_markdown`, `build_json_report`, `write_output`
- R6 [WI] Ensure generated documentation accurately represents Tableau source files without missing critical information -> `tableau_powerbi_documentation_agent.py` -> `collect_warnings`, `summarize_workbook`
- R7 [WI] Validate the agent's execution using different Tableau source files with varying levels of complexity -> `tableau_powerbi_documentation_agent.py` -> `process_input_path`, `main`
- R8 [WI] Identify and resolve issues related to agent execution, metadata extraction, and documentation generation -> `tableau_powerbi_documentation_agent.py` -> `safe_findall`, `parse_arguments`, `main`
- R9 [WI] Ensure the generated documentation is suitable for downstream analysis, planning, and PowerBI migration activities -> `tableau_powerbi_documentation_agent.py` -> `build_migration_summary`, `build_markdown`
- AC1 [WI] Structured and consistent documentation format -> `tableau_powerbi_documentation_agent.py` -> `build_markdown`, `build_json_report`

Conflict resolved:
- Work item comment asks to confirm whether a DB approach or Python tools should be used. No later binding instruction specifies a DB implementation, so a standalone Python tool was chosen under the language-selection and fallback rules.

## Setup
1. Install Python 3.10 or later.
2. No external dependencies are required.
3. Make sure Tableau workbooks are available as `.twb` files.
4. If your source is `.twbx`, extract the workbook package first and locate the contained `.twb` file.
5. From inside the `134923` folder, run the command shown below and provide an input file or directory.

## How To Use / Run
Run from inside the `134923` folder:

```bash
python tableau_powerbi_documentation_agent.py --input ./SampleWorkbook.twb --output-dir ./out
```

To process multiple workbooks in one run:

```bash
python tableau_powerbi_documentation_agent.py --input ./tableau_workbooks --output-dir ./out
```

Expected result:
- The script prints one processing summary line per workbook.
- The output directory receives:
  - `<workbook_name>_documentation.md`
  - `<workbook_name>_documentation.json`

## Inputs And Outputs
### Inputs
- `--input`: path to a single Tableau `.twb` file or a folder containing `.twb` files.
- `--output-dir`: folder where generated documentation files should be written. Defaults to `generated_docs`.

### Outputs
For each workbook, the script writes:
- Markdown documentation with workbook overview, datasources, relationships, calculated fields, parameters, filters, worksheets, dashboards, migration summary, and warnings.
- JSON documentation with the same information in structured machine-readable form.

Example output files:
- `Sales_Overview_documentation.md`
- `Sales_Overview_documentation.json`

## Configuration
- No environment variables are required in this standalone version.
- `--output-dir` controls the destination folder for generated documentation.
- Input validation enforces `.twb` files only.

## Errors And Troubleshooting
- `Input path does not exist` -> verify the file or folder path passed to `--input`.
- `Expected a .twb file` -> pass a Tableau workbook XML file, not another extension.
- `No .twb files were found under directory` -> confirm the directory contains workbook files.
- `Failed to parse XML` -> the workbook may be corrupted or not a valid extracted `.twb` file.
- `ERROR processing '<file>'` -> one workbook failed, but the script continues processing the rest.

## Where To Place Each File
| Output file | Place in repo/project at | NEW / MODIFIED |
|---|---|---|
| `tableau_powerbi_documentation_agent.py` | `CODE/Code_Output_New/134923/tableau_powerbi_documentation_agent.py` for standalone execution when no target repo is supplied | NEW |
| `README.md` | `CODE/Code_Output_New/134923/README.md` beside the code file so the usage guidance stays with the delivered agent | NEW |

## Next Steps
- Integrate this script into a larger requirement-to-migration pipeline if orchestration is needed.
- Add `.twbx` package extraction support if future stories require direct packaged workbook intake.
- Extend XML extraction rules for additional Tableau workbook variants observed during broader migration testing.

## Assumptions
- No repo URL was provided, so this delivery is standalone.
- Tableau source files are available as `.twb` XML workbooks.
- The work item did not mandate a database-backed implementation or a specific output format, so Markdown and JSON were selected as structured documentation outputs.
- Execution validation is supported by allowing single-file and multi-file runs, but this response does not claim the script was executed.

## Inputs Used
- Work item ID: 134923
- Work item URL: https://dev.azure.com/ascendionava/AAVA/_workitems/edit/134923
- Doc: No doc given.
- Repo: No repo given.

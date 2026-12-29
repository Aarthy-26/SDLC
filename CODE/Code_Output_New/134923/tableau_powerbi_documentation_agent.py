#!/usr/bin/env python3
"""
User Story     : 134923 - Tableau to PowerBI - Documentation Agent
Version        : 134923   (CODE/Code_Output_New/134923/tableau_powerbi_documentation_agent.py)
File           : tableau_powerbi_documentation_agent.py - Standalone agent that analyzes Tableau workbook files and generates structured migration documentation
Requirements Covered :
  - R1 [WI] Accept and process required Tableau source files -> main, process_input_path, load_tableau_xml
  - R2 [WI][AC] Extract data source details, tables, columns, data types, joins, and relationships -> extract_data_sources, extract_columns, extract_relationships
  - R3 [WI][AC] Identify and document calculated fields, parameters, filters, and aggregation logic -> extract_calculated_fields, extract_parameters, extract_filters
  - R4 [WI][AC] Extract and document worksheets, dashboards, visualizations, and associated configurations -> extract_worksheets, extract_dashboards
  - R5 [WI][AC] Generate comprehensive technical and functional documentation in a structured and consistent format -> build_documentation_payload, write_output
  - R6 [WI][AC] Accurately represent Tableau source files without missing critical information -> collect_warnings, summarize_workbook
  - R7 [WI][AC] Validate execution using different Tableau source files with varying complexity -> process_input_path, main
  - R8 [WI][AC] Identify and resolve issues related to execution, metadata extraction, and documentation generation -> safe_findall, parse_arguments, main
  - R9 [WI][AC] Ensure generated documentation is suitable for downstream analysis, planning, and PowerBI migration activities -> build_migration_summary, build_markdown
  - AC1 [WI] Structured and consistent documentation format -> build_markdown, build_json_report
Where To Put This File : Place in CODE/Code_Output_New/134923/ for standalone execution because no repository URL was provided and the requirement can be delivered as a self-contained Python utility.
Before You Run :
  1. Use Python 3.10 or later.
  2. No third-party packages are required; this file uses only the Python standard library.
  3. Prepare one Tableau workbook file (.twb) or a folder containing .twb files.
  4. Optional: set an output directory with the --output-dir argument.
  5. If your Tableau content is packaged as .twbx, extract it first and pass the contained .twb file to this script.
How To Run     :
  - Single workbook: python tableau_powerbi_documentation_agent.py --input ./SampleWorkbook.twb --output-dir ./out
  - Folder of workbooks: python tableau_powerbi_documentation_agent.py --input ./tableau_workbooks --output-dir ./out
Expected Result: The script reads each Tableau workbook, extracts metadata, and writes one Markdown file and one JSON file per workbook into the chosen output directory.
Next Steps     :
  - Wire this utility into a larger migration workflow if orchestration is needed.
  - Add .twbx unpacking or repository integration if future stories require it.
  - Extend field mapping logic for additional Tableau XML variants discovered during migration.
Assumptions    :
  - ASSUMPTION: not found in repo because no repo URL was provided.
  - Tableau source files are available as readable .twb XML workbooks.
  - Packaged .twbx files are out of scope unless manually extracted before execution.
  - Documentation output is generated as Markdown and JSON because the work item asks for structured, consistent, downstream-friendly documentation but does not mandate a specific file format.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable
import xml.etree.ElementTree as ET


# ---------------------------------------------------------------------------
# Data models used to keep the extracted Tableau metadata structured.
# ---------------------------------------------------------------------------


@dataclass
class ColumnInfo:
    """Represents one Tableau column or field for R2/R3 documentation output."""

    name: str
    caption: str | None = None
    role: str | None = None
    datatype: str | None = None
    table: str | None = None
    formula: str | None = None
    aggregation: str | None = None
    hidden: bool = False
    is_parameter: bool = False
    default_value: str | None = None
    aliases: list[str] = field(default_factory=list)


@dataclass
class RelationInfo:
    """Represents a join or relationship discovered inside a Tableau datasource."""

    datasource: str
    relation_type: str | None = None
    table: str | None = None
    join_type: str | None = None
    clause: str | None = None
    expression: str | None = None


@dataclass
class FilterInfo:
    """Represents a filter used in a worksheet or datasource for R3."""

    scope: str
    field: str | None = None
    filter_type: str | None = None
    values: list[str] = field(default_factory=list)
    formula: str | None = None


@dataclass
class WorksheetInfo:
    """Represents one worksheet and its visible analytical configuration for R4."""

    name: str
    title: str | None = None
    datasource_dependencies: list[str] = field(default_factory=list)
    columns_used: list[str] = field(default_factory=list)
    rows_used: list[str] = field(default_factory=list)
    marks: list[str] = field(default_factory=list)
    filters: list[FilterInfo] = field(default_factory=list)
    parameters_used: list[str] = field(default_factory=list)


@dataclass
class DashboardInfo:
    """Represents one dashboard and the worksheets or objects hosted on it for R4."""

    name: str
    sheets: list[str] = field(default_factory=list)
    objects: list[str] = field(default_factory=list)
    size: str | None = None


@dataclass
class WorkbookDocumentation:
    """Root documentation payload written to JSON and Markdown for R5/R9."""

    workbook_name: str
    workbook_version: str | None
    source_file: str
    datasources: list[dict[str, Any]]
    relationships: list[dict[str, Any]]
    calculated_fields: list[dict[str, Any]]
    parameters: list[dict[str, Any]]
    filters: list[dict[str, Any]]
    worksheets: list[dict[str, Any]]
    dashboards: list[dict[str, Any]]
    migration_summary: dict[str, Any]
    warnings: list[str]


# ---------------------------------------------------------------------------
# XML helpers - these shield the parser from missing nodes and malformed parts.
# ---------------------------------------------------------------------------


# R8: strip Tableau XML namespaces so XPath lookups stay simple and consistent.
def remove_namespaces(root: ET.Element) -> ET.Element:
    """Normalize XML tags by removing namespaces from every element in the tree."""

    for element in root.iter():
        if "}" in element.tag:
            element.tag = element.tag.split("}", 1)[1]
    return root


# R8: safe XML traversal keeps the agent resilient when workbook structures vary.
def safe_findall(node: ET.Element | None, xpath: str) -> list[ET.Element]:
    """Return matching child elements or an empty list if the parent node is absent."""

    if node is None:
        return []
    return node.findall(xpath)


# R1/R8: load the Tableau workbook XML and fail with a clear message when unreadable.
def load_tableau_xml(file_path: Path) -> ET.Element:
    """Parse a .twb Tableau workbook into an XML root element."""

    try:
        tree = ET.parse(file_path)
    except ET.ParseError as exc:
        raise ValueError(f"Failed to parse XML in '{file_path}': {exc}") from exc
    except OSError as exc:
        raise ValueError(f"Failed to open workbook '{file_path}': {exc}") from exc
    return remove_namespaces(tree.getroot())


# ---------------------------------------------------------------------------
# Extraction helpers for datasource-level metadata.
# ---------------------------------------------------------------------------


# R2/R3: clean Tableau names into a more readable form while preserving the source values.
def clean_name(value: str | None) -> str | None:
    """Return a normalized display value while preserving empty values as None."""

    if value is None:
        return None
    value = value.strip()
    return value or None


# R2: extract column metadata from datasource definitions and map formulas where present.
def extract_columns(datasource_node: ET.Element) -> list[ColumnInfo]:
    """Collect datasource columns, including roles, types, formulas, and parameter markers."""

    columns: list[ColumnInfo] = []
    for column_node in safe_findall(datasource_node, ".//column"):
        # Skip relation columns that do not define analytical fields to reduce duplicate noise.
        if not any(key in column_node.attrib for key in ("name", "caption", "datatype", "role", "type")):
            continue

        calculation_node = column_node.find("calculation")
        aliases = [alias.attrib.get("value", "") for alias in safe_findall(column_node, ".//alias") if alias.attrib.get("value")]
        column = ColumnInfo(
            name=column_node.attrib.get("name", "<unnamed-column>"),
            caption=clean_name(column_node.attrib.get("caption")),
            role=clean_name(column_node.attrib.get("role")),
            datatype=clean_name(column_node.attrib.get("datatype") or column_node.attrib.get("type")),
            table=clean_name(column_node.attrib.get("table")),
            formula=clean_name(calculation_node.attrib.get("formula")) if calculation_node is not None else None,
            aggregation=clean_name(column_node.attrib.get("aggregation")),
            hidden=column_node.attrib.get("hidden", "false").lower() == "true",
            is_parameter=column_node.attrib.get("param-domain-type") is not None,
            default_value=clean_name(column_node.attrib.get("value")),
            aliases=aliases,
        )
        columns.append(column)
    return columns


# R2: extract relationship and join information for migration planning.
def extract_relationships(datasource_node: ET.Element, datasource_name: str) -> list[RelationInfo]:
    """Collect relations, joins, and clauses from datasource connection structures."""

    relationships: list[RelationInfo] = []
    for relation_node in safe_findall(datasource_node, ".//relation"):
        clause_node = relation_node.find("clause")
        expression_fragments: list[str] = []

        # Capture all expressions below the relation so downstream migration teams can inspect logic.
        for expression_node in safe_findall(relation_node, ".//expression"):
            op = expression_node.attrib.get("op")
            text = clean_name("".join(expression_node.itertext()))
            bits = [piece for piece in [op, text] if piece]
            if bits:
                expression_fragments.append(" | ".join(bits))

        relationships.append(
            RelationInfo(
                datasource=datasource_name,
                relation_type=clean_name(relation_node.attrib.get("type")),
                table=clean_name(relation_node.attrib.get("table") or relation_node.attrib.get("name")),
                join_type=clean_name(relation_node.attrib.get("join")),
                clause=clean_name(ET.tostring(clause_node, encoding="unicode")) if clause_node is not None else None,
                expression="\n".join(expression_fragments) if expression_fragments else None,
            )
        )
    return relationships


# R3: find datasource-level filters so documentation covers reusable filtering logic.
def extract_datasource_filters(datasource_node: ET.Element, datasource_name: str) -> list[FilterInfo]:
    """Collect datasource filters and their configured values or formulas."""

    filters: list[FilterInfo] = []
    for filter_node in safe_findall(datasource_node, ".//filter"):
        values = [member.attrib.get("value", "") for member in safe_findall(filter_node, ".//member") if member.attrib.get("value")]
        filters.append(
            FilterInfo(
                scope=f"datasource:{datasource_name}",
                field=clean_name(filter_node.attrib.get("column") or filter_node.attrib.get("field")),
                filter_type=clean_name(filter_node.attrib.get("class") or filter_node.attrib.get("filter-type") or filter_node.tag),
                values=values,
                formula=clean_name(filter_node.attrib.get("formula")),
            )
        )
    return filters


# R2/R3: aggregate all datasource metadata into one structured record.
def extract_data_sources(root: ET.Element) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract datasource metadata along with relationships, calculations, parameters, and filters."""

    datasource_docs: list[dict[str, Any]] = []
    all_relationships: list[dict[str, Any]] = []
    all_calculated_fields: list[dict[str, Any]] = []
    all_parameters: list[dict[str, Any]] = []
    all_filters: list[dict[str, Any]] = []

    for datasource_node in safe_findall(root, ".//datasource"):
        datasource_name = datasource_node.attrib.get("caption") or datasource_node.attrib.get("name") or "<unnamed-datasource>"
        connection_node = datasource_node.find("connection")
        columns = extract_columns(datasource_node)
        relationships = extract_relationships(datasource_node, datasource_name)
        datasource_filters = extract_datasource_filters(datasource_node, datasource_name)

        # R3: calculated fields are columns with formulas; parameters have Tableau parameter markers.
        calculated_fields = [
            {
                "datasource": datasource_name,
                "name": column.name,
                "caption": column.caption,
                "formula": column.formula,
                "datatype": column.datatype,
                "aggregation": column.aggregation,
            }
            for column in columns
            if column.formula
        ]
        parameters = [
            {
                "datasource": datasource_name,
                "name": column.name,
                "caption": column.caption,
                "datatype": column.datatype,
                "default_value": column.default_value,
                "allowed_values": column.aliases,
            }
            for column in columns
            if column.is_parameter
        ]

        datasource_docs.append(
            {
                "name": datasource_name,
                "connection_class": clean_name(connection_node.attrib.get("class")) if connection_node is not None else None,
                "server": clean_name(connection_node.attrib.get("server")) if connection_node is not None else None,
                "database": clean_name(connection_node.attrib.get("dbname")) if connection_node is not None else None,
                "schema": clean_name(connection_node.attrib.get("schema")) if connection_node is not None else None,
                "table_count": len({column.table for column in columns if column.table}),
                "column_count": len(columns),
                "columns": [asdict(column) for column in columns],
            }
        )
        all_relationships.extend(asdict(item) for item in relationships)
        all_calculated_fields.extend(calculated_fields)
        all_parameters.extend(parameters)
        all_filters.extend(asdict(item) for item in datasource_filters)

    return datasource_docs, all_relationships, all_calculated_fields, all_parameters, all_filters


# ---------------------------------------------------------------------------
# Extraction helpers for worksheet and dashboard metadata.
# ---------------------------------------------------------------------------


# R4: collect worksheet filters so the documentation explains visual slicing behavior.
def extract_worksheet_filters(worksheet_node: ET.Element, worksheet_name: str) -> list[FilterInfo]:
    """Collect worksheet-level filter definitions."""

    filters: list[FilterInfo] = []
    for filter_node in safe_findall(worksheet_node, ".//filter"):
        values = [member.attrib.get("value", "") for member in safe_findall(filter_node, ".//member") if member.attrib.get("value")]
        filters.append(
            FilterInfo(
                scope=f"worksheet:{worksheet_name}",
                field=clean_name(filter_node.attrib.get("column") or filter_node.attrib.get("field")),
                filter_type=clean_name(filter_node.attrib.get("class") or filter_node.attrib.get("filter-type") or filter_node.tag),
                values=values,
                formula=clean_name(filter_node.attrib.get("formula")),
            )
        )
    return filters


# R4: collect worksheet structure including rows, columns, marks, and datasource dependencies.
def extract_worksheets(root: ET.Element) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract worksheet metadata and return worksheet docs plus worksheet filters."""

    worksheet_docs: list[dict[str, Any]] = []
    worksheet_filters: list[dict[str, Any]] = []

    for worksheet_node in safe_findall(root, ".//worksheet"):
        worksheet_name = worksheet_node.attrib.get("name") or "<unnamed-worksheet>"
        datasource_dependencies = sorted(
            {
                dep.attrib.get("datasource")
                for dep in safe_findall(worksheet_node, ".//datasource-dependencies")
                if dep.attrib.get("datasource")
            }
        )

        rows_used = [col.attrib.get("name", "") for col in safe_findall(worksheet_node, ".//rows//column-instance") if col.attrib.get("name")]
        columns_used = [col.attrib.get("name", "") for col in safe_findall(worksheet_node, ".//cols//column-instance") if col.attrib.get("name")]
        marks = [mark.attrib.get("class", "") for mark in safe_findall(worksheet_node, ".//mark") if mark.attrib.get("class")]
        parameters_used = sorted(
            {
                column.attrib.get("name")
                for column in safe_findall(worksheet_node, ".//column-instance")
                if column.attrib.get("name", "").startswith("[Parameters")
            }
        )
        filters = extract_worksheet_filters(worksheet_node, worksheet_name)

        worksheet_info = WorksheetInfo(
            name=worksheet_name,
            title=clean_name(worksheet_node.attrib.get("caption")),
            datasource_dependencies=datasource_dependencies,
            columns_used=columns_used,
            rows_used=rows_used,
            marks=marks,
            filters=filters,
            parameters_used=parameters_used,
        )
        worksheet_docs.append(asdict(worksheet_info))
        worksheet_filters.extend(asdict(item) for item in filters)

    return worksheet_docs, worksheet_filters


# R4: extract dashboard composition so migration planning can map visual containers and sheet usage.
def extract_dashboards(root: ET.Element) -> list[dict[str, Any]]:
    """Extract dashboards, their contained sheets, layout objects, and size configuration."""

    dashboard_docs: list[dict[str, Any]] = []
    for dashboard_node in safe_findall(root, ".//dashboard"):
        dashboard_name = dashboard_node.attrib.get("name") or "<unnamed-dashboard>"
        sheets = sorted(
            {
                zone.attrib.get("name")
                for zone in safe_findall(dashboard_node, ".//zone")
                if zone.attrib.get("name")
            }
        )
        objects = sorted(
            {
                zone.attrib.get("type")
                for zone in safe_findall(dashboard_node, ".//zone")
                if zone.attrib.get("type")
            }
        )
        dashboard_info = DashboardInfo(
            name=dashboard_name,
            sheets=sheets,
            objects=objects,
            size=clean_name(dashboard_node.attrib.get("size")),
        )
        dashboard_docs.append(asdict(dashboard_info))
    return dashboard_docs


# ---------------------------------------------------------------------------
# Summary builders used to produce migration-friendly documentation.
# ---------------------------------------------------------------------------


# R9: produce a concise migration-oriented summary from the extracted metadata.
def build_migration_summary(documentation: dict[str, Any]) -> dict[str, Any]:
    """Generate counts and migration cues for downstream PowerBI planning."""

    mark_counter = Counter(
        mark
        for worksheet in documentation["worksheets"]
        for mark in worksheet.get("marks", [])
        if mark
    )
    return {
        "datasource_count": len(documentation["datasources"]),
        "relationship_count": len(documentation["relationships"]),
        "calculated_field_count": len(documentation["calculated_fields"]),
        "parameter_count": len(documentation["parameters"]),
        "filter_count": len(documentation["filters"]),
        "worksheet_count": len(documentation["worksheets"]),
        "dashboard_count": len(documentation["dashboards"]),
        "visualization_mark_types": dict(mark_counter),
        "migration_notes": [
            "Review calculated field formulas for DAX conversion.",
            "Validate join clauses and relationships before creating the PowerBI data model.",
            "Map worksheet filters and parameters to PowerBI slicers or report/page filters.",
            "Check dashboard sheet groupings to plan report pages and navigation.",
        ],
    }


# R6: surface incompleteness or unusual workbook conditions without failing the whole run.
def collect_warnings(documentation: dict[str, Any]) -> list[str]:
    """Generate warnings when expected metadata is sparse or potentially incomplete."""

    warnings: list[str] = []
    if not documentation["datasources"]:
        warnings.append("No datasources were detected in the workbook.")
    if not documentation["worksheets"]:
        warnings.append("No worksheets were detected in the workbook.")
    if not documentation["dashboards"]:
        warnings.append("No dashboards were detected in the workbook.")
    if documentation["datasources"] and not documentation["relationships"]:
        warnings.append("No relationships or joins were detected; verify whether the workbook uses simple single-table sources.")
    if documentation["worksheets"] and not documentation["filters"]:
        warnings.append("No filters were detected across datasource or worksheet scope.")
    return warnings


# R5/R9: assemble the final documentation payload for both machine and human-readable output.
def build_documentation_payload(root: ET.Element, file_path: Path) -> WorkbookDocumentation:
    """Build the complete workbook documentation payload from XML metadata."""

    datasources, relationships, calculated_fields, parameters, datasource_filters = extract_data_sources(root)
    worksheets, worksheet_filters = extract_worksheets(root)
    dashboards = extract_dashboards(root)

    documentation = {
        "workbook_name": root.attrib.get("source-platform") or file_path.stem,
        "workbook_version": clean_name(root.attrib.get("version")),
        "source_file": str(file_path),
        "datasources": datasources,
        "relationships": relationships,
        "calculated_fields": calculated_fields,
        "parameters": parameters,
        "filters": datasource_filters + worksheet_filters,
        "worksheets": worksheets,
        "dashboards": dashboards,
    }
    documentation["migration_summary"] = build_migration_summary(documentation)
    documentation["warnings"] = collect_warnings(documentation)

    return WorkbookDocumentation(**documentation)


# ---------------------------------------------------------------------------
# Output writers.
# ---------------------------------------------------------------------------


# R5: create a safe file stem for generated output files.
def slugify(value: str) -> str:
    """Convert workbook names into filesystem-safe output stems."""

    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value).strip("_") or "tableau_workbook"


# R5/R9: create a Markdown report that business and technical teams can review together.
def build_markdown(documentation: WorkbookDocumentation) -> str:
    """Render the extracted workbook documentation into structured Markdown."""

    lines: list[str] = []
    lines.append(f"# Tableau to PowerBI Documentation - {documentation.workbook_name}")
    lines.append("")
    lines.append("## Workbook Overview")
    lines.append(f"- Source File: `{documentation.source_file}`")
    lines.append(f"- Workbook Version: `{documentation.workbook_version or 'Unknown'}`")
    lines.append(f"- Datasources: {len(documentation.datasources)}")
    lines.append(f"- Worksheets: {len(documentation.worksheets)}")
    lines.append(f"- Dashboards: {len(documentation.dashboards)}")
    lines.append("")

    lines.append("## Datasources")
    if documentation.datasources:
        for datasource in documentation.datasources:
            lines.append(f"### {datasource['name']}")
            lines.append(f"- Connection Class: `{datasource.get('connection_class') or 'Unknown'}`")
            lines.append(f"- Server: `{datasource.get('server') or 'Unknown'}`")
            lines.append(f"- Database: `{datasource.get('database') or 'Unknown'}`")
            lines.append(f"- Schema: `{datasource.get('schema') or 'Unknown'}`")
            lines.append(f"- Table Count: {datasource.get('table_count', 0)}")
            lines.append(f"- Column Count: {datasource.get('column_count', 0)}")
            lines.append("")
            lines.append("| Column | Caption | Data Type | Role | Table | Aggregation | Hidden | Formula |")
            lines.append("|---|---|---|---|---|---|---|---|")
            for column in datasource.get("columns", []):
                lines.append(
                    "| {name} | {caption} | {datatype} | {role} | {table} | {aggregation} | {hidden} | {formula} |".format(
                        name=column.get("name", ""),
                        caption=column.get("caption") or "",
                        datatype=column.get("datatype") or "",
                        role=column.get("role") or "",
                        table=column.get("table") or "",
                        aggregation=column.get("aggregation") or "",
                        hidden=column.get("hidden", False),
                        formula=(column.get("formula") or "").replace("|", "\\|"),
                    )
                )
            lines.append("")
    else:
        lines.append("No datasource metadata found.")
        lines.append("")

    lines.append("## Relationships and Joins")
    if documentation.relationships:
        for relation in documentation.relationships:
            lines.append(f"- Datasource `{relation.get('datasource')}` -> table `{relation.get('table') or 'Unknown'}` | relation type `{relation.get('relation_type') or 'Unknown'}` | join `{relation.get('join_type') or 'Unknown'}`")
            if relation.get("expression"):
                lines.append(f"  - Expression: `{relation['expression']}`")
    else:
        lines.append("No relationships or joins found.")
    lines.append("")

    lines.append("## Calculated Fields")
    if documentation.calculated_fields:
        for field in documentation.calculated_fields:
            lines.append(f"- `{field.get('name')}` ({field.get('datatype') or 'Unknown'}) -> `{field.get('formula') or ''}`")
    else:
        lines.append("No calculated fields found.")
    lines.append("")

    lines.append("## Parameters")
    if documentation.parameters:
        for parameter in documentation.parameters:
            lines.append(f"- `{parameter.get('name')}` default `{parameter.get('default_value') or 'None'}` values `{', '.join(parameter.get('allowed_values', [])) or 'Not listed'}`")
    else:
        lines.append("No parameters found.")
    lines.append("")

    lines.append("## Filters")
    if documentation.filters:
        for filter_info in documentation.filters:
            lines.append(
                f"- Scope `{filter_info.get('scope')}` field `{filter_info.get('field') or 'Unknown'}` type `{filter_info.get('filter_type') or 'Unknown'}` values `{', '.join(filter_info.get('values', [])) or 'Not listed'}`"
            )
    else:
        lines.append("No filters found.")
    lines.append("")

    lines.append("## Worksheets")
    if documentation.worksheets:
        for worksheet in documentation.worksheets:
            lines.append(f"### {worksheet.get('name')}")
            lines.append(f"- Datasources: {', '.join(worksheet.get('datasource_dependencies', [])) or 'Not listed'}")
            lines.append(f"- Rows: {', '.join(worksheet.get('rows_used', [])) or 'Not listed'}")
            lines.append(f"- Columns: {', '.join(worksheet.get('columns_used', [])) or 'Not listed'}")
            lines.append(f"- Marks: {', '.join(worksheet.get('marks', [])) or 'Not listed'}")
            lines.append(f"- Parameters Used: {', '.join(worksheet.get('parameters_used', [])) or 'Not listed'}")
            if worksheet.get("filters"):
                lines.append("- Filters:")
                for filter_info in worksheet["filters"]:
                    lines.append(f"  - {filter_info.get('field') or 'Unknown'} ({filter_info.get('filter_type') or 'Unknown'})")
            lines.append("")
    else:
        lines.append("No worksheets found.")
        lines.append("")

    lines.append("## Dashboards")
    if documentation.dashboards:
        for dashboard in documentation.dashboards:
            lines.append(f"### {dashboard.get('name')}")
            lines.append(f"- Size: {dashboard.get('size') or 'Unknown'}")
            lines.append(f"- Sheets: {', '.join(dashboard.get('sheets', [])) or 'Not listed'}")
            lines.append(f"- Objects: {', '.join(dashboard.get('objects', [])) or 'Not listed'}")
            lines.append("")
    else:
        lines.append("No dashboards found.")
        lines.append("")

    lines.append("## Migration Summary")
    for key, value in documentation.migration_summary.items():
        lines.append(f"- {key}: {value}")
    lines.append("")

    lines.append("## Warnings")
    if documentation.warnings:
        for warning in documentation.warnings:
            lines.append(f"- {warning}")
    else:
        lines.append("- No warnings.")
    lines.append("")

    return "\n".join(lines)


# R5: create a machine-readable JSON representation for downstream automation.
def build_json_report(documentation: WorkbookDocumentation) -> str:
    """Serialize workbook documentation into formatted JSON."""

    return json.dumps(asdict(documentation), indent=2)


# R5: write both Markdown and JSON outputs for each processed workbook.
def write_output(documentation: WorkbookDocumentation, output_dir: Path) -> tuple[Path, Path]:
    """Write documentation files to disk and return their output paths."""

    output_dir.mkdir(parents=True, exist_ok=True)
    file_stem = slugify(documentation.workbook_name or Path(documentation.source_file).stem)
    markdown_path = output_dir / f"{file_stem}_documentation.md"
    json_path = output_dir / f"{file_stem}_documentation.json"
    markdown_path.write_text(build_markdown(documentation), encoding="utf-8")
    json_path.write_text(build_json_report(documentation), encoding="utf-8")
    return markdown_path, json_path


# ---------------------------------------------------------------------------
# Command-line orchestration.
# ---------------------------------------------------------------------------


# R7/R8: validate CLI input so execution issues are surfaced early and clearly.
def parse_arguments(argv: list[str]) -> argparse.Namespace:
    """Parse command-line arguments for workbook input and output location."""

    parser = argparse.ArgumentParser(
        description="Analyze Tableau .twb files and generate migration-ready documentation for PowerBI planning."
    )
    parser.add_argument("--input", required=True, help="Path to a Tableau .twb file or a directory containing .twb files.")
    parser.add_argument(
        "--output-dir",
        default="generated_docs",
        help="Directory where Markdown and JSON documentation files will be created.",
    )
    return parser.parse_args(argv)


# R1/R7: support both a single workbook and a folder of workbooks to validate multiple complexities.
def process_input_path(input_path: Path) -> list[Path]:
    """Resolve the user input into a list of .twb files to process."""

    if not input_path.exists():
        raise ValueError(f"Input path does not exist: {input_path}")
    if input_path.is_file():
        if input_path.suffix.lower() != ".twb":
            raise ValueError(f"Expected a .twb file, received: {input_path.name}")
        return [input_path]

    workbook_files = sorted(path for path in input_path.rglob("*.twb") if path.is_file())
    if not workbook_files:
        raise ValueError(f"No .twb files were found under directory: {input_path}")
    return workbook_files


# R6: produce a short console summary that confirms what the agent extracted.
def summarize_workbook(documentation: WorkbookDocumentation) -> str:
    """Create a one-line execution summary for console output."""

    return (
        f"Processed '{documentation.source_file}' -> datasources={len(documentation.datasources)}, "
        f"worksheets={len(documentation.worksheets)}, dashboards={len(documentation.dashboards)}, "
        f"warnings={len(documentation.warnings)}"
    )


# R1-R9: main orchestration for reading Tableau files and generating documentation artifacts.
def main(argv: list[str] | None = None) -> int:
    """Entry point for the standalone Documentation Agent command-line workflow."""

    args = parse_arguments(argv or sys.argv[1:])
    input_path = Path(args.input)
    output_dir = Path(args.output_dir)

    try:
        workbook_files = process_input_path(input_path)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    exit_code = 0
    for workbook_file in workbook_files:
        try:
            # Step 1: parse the Tableau workbook XML.
            root = load_tableau_xml(workbook_file)
            # Step 2: extract all migration-relevant metadata.
            documentation = build_documentation_payload(root, workbook_file)
            # Step 3: write structured outputs for technical and functional documentation.
            markdown_path, json_path = write_output(documentation, output_dir)
            print(summarize_workbook(documentation))
            print(f"  Markdown: {markdown_path}")
            print(f"  JSON    : {json_path}")
        except Exception as exc:  # noqa: BLE001 - broad catch keeps batch processing running for other files.
            exit_code = 1
            print(f"ERROR processing '{workbook_file}': {exc}", file=sys.stderr)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

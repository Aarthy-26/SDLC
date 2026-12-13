"""
Story ID: 129023
Purpose: Standalone Python utility that generates Liquibase-formatted table DDL scripts for create/alter/drop operations
         and validates execution/script mode rules from the user story.
Assumptions:
- Repo context was not provided (Repo link: N/A), so this is implemented as a standalone Python 3.10+ source file.
- Because no existing codebase/contracts were available, request/response shapes are modeled in this file.
- PostgreSQL-oriented SQL and Liquibase formatted SQL are generated to satisfy the story intent.
- "API" behavior is represented as reusable service logic plus a simple CLI for local execution/demo usage.

Usage:
  python 129023.py script-settings
  python 129023.py create --app-id app1 --table users --columns '[{"name":"id","type":"BIGINT","nullable":false},{"name":"email","type":"VARCHAR(255)","nullable":false}]' --mode script --serial 101
  python 129023.py alter --app-id app1 --table users --add-columns '[{"name":"age","type":"INTEGER","nullable":true}]' --mode script --serial 102
  python 129023.py drop --app-id app1 --table users --mode script --serial 103
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple


class ErrorCode(str, Enum):
    """Application error codes aligned to the story acceptance criteria."""

    TABLE_DDL_EXECUTE_DISABLED = "TABLE_DDL_EXECUTE_DISABLED"
    TABLE_SCRIPT_INVALID = "TABLE_SCRIPT_INVALID"
    VALIDATION_ERROR = "VALIDATION_ERROR"


class OperationMode(str, Enum):
    """Supported table operation modes."""

    EXECUTE = "execute"
    SCRIPT = "script"


class TableOperation(str, Enum):
    """Supported table DDL operations."""

    CREATE = "create"
    ALTER = "alter"
    DROP = "drop"


@dataclass(slots=True)
class AppConfig:
    """Configuration values described by the story."""

    ddl_execute_enabled: bool = True
    script_studio: str = "DPAI"
    script_release: str = "R2026.1"
    script_studio_folder: str = "11-DPAI-Platform"
    script_grant_property: str = "dpai_app_db_user"

    @staticmethod
    def _read_bool_env(name: str, default: bool) -> bool:
        raw = os.getenv(name)
        if raw is None:
            return default
        return raw.strip().lower() in {"1", "true", "yes", "y", "on"}

    @classmethod
    def from_env(cls) -> "AppConfig":
        return cls(
            ddl_execute_enabled=cls._read_bool_env("APP_TABLE_DDL_EXECUTE_ENABLED", True),
            script_studio=os.getenv("APP_TABLE_SCRIPT_STUDIO", "DPAI"),
            script_release=os.getenv("APP_TABLE_SCRIPT_RELEASE", "R2026.1"),
            script_studio_folder=os.getenv("APP_TABLE_SCRIPT_STUDIO_FOLDER", "11-DPAI-Platform"),
            script_grant_property=os.getenv("APP_TABLE_SCRIPT_GRANT_PROPERTY", "dpai_app_db_user"),
        )


@dataclass(slots=True)
class ApiError(Exception):
    """Structured API/domain error."""

    status_code: int
    error_code: ErrorCode
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status_code,
            "errorCode": self.error_code.value,
            "message": self.message,
        }


@dataclass(slots=True)
class ColumnDefinition:
    """Represents a table column definition."""

    name: str
    type: str
    nullable: bool = True
    default: Optional[str] = None

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ColumnDefinition":
        name = str(payload.get("name", "")).strip()
        col_type = str(payload.get("type", "")).strip()
        if not name or not col_type:
            raise ApiError(
                400,
                ErrorCode.VALIDATION_ERROR,
                "Column requires non-empty 'name' and 'type'.",
            )
        nullable = bool(payload.get("nullable", True))
        default = payload.get("default")
        return cls(name=name, type=col_type, nullable=nullable, default=None if default is None else str(default))


@dataclass(slots=True)
class TableCreateRequest:
    app_id: str
    table_name: str
    columns: List[ColumnDefinition]
    mode: str = OperationMode.EXECUTE.value
    serial: Optional[int] = None


@dataclass(slots=True)
class TableAlterRequest:
    app_id: str
    table_name: str
    add_columns: List[ColumnDefinition] = field(default_factory=list)
    drop_columns: List[str] = field(default_factory=list)
    mode: str = OperationMode.EXECUTE.value
    serial: Optional[int] = None


@dataclass(slots=True)
class TableDropRequest:
    app_id: str
    table_name: str
    mode: str = OperationMode.EXECUTE.value
    serial: Optional[int] = None


@dataclass(slots=True)
class ScriptArtifact:
    file_name: str
    file_path_hint: str
    ddl: str
    liquibase_sql: str
    validation_sql: str


@dataclass(slots=True)
class TableApiResponse:
    status: int
    operation: str
    mode: str
    app_id: str
    table_name: str
    executed: bool
    message: str
    ddl: str
    script_artifact: Optional[ScriptArtifact] = None

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "status": self.status,
            "operation": self.operation,
            "mode": self.mode,
            "appId": self.app_id,
            "tableName": self.table_name,
            "executed": self.executed,
            "message": self.message,
            "ddl": self.ddl,
        }
        if self.script_artifact is not None:
            data["scriptArtifact"] = asdict(self.script_artifact)
        return data


class IdentifierValidator:
    """Validates SQL identifiers conservatively for safe script generation."""

    _IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

    @classmethod
    def require_valid(cls, identifier: str, label: str) -> str:
        value = identifier.strip()
        if not value or not cls._IDENTIFIER_PATTERN.fullmatch(value):
            raise ApiError(
                400,
                ErrorCode.VALIDATION_ERROR,
                f"Invalid {label}: '{identifier}'. Use letters, digits and underscore, and do not start with a digit.",
            )
        return value


class TableDdlService:
    """Service that models the requested table API behavior for execute/script modes."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def get_script_settings(self) -> Dict[str, Any]:
        return {
            "ddlExecuteEnabled": self.config.ddl_execute_enabled,
            "allowedModes": [mode.value for mode in OperationMode],
            "script": {
                "studio": self.config.script_studio,
                "release": self.config.script_release,
                "studioFolder": self.config.script_studio_folder,
                "grantProperty": self.config.script_grant_property,
                "serialRequired": True,
                "filePattern": "<NNN>-AAVA-<STUDIO>-<TABLE>-DDL.sql",
                "notes": [
                    "Script mode does not execute DDL.",
                    "Liquibase output includes one changeset per change.",
                    "Rollback, comments, validation, and select statements are included.",
                ],
            },
        }

    def create_table(self, request: TableCreateRequest) -> TableApiResponse:
        mode = self._parse_mode(request.mode)
        table_name = IdentifierValidator.require_valid(request.table_name, "table name")
        app_id = request.app_id.strip() or "unknown-app"
        if not request.columns:
            raise ApiError(400, ErrorCode.VALIDATION_ERROR, "At least one column is required for create.")

        columns = [self._normalize_column(column) for column in request.columns]
        ddl = self._build_create_ddl(table_name, columns)

        if mode is OperationMode.EXECUTE:
            self._ensure_execute_allowed()
            return TableApiResponse(
                status=200,
                operation=TableOperation.CREATE.value,
                mode=mode.value,
                app_id=app_id,
                table_name=table_name,
                executed=True,
                message="DDL execution mode accepted. DDL generated for downstream execution.",
                ddl=ddl,
            )

        artifact = self._build_create_script(app_id, table_name, columns, request.serial)
        return TableApiResponse(
            status=200,
            operation=TableOperation.CREATE.value,
            mode=mode.value,
            app_id=app_id,
            table_name=table_name,
            executed=False,
            message="Script mode selected. No DDL executed; Liquibase script generated.",
            ddl=ddl,
            script_artifact=artifact,
        )

    def alter_table(self, request: TableAlterRequest) -> TableApiResponse:
        mode = self._parse_mode(request.mode)
        table_name = IdentifierValidator.require_valid(request.table_name, "table name")
        app_id = request.app_id.strip() or "unknown-app"
        add_columns = [self._normalize_column(column) for column in request.add_columns]
        drop_columns = [IdentifierValidator.require_valid(name, "column name") for name in request.drop_columns]

        if not add_columns and not drop_columns:
            raise ApiError(400, ErrorCode.VALIDATION_ERROR, "Alter requires add_columns or drop_columns.")

        ddl_parts: List[str] = []
        ddl_parts.extend(self._build_alter_add_statements(table_name, add_columns))
        ddl_parts.extend(self._build_alter_drop_statements(table_name, drop_columns))
        ddl = "\n".join(ddl_parts)

        if mode is OperationMode.EXECUTE:
            self._ensure_execute_allowed()
            return TableApiResponse(
                status=200,
                operation=TableOperation.ALTER.value,
                mode=mode.value,
                app_id=app_id,
                table_name=table_name,
                executed=True,
                message="DDL execution mode accepted. DDL generated for downstream execution.",
                ddl=ddl,
            )

        artifact = self._build_alter_script(app_id, table_name, add_columns, drop_columns, request.serial)
        return TableApiResponse(
            status=200,
            operation=TableOperation.ALTER.value,
            mode=mode.value,
            app_id=app_id,
            table_name=table_name,
            executed=False,
            message="Script mode selected. No DDL executed; Liquibase script generated.",
            ddl=ddl,
            script_artifact=artifact,
        )

    def drop_table(self, request: TableDropRequest) -> TableApiResponse:
        mode = self._parse_mode(request.mode)
        table_name = IdentifierValidator.require_valid(request.table_name, "table name")
        app_id = request.app_id.strip() or "unknown-app"
        ddl = f"DROP TABLE {table_name};"

        if mode is OperationMode.EXECUTE:
            self._ensure_execute_allowed()
            return TableApiResponse(
                status=200,
                operation=TableOperation.DROP.value,
                mode=mode.value,
                app_id=app_id,
                table_name=table_name,
                executed=True,
                message="DDL execution mode accepted. DDL generated for downstream execution.",
                ddl=ddl,
            )

        artifact = self._build_drop_script(app_id, table_name, request.serial)
        return TableApiResponse(
            status=200,
            operation=TableOperation.DROP.value,
            mode=mode.value,
            app_id=app_id,
            table_name=table_name,
            executed=False,
            message="Script mode selected. No DDL executed; Liquibase script generated.",
            ddl=ddl,
            script_artifact=artifact,
        )

    def _parse_mode(self, mode: str) -> OperationMode:
        normalized = (mode or "").strip().lower()
        try:
            return OperationMode(normalized)
        except ValueError as exc:
            raise ApiError(400, ErrorCode.TABLE_SCRIPT_INVALID, f"Unsupported mode '{mode}'.") from exc

    def _ensure_execute_allowed(self) -> None:
        if not self.config.ddl_execute_enabled:
            raise ApiError(
                409,
                ErrorCode.TABLE_DDL_EXECUTE_DISABLED,
                "DDL execution is disabled by configuration.",
            )

    def _normalize_column(self, column: ColumnDefinition) -> ColumnDefinition:
        return ColumnDefinition(
            name=IdentifierValidator.require_valid(column.name, "column name"),
            type=column.type.strip(),
            nullable=column.nullable,
            default=column.default.strip() if column.default is not None else None,
        )

    def _build_column_sql(self, column: ColumnDefinition) -> str:
        pieces = [column.name, column.type]
        if not column.nullable:
            pieces.append("NOT NULL")
        if column.default is not None and column.default != "":
            pieces.append(f"DEFAULT {column.default}")
        return " ".join(pieces)

    def _build_create_ddl(self, table_name: str, columns: Sequence[ColumnDefinition]) -> str:
        cols = ",\n    ".join(self._build_column_sql(column) for column in columns)
        return f"CREATE TABLE {table_name} (\n    {cols}\n);"

    def _build_alter_add_statements(self, table_name: str, columns: Sequence[ColumnDefinition]) -> List[str]:
        return [f"ALTER TABLE {table_name} ADD COLUMN {self._build_column_sql(column)};" for column in columns]

    def _build_alter_drop_statements(self, table_name: str, drop_columns: Sequence[str]) -> List[str]:
        return [f"ALTER TABLE {table_name} DROP COLUMN {column};" for column in drop_columns]

    def _build_script_file_name(self, serial: Optional[int], table_name: str) -> str:
        if serial is None:
            raise ApiError(400, ErrorCode.VALIDATION_ERROR, "serial is required when mode=script.")
        if serial <= 0:
            raise ApiError(400, ErrorCode.VALIDATION_ERROR, "serial must be a positive integer.")
        return f"{serial}-AAVA-{self._sanitize_token(self.config.script_studio)}-{self._sanitize_token(table_name)}-DDL.sql"

    def _sanitize_token(self, value: str) -> str:
        sanitized = re.sub(r"[^A-Za-z0-9]+", "-", value.strip().upper()).strip("-")
        return sanitized or "UNKNOWN"

    def _build_header(self, title: str) -> List[str]:
        return [
            "--liquibase formatted sql",
            f"--comment {title}",
            f"--comment release={self.config.script_release}",
            f"--comment studioFolder={self.config.script_studio_folder}",
            f"--comment grantProperty={self.config.script_grant_property}",
            "",
        ]

    def _build_validation_block(self, table_name: str) -> str:
        return "\n".join(
            [
                "-- Validation",
                f"SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = '{table_name.lower()}';",
                f"SELECT * FROM {table_name} LIMIT 1;",
            ]
        )

    def _build_create_script(
        self,
        app_id: str,
        table_name: str,
        columns: Sequence[ColumnDefinition],
        serial: Optional[int],
    ) -> ScriptArtifact:
        ddl = self._build_create_ddl(table_name, columns)
        file_name = self._build_script_file_name(serial, table_name)
        changeset_id = f"{serial}-create-{table_name.lower()}"
        liquibase_lines = self._build_header(f"Create table {table_name} for app {app_id}")
        liquibase_lines.extend(
            [
                f"--changeset aava:{changeset_id} dbms:postgresql splitStatements:false endDelimiter:;",
                f"--comment Create table {table_name}",
                ddl,
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table_name} TO ${{{self.config.script_grant_property}}};",
                f"--rollback DROP TABLE IF EXISTS {table_name};",
                "",
                "-- Verification query",
                f"SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = '{table_name.lower()}' ORDER BY ordinal_position;",
                self._build_validation_block(table_name),
                "",
            ]
        )
        return ScriptArtifact(
            file_name=file_name,
            file_path_hint=f"{self.config.script_studio_folder}/{self.config.script_release}/{file_name}",
            ddl=ddl,
            liquibase_sql="\n".join(liquibase_lines),
            validation_sql=self._build_validation_block(table_name),
        )

    def _build_alter_script(
        self,
        app_id: str,
        table_name: str,
        add_columns: Sequence[ColumnDefinition],
        drop_columns: Sequence[str],
        serial: Optional[int],
    ) -> ScriptArtifact:
        file_name = self._build_script_file_name(serial, table_name)
        liquibase_lines = self._build_header(f"Alter table {table_name} for app {app_id}")
        ddl_parts: List[str] = []
        sequence = 1

        for column in add_columns:
            ddl_statement = f"ALTER TABLE {table_name} ADD COLUMN {self._build_column_sql(column)};"
            ddl_parts.append(ddl_statement)
            liquibase_lines.extend(
                [
                    f"--changeset aava:{serial}-alter-{table_name.lower()}-add-{sequence} dbms:postgresql splitStatements:false endDelimiter:;",
                    f"--comment Add column {column.name} to {table_name}",
                    ddl_statement,
                    f"--rollback ALTER TABLE {table_name} DROP COLUMN IF EXISTS {column.name};",
                    "",
                ]
            )
            sequence += 1

        for column_name in drop_columns:
            ddl_statement = f"ALTER TABLE {table_name} DROP COLUMN {column_name};"
            ddl_parts.append(ddl_statement)
            liquibase_lines.extend(
                [
                    f"--changeset aava:{serial}-alter-{table_name.lower()}-drop-{sequence} dbms:postgresql splitStatements:false endDelimiter:;",
                    f"--comment Drop column {column_name} from {table_name}",
                    ddl_statement,
                    f"--rollback -- Manual rollback required: re-add dropped column {column_name} with original type/default/nullability.",
                    "",
                ]
            )
            sequence += 1

        liquibase_lines.extend(
            [
                "-- Verification query",
                f"SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = '{table_name.lower()}' ORDER BY ordinal_position;",
                self._build_validation_block(table_name),
                "",
            ]
        )
        return ScriptArtifact(
            file_name=file_name,
            file_path_hint=f"{self.config.script_studio_folder}/{self.config.script_release}/{file_name}",
            ddl="\n".join(ddl_parts),
            liquibase_sql="\n".join(liquibase_lines),
            validation_sql=self._build_validation_block(table_name),
        )

    def _build_drop_script(self, app_id: str, table_name: str, serial: Optional[int]) -> ScriptArtifact:
        ddl = f"DROP TABLE {table_name};"
        file_name = self._build_script_file_name(serial, table_name)
        changeset_id = f"{serial}-drop-{table_name.lower()}"
        liquibase_lines = self._build_header(f"Drop table {table_name} for app {app_id}")
        liquibase_lines.extend(
            [
                f"--changeset aava:{changeset_id} dbms:postgresql splitStatements:false endDelimiter:;",
                f"--comment Drop table {table_name}",
                ddl,
                f"--rollback -- Manual rollback required: recreate table {table_name} with original full definition before deployment rollback.",
                "",
                "-- Verification query",
                f"SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = '{table_name.lower()}';",
                self._build_validation_block(table_name),
                "",
            ]
        )
        return ScriptArtifact(
            file_name=file_name,
            file_path_hint=f"{self.config.script_studio_folder}/{self.config.script_release}/{file_name}",
            ddl=ddl,
            liquibase_sql="\n".join(liquibase_lines),
            validation_sql=self._build_validation_block(table_name),
        )


def _parse_json_list(raw: Optional[str], field_name: str) -> List[Any]:
    if raw is None:
        return []
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ApiError(400, ErrorCode.VALIDATION_ERROR, f"Invalid JSON for {field_name}: {exc.msg}") from exc
    if not isinstance(value, list):
        raise ApiError(400, ErrorCode.VALIDATION_ERROR, f"{field_name} must be a JSON array.")
    return value


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate table DDL or Liquibase script artifacts.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("script-settings", help="Return script settings for the UI.")

    create_parser = subparsers.add_parser("create", help="Create table DDL/script.")
    create_parser.add_argument("--app-id", required=True)
    create_parser.add_argument("--table", required=True)
    create_parser.add_argument("--columns", required=True, help="JSON array of columns.")
    create_parser.add_argument("--mode", default="execute")
    create_parser.add_argument("--serial", type=int)

    alter_parser = subparsers.add_parser("alter", help="Alter table DDL/script.")
    alter_parser.add_argument("--app-id", required=True)
    alter_parser.add_argument("--table", required=True)
    alter_parser.add_argument("--add-columns", help="JSON array of columns to add.")
    alter_parser.add_argument("--drop-columns", help="JSON array of column names to drop.")
    alter_parser.add_argument("--mode", default="execute")
    alter_parser.add_argument("--serial", type=int)

    drop_parser = subparsers.add_parser("drop", help="Drop table DDL/script.")
    drop_parser.add_argument("--app-id", required=True)
    drop_parser.add_argument("--table", required=True)
    drop_parser.add_argument("--mode", default="execute")
    drop_parser.add_argument("--serial", type=int)

    return parser


def _print_json(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2))


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_cli_parser()
    args = parser.parse_args(argv)
    service = TableDdlService(AppConfig.from_env())

    try:
        if args.command == "script-settings":
            _print_json(service.get_script_settings())
            return 0

        if args.command == "create":
            columns_raw = _parse_json_list(args.columns, "columns")
            request = TableCreateRequest(
                app_id=args.app_id,
                table_name=args.table,
                columns=[ColumnDefinition.from_dict(item) for item in columns_raw],
                mode=args.mode,
                serial=args.serial,
            )
            _print_json(service.create_table(request).to_dict())
            return 0

        if args.command == "alter":
            add_columns_raw = _parse_json_list(args.add_columns, "add-columns")
            drop_columns_raw = _parse_json_list(args.drop_columns, "drop-columns")
            request = TableAlterRequest(
                app_id=args.app_id,
                table_name=args.table,
                add_columns=[ColumnDefinition.from_dict(item) for item in add_columns_raw],
                drop_columns=[str(item) for item in drop_columns_raw],
                mode=args.mode,
                serial=args.serial,
            )
            _print_json(service.alter_table(request).to_dict())
            return 0

        if args.command == "drop":
            request = TableDropRequest(
                app_id=args.app_id,
                table_name=args.table,
                mode=args.mode,
                serial=args.serial,
            )
            _print_json(service.drop_table(request).to_dict())
            return 0

        raise ApiError(400, ErrorCode.VALIDATION_ERROR, f"Unsupported command: {args.command}")
    except ApiError as error:
        _print_json(error.to_dict())
        return 1


if __name__ == "__main__":
    sys.exit(main())

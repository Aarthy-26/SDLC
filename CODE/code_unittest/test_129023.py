# Coverage Status: NOT MEASURED | ESTIMATE Line Coverage: 88% | ESTIMATE Branch Coverage: 84%

import importlib.util
import json
import pathlib
from typing import Any

import pytest

MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "Code_Output_New" / "129023.py"
spec = importlib.util.spec_from_file_location("story_129023", MODULE_PATH)
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

AppConfig = module.AppConfig
ApiError = module.ApiError
ColumnDefinition = module.ColumnDefinition
ErrorCode = module.ErrorCode
IdentifierValidator = module.IdentifierValidator
OperationMode = module.OperationMode
ScriptArtifact = module.ScriptArtifact
TableAlterRequest = module.TableAlterRequest
TableCreateRequest = module.TableCreateRequest
TableDropRequest = module.TableDropRequest
TableDdlService = module.TableDdlService
TableOperation = module.TableOperation
_parse_json_list = module._parse_json_list
_build_cli_parser = module._build_cli_parser
main = module.main


def build_service(*, ddl_execute_enabled: bool = True) -> Any:
    return TableDdlService(AppConfig(ddl_execute_enabled=ddl_execute_enabled))


def test_app_config_read_bool_env_and_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_TABLE_DDL_EXECUTE_ENABLED", "yes")
    monkeypatch.setenv("APP_TABLE_SCRIPT_STUDIO", "dpai-lab")
    monkeypatch.setenv("APP_TABLE_SCRIPT_RELEASE", "R2030.2")
    monkeypatch.setenv("APP_TABLE_SCRIPT_STUDIO_FOLDER", "22-LAB")
    monkeypatch.setenv("APP_TABLE_SCRIPT_GRANT_PROPERTY", "synthetic_user")

    config = AppConfig.from_env()

    assert config.ddl_execute_enabled is True
    assert config.script_studio == "dpai-lab"
    assert config.script_release == "R2030.2"
    assert config.script_studio_folder == "22-LAB"
    assert config.script_grant_property == "synthetic_user"
    assert AppConfig._read_bool_env("APP_TABLE_DDL_EXECUTE_ENABLED", False) is True
    monkeypatch.setenv("APP_TABLE_DDL_EXECUTE_ENABLED", "off")
    assert AppConfig._read_bool_env("APP_TABLE_DDL_EXECUTE_ENABLED", True) is False


def test_api_error_and_response_to_dict_serialization() -> None:
    error = ApiError(400, ErrorCode.VALIDATION_ERROR, "bad input")
    artifact = ScriptArtifact(
        file_name="101-AAVA-DPAI-USERS-DDL.sql",
        file_path_hint="11-DPAI-Platform/R2026.1/101-AAVA-DPAI-USERS-DDL.sql",
        ddl="CREATE TABLE users (id BIGINT);",
        liquibase_sql="--liquibase formatted sql",
        validation_sql="SELECT 1;",
    )
    response = module.TableApiResponse(
        status=200,
        operation="create",
        mode="script",
        app_id="app1",
        table_name="users",
        executed=False,
        message="ok",
        ddl="CREATE TABLE users (id BIGINT);",
        script_artifact=artifact,
    )

    assert error.to_dict() == {
        "status": 400,
        "errorCode": "VALIDATION_ERROR",
        "message": "bad input",
    }
    payload = response.to_dict()
    assert payload["scriptArtifact"]["file_name"] == "101-AAVA-DPAI-USERS-DDL.sql"
    assert payload["executed"] is False


@pytest.mark.parametrize(
    ("payload", "expected_nullable", "expected_default"),
    [
        ({"name": "id", "type": "BIGINT", "nullable": False}, False, None),
        ({"name": "flag", "type": "BOOLEAN", "nullable": 0, "default": 1}, False, "1"),
        ({"name": "note", "type": "TEXT"}, True, None),
    ],
)
def test_column_definition_from_dict_valid_cases(
    payload: dict[str, Any], expected_nullable: bool, expected_default: str | None
) -> None:
    column = ColumnDefinition.from_dict(payload)

    assert column.name == str(payload["name"]).strip()
    assert column.type == str(payload["type"]).strip()
    assert column.nullable is expected_nullable
    assert column.default == expected_default


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": "", "type": "BIGINT"},
        {"name": "id", "type": ""},
    ],
)
def test_column_definition_from_dict_rejects_missing_required_fields(payload: dict[str, Any]) -> None:
    with pytest.raises(ApiError) as exc:
        ColumnDefinition.from_dict(payload)

    assert exc.value.error_code == ErrorCode.VALIDATION_ERROR


@pytest.mark.parametrize(
    ("identifier", "label"),
    [("users", "table name"), ("_events_2026", "column name")],
)
def test_identifier_validator_accepts_safe_identifiers(identifier: str, label: str) -> None:
    assert IdentifierValidator.require_valid(identifier, label) == identifier


@pytest.mark.parametrize("identifier", ["", "9users", "user-name", "user name"])
def test_identifier_validator_rejects_invalid_identifiers(identifier: str) -> None:
    with pytest.raises(ApiError) as exc:
        IdentifierValidator.require_valid(identifier, "table name")

    assert exc.value.error_code == ErrorCode.VALIDATION_ERROR


def test_get_script_settings_returns_configured_metadata() -> None:
    service = TableDdlService(
        AppConfig(
            ddl_execute_enabled=False,
            script_studio="StudioX",
            script_release="R9",
            script_studio_folder="FolderX",
            script_grant_property="synthetic_role",
        )
    )

    settings = service.get_script_settings()

    assert settings["ddlExecuteEnabled"] is False
    assert settings["allowedModes"] == ["execute", "script"]
    assert settings["script"]["studio"] == "StudioX"
    assert settings["script"]["serialRequired"] is True


@pytest.mark.parametrize("raw_mode", ["execute", " EXECUTE ", "script", " Script "])
def test_parse_mode_accepts_supported_values(raw_mode: str) -> None:
    service = build_service()
    parsed = service._parse_mode(raw_mode)
    assert parsed in {OperationMode.EXECUTE, OperationMode.SCRIPT}


def test_parse_mode_rejects_unsupported_value() -> None:
    service = build_service()
    with pytest.raises(ApiError) as exc:
        service._parse_mode("preview")
    assert exc.value.error_code == ErrorCode.TABLE_SCRIPT_INVALID


def test_create_table_execute_happy_path() -> None:
    service = build_service()
    request = TableCreateRequest(
        app_id=" app1 ",
        table_name="users",
        columns=[
            ColumnDefinition(name="id", type="BIGINT", nullable=False),
            ColumnDefinition(name="email", type="VARCHAR(255)", nullable=False, default=" 'na@example.test' "),
        ],
        mode="execute",
    )

    response = service.create_table(request)

    assert response.status == 200
    assert response.operation == TableOperation.CREATE.value
    assert response.executed is True
    assert response.script_artifact is None
    assert "CREATE TABLE users" in response.ddl
    assert "email VARCHAR(255) NOT NULL DEFAULT 'na@example.test'" in response.ddl


def test_create_table_script_generates_liquibase_artifact_and_unknown_app_fallback() -> None:
    service = build_service()
    request = TableCreateRequest(
        app_id="   ",
        table_name="users",
        columns=[ColumnDefinition(name="id", type="BIGINT", nullable=False)],
        mode="script",
        serial=101,
    )

    response = service.create_table(request)

    assert response.executed is False
    assert response.app_id == "unknown-app"
    assert response.script_artifact is not None
    assert response.script_artifact.file_name == "101-AAVA-DPAI-USERS-DDL.sql"
    assert "--liquibase formatted sql" in response.script_artifact.liquibase_sql
    assert "--rollback DROP TABLE IF EXISTS users;" in response.script_artifact.liquibase_sql
    assert "SELECT * FROM users LIMIT 1;" in response.script_artifact.validation_sql


def test_create_table_rejects_empty_columns() -> None:
    service = build_service()
    with pytest.raises(ApiError) as exc:
        service.create_table(TableCreateRequest(app_id="app1", table_name="users", columns=[], mode="execute"))
    assert exc.value.error_code == ErrorCode.VALIDATION_ERROR


def test_create_table_execute_blocked_when_disabled() -> None:
    service = build_service(ddl_execute_enabled=False)
    with pytest.raises(ApiError) as exc:
        service.create_table(
            TableCreateRequest(
                app_id="app1",
                table_name="users",
                columns=[ColumnDefinition(name="id", type="BIGINT")],
                mode="execute",
            )
        )
    assert exc.value.status_code == 409
    assert exc.value.error_code == ErrorCode.TABLE_DDL_EXECUTE_DISABLED


@pytest.mark.parametrize("serial", [None, 0, -1])
def test_script_mode_file_name_requires_positive_serial(serial: int | None) -> None:
    service = build_service()
    with pytest.raises(ApiError) as exc:
        service._build_script_file_name(serial, "users")
    assert exc.value.error_code == ErrorCode.VALIDATION_ERROR


def test_alter_table_execute_with_add_and_drop_columns() -> None:
    service = build_service()
    request = TableAlterRequest(
        app_id="app1",
        table_name="users",
        add_columns=[ColumnDefinition(name="age", type="INTEGER", nullable=True, default=" 18 ")],
        drop_columns=["legacy_code"],
        mode="execute",
    )

    response = service.alter_table(request)

    assert response.executed is True
    assert "ALTER TABLE users ADD COLUMN age INTEGER DEFAULT 18;" in response.ddl
    assert "ALTER TABLE users DROP COLUMN legacy_code;" in response.ddl


def test_alter_table_script_builds_multiple_changesets() -> None:
    service = build_service()
    request = TableAlterRequest(
        app_id="app1",
        table_name="users",
        add_columns=[ColumnDefinition(name="age", type="INTEGER", nullable=False)],
        drop_columns=["temp_col"],
        mode="script",
        serial=102,
    )

    response = service.alter_table(request)
    artifact = response.script_artifact

    assert artifact is not None
    assert "--changeset aava:102-alter-users-add-1" in artifact.liquibase_sql
    assert "--changeset aava:102-alter-users-drop-2" in artifact.liquibase_sql
    assert "Manual rollback required" in artifact.liquibase_sql
    assert artifact.file_path_hint.endswith("102-AAVA-DPAI-USERS-DDL.sql")


def test_alter_table_requires_at_least_one_change() -> None:
    service = build_service()
    with pytest.raises(ApiError) as exc:
        service.alter_table(TableAlterRequest(app_id="app1", table_name="users", mode="script", serial=100))
    assert exc.value.error_code == ErrorCode.VALIDATION_ERROR


def test_drop_table_execute_and_script_paths() -> None:
    service = build_service()

    execute_response = service.drop_table(TableDropRequest(app_id="app1", table_name="users", mode="execute"))
    script_response = service.drop_table(TableDropRequest(app_id="app1", table_name="users", mode="script", serial=103))

    assert execute_response.executed is True
    assert execute_response.ddl == "DROP TABLE users;"
    assert script_response.executed is False
    assert script_response.script_artifact is not None
    assert "--changeset aava:103-drop-users" in script_response.script_artifact.liquibase_sql


def test_normalize_column_and_helper_builders_cover_defaults_and_sanitization() -> None:
    service = TableDdlService(
        AppConfig(
            script_studio="dpai studio",
            script_release="R2026.1",
            script_studio_folder="11-DPAI-Platform",
            script_grant_property="grant_user",
        )
    )
    normalized = service._normalize_column(ColumnDefinition(name=" amount ", type=" NUMERIC(10,2) ", nullable=False, default=" 0 "))

    assert normalized.name == "amount"
    assert normalized.type == "NUMERIC(10,2)"
    assert normalized.default == "0"
    assert service._build_column_sql(normalized) == "amount NUMERIC(10,2) NOT NULL DEFAULT 0"
    assert service._sanitize_token("  dpai studio  ") == "DPAI-STUDIO"
    assert service._sanitize_token("***") == "UNKNOWN"
    assert service._build_header("Synthetic title")[0] == "--liquibase formatted sql"
    assert "table_name = 'users'" in service._build_validation_block("Users")


def test_parse_json_list_handles_none_valid_invalid_json_and_non_array() -> None:
    assert _parse_json_list(None, "columns") == []
    assert _parse_json_list('[1, 2, 3]', "columns") == [1, 2, 3]

    with pytest.raises(ApiError) as invalid_json:
        _parse_json_list('{bad', "columns")
    assert invalid_json.value.error_code == ErrorCode.VALIDATION_ERROR

    with pytest.raises(ApiError) as non_array:
        _parse_json_list('{"a": 1}', "columns")
    assert non_array.value.error_code == ErrorCode.VALIDATION_ERROR


def test_build_cli_parser_requires_command_and_exposes_expected_subcommands() -> None:
    parser = _build_cli_parser()

    with pytest.raises(SystemExit):
        parser.parse_args([])

    parsed = parser.parse_args(["create", "--app-id", "app1", "--table", "users", "--columns", "[]"])
    assert parsed.command == "create"
    assert parsed.mode == "execute"


def test_main_script_settings_and_create_success_output(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["script-settings"])
    assert exit_code == 0
    settings_payload = json.loads(capsys.readouterr().out)
    assert settings_payload["script"]["filePattern"] == "<NNN>-AAVA-<STUDIO>-<TABLE>-DDL.sql"

    create_exit = main(
        [
            "create",
            "--app-id",
            "app1",
            "--table",
            "users",
            "--columns",
            '[{"name":"id","type":"BIGINT","nullable":false}]',
            "--mode",
            "script",
            "--serial",
            "101",
        ]
    )
    assert create_exit == 0
    create_payload = json.loads(capsys.readouterr().out)
    assert create_payload["operation"] == "create"
    assert create_payload["scriptArtifact"]["file_name"] == "101-AAVA-DPAI-USERS-DDL.sql"


def test_main_alter_drop_and_error_paths(capsys: pytest.CaptureFixture[str]) -> None:
    alter_exit = main(
        [
            "alter",
            "--app-id",
            "app1",
            "--table",
            "users",
            "--add-columns",
            '[{"name":"age","type":"INTEGER","nullable":true}]',
            "--drop-columns",
            '["legacy_code"]',
            "--mode",
            "script",
            "--serial",
            "102",
        ]
    )
    assert alter_exit == 0
    alter_payload = json.loads(capsys.readouterr().out)
    assert alter_payload["operation"] == "alter"
    assert "ALTER TABLE users ADD COLUMN age INTEGER;" in alter_payload["ddl"]

    drop_exit = main(["drop", "--app-id", "app1", "--table", "users", "--mode", "execute"])
    assert drop_exit == 0
    drop_payload = json.loads(capsys.readouterr().out)
    assert drop_payload["operation"] == "drop"
    assert drop_payload["executed"] is True

    error_exit = main(["create", "--app-id", "app1", "--table", "bad-name", "--columns", '[{"name":"id","type":"BIGINT"}]'])
    assert error_exit == 1
    error_payload = json.loads(capsys.readouterr().out)
    assert error_payload["errorCode"] == "VALIDATION_ERROR"

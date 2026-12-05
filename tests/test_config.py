import os

import pytest

from epower import config
from epower.config import (
    ACCOUNT_ID_ENV,
    ACCOUNT_PASS_ENV,
    APP_PRIVATE_KEY_ENV,
    AREA_ENV,
    BUILDING_ENV,
    DEFAULT_SYS_ID,
    FLOOR_ENV,
    METER_ID_ENV,
    ROOM_ENV,
    CliOptions,
    credentials_from_env,
    data_dir,
    find_env_file,
    load_environment,
    parse_floor,
    resolve_target,
)
from epower.errors import ConfigError


def test_credentials_require_account_and_password():
    with pytest.raises(ConfigError):
        credentials_from_env({})
    with pytest.raises(ConfigError):
        credentials_from_env({ACCOUNT_ID_ENV: "user"})


def test_credentials_accept_a_private_key_without_a_password():
    credentials = credentials_from_env({APP_PRIVATE_KEY_ENV: "key"})
    assert credentials.app_private_key == "key"
    assert credentials.account_pass == ""
    assert credentials.sys_id == DEFAULT_SYS_ID


def test_credentials_reject_a_password_without_an_account():
    with pytest.raises(ConfigError):
        credentials_from_env({ACCOUNT_PASS_ENV: "secret"})


def test_credentials_default_sys_id():
    credentials = credentials_from_env(
        {ACCOUNT_ID_ENV: "user", ACCOUNT_PASS_ENV: "secret"}
    )
    assert credentials.sys_id == DEFAULT_SYS_ID
    assert credentials.account_id == "user"
    assert credentials.account_pass == "secret"


def test_meter_id_from_cli_wins_over_env():
    options = CliOptions(meter_id="cli-meter")
    target = resolve_target(options, {METER_ID_ENV: "env-meter"})
    assert target is not None
    assert target.meter_id == "cli-meter"
    assert target.uses_meter_id


def test_meter_id_from_env():
    target = resolve_target(CliOptions(), {METER_ID_ENV: "env-meter"})
    assert target is not None
    assert target.meter_id == "env-meter"


def test_partial_cli_room_raises_config_error():
    partial = CliOptions(area="0004", building="B", floor=1)
    with pytest.raises(ConfigError):
        resolve_target(partial, {})


def test_cli_room_beats_the_env_meter_id():
    options = CliOptions(area="0004", building="B", floor=2, room="R")
    target = resolve_target(options, {METER_ID_ENV: "env-meter"})
    assert target is not None
    assert target.uses_meter_id is False
    assert target.room_name == "R"


def test_cli_room_fills_missing_fields_from_env():
    options = CliOptions(building="CliBuilding")
    env = {
        AREA_ENV: "0004",
        FLOOR_ENV: "3",
        ROOM_ENV: "EnvRoom",
        METER_ID_ENV: "env-meter",
    }
    target = resolve_target(options, env)
    assert target is not None
    assert target.building_name == "CliBuilding"
    assert (target.area_id, target.floor, target.room_name) == ("0004", 3, "EnvRoom")


def test_cli_room_wins_over_the_same_field_in_env():
    options = CliOptions(building="CliBuilding")
    env = {
        AREA_ENV: "0004",
        BUILDING_ENV: "EnvBuilding",
        FLOOR_ENV: "1",
        ROOM_ENV: "R",
    }
    target = resolve_target(options, env)
    assert target is not None
    assert target.building_name == "CliBuilding"


def test_cli_room_rejects_a_bad_env_floor():
    options = CliOptions(room="R")
    env = {AREA_ENV: "0004", BUILDING_ENV: "B", FLOOR_ENV: "three"}
    with pytest.raises(ConfigError):
        resolve_target(options, env)


def test_env_meter_id_beats_the_env_room():
    env = {
        METER_ID_ENV: "env-meter",
        AREA_ENV: "0004",
        BUILDING_ENV: "B",
        FLOOR_ENV: "1",
        ROOM_ENV: "R",
    }
    target = resolve_target(CliOptions(), env)
    assert target is not None
    assert target.meter_id == "env-meter"


def test_cli_meter_id_beats_the_cli_room():
    options = CliOptions(
        meter_id="cli-meter", area="0004", building="B", floor=1, room="R"
    )
    target = resolve_target(options, {})
    assert target is not None
    assert target.meter_id == "cli-meter"


def test_room_from_cli():
    options = CliOptions(area="0004", building="B", floor=2, room="R")
    target = resolve_target(options, {})
    assert target is not None
    assert (target.area_id, target.building_name, target.floor, target.room_name) == (
        "0004",
        "B",
        2,
        "R",
    )


def test_room_from_env():
    env = {
        AREA_ENV: "0004",
        BUILDING_ENV: "B",
        FLOOR_ENV: "3",
        ROOM_ENV: "R",
    }
    target = resolve_target(CliOptions(), env)
    assert target is not None
    assert target.floor == 3


def test_room_env_rejects_bad_floor():
    env = {
        AREA_ENV: "0004",
        BUILDING_ENV: "B",
        FLOOR_ENV: "three",
        ROOM_ENV: "R",
    }
    with pytest.raises(ConfigError):
        resolve_target(CliOptions(), env)


def test_no_target_returns_none():
    assert resolve_target(CliOptions(), {}) is None


def test_parse_floor_error_message():
    with pytest.raises(ConfigError):
        parse_floor("0x1")


def test_find_env_file_prefers_an_explicit_path(tmp_path):
    explicit = str(tmp_path / "custom.env")
    assert find_env_file(explicit) == os.path.abspath(explicit)


def test_find_env_file_walks_up_from_the_cwd(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("X=1", encoding="utf-8")
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    assert find_env_file() == str(env_file)


def test_find_env_file_falls_back_to_the_source_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "find_dotenv", lambda **_kwargs: "")
    root = tmp_path / "repo"
    root.mkdir()
    (root / ".env").write_text("X=1", encoding="utf-8")
    monkeypatch.setattr(config, "project_root", lambda: root)
    assert find_env_file() == str(root / ".env")


def test_find_env_file_returns_none_without_a_file(monkeypatch):
    monkeypatch.setattr(config, "find_dotenv", lambda **_kwargs: "")
    monkeypatch.setattr(config, "project_root", lambda: None)
    assert find_env_file() is None


def test_load_environment_sets_missing_variables(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("CCNU_TEST_LOADED=yes", encoding="utf-8")
    monkeypatch.delenv("CCNU_TEST_LOADED", raising=False)
    try:
        assert load_environment(str(env_file)) == str(env_file)
        assert os.environ["CCNU_TEST_LOADED"] == "yes"
    finally:
        os.environ.pop("CCNU_TEST_LOADED", None)


def test_load_environment_keeps_the_real_environment(tmp_path, monkeypatch):
    env_file = tmp_path / "custom.env"
    env_file.write_text("CCNU_TEST_LOADED=file", encoding="utf-8")
    monkeypatch.setenv("CCNU_TEST_LOADED", "real")
    load_environment(str(env_file))
    assert os.environ["CCNU_TEST_LOADED"] == "real"


def test_the_low_balance_threshold_has_one_source():
    from epower import report, widget

    assert widget.LOW_BALANCE_THRESHOLD_RMB is config.LOW_BALANCE_THRESHOLD_RMB
    assert not hasattr(report, "LOW_BALANCE_THRESHOLD_RMB")


def test_log_level_maps_names_and_rejects_other_attributes():
    import logging

    assert config.log_level("debug") == logging.DEBUG
    assert config.log_level("WARNING") == logging.WARNING
    for name in ("root", "basicconfig", "", "10"):
        assert config.log_level(name) == logging.WARNING


def test_data_dir_uses_a_writable_candidate(tmp_path):
    candidate = tmp_path / "reports"
    assert data_dir(str(candidate)) == str(candidate)
    assert candidate.is_dir()


def test_data_dir_falls_back_to_local_appdata(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    result = data_dir(str(blocker / "output"))
    assert result == str(tmp_path / "appdata" / "ccnu-epower")
    assert os.path.isdir(result)

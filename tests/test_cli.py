import json
import logging
import os

import pytest

from epower import cli
from epower.config import METER_ID_ENV, Credentials, Target

PAY_TEMPLATE = "https://pay.example/{meter_id}/{room_name}"


def sample_report():
    return {
        "query_time": "2025-07-11 12:00:00 CST",
        "query_time_iso": "2025-07-11T12:00:00+08:00",
        "location": {"meter_id": "meter"},
        "balance": {
            "remain_money": 5.0,
            "yesterday_usage_kwh": None,
            "yesterday_charge": None,
            "meter_status": "",
            "last_read_time": "",
            "raw": {},
        },
        "daily_usage": [],
        "monthly_bills": [],
        "recharge_history": [],
        "errors": [],
    }


def test_missing_credentials_exits_with_one(monkeypatch):
    monkeypatch.setattr(cli, "load_environment", lambda explicit=None: None)
    monkeypatch.delenv("CCNU_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CCNU_ACCOUNT_PASS", raising=False)
    assert cli.main([]) == 1


def test_missing_target_exits_with_one(monkeypatch):
    monkeypatch.setattr(cli, "load_environment", lambda explicit=None: None)
    monkeypatch.setattr(
        cli, "credentials_from_env", lambda env=None: Credentials("999", "u", "p")
    )
    monkeypatch.delenv(METER_ID_ENV, raising=False)
    monkeypatch.delenv("CCNU_AREA", raising=False)
    assert cli.main([]) == 1


def test_success_writes_report(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "load_environment", lambda explicit=None: None)
    monkeypatch.setattr(
        cli, "credentials_from_env", lambda env=None: Credentials("999", "u", "p")
    )
    monkeypatch.setattr(cli, "query", lambda credentials, target: sample_report())
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv(METER_ID_ENV, "meter")

    assert cli.main([]) == 0
    payload = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert payload["location"]["meter_id"] == "meter"


def test_query_failure_exits_with_one(monkeypatch):
    monkeypatch.setattr(cli, "load_environment", lambda explicit=None: None)
    monkeypatch.setattr(
        cli, "credentials_from_env", lambda env=None: Credentials("999", "u", "p")
    )

    def fail(credentials, target):
        raise cli.CCNUEWError("boom")

    monkeypatch.setattr(cli, "query", fail)
    monkeypatch.setenv(METER_ID_ENV, "meter")
    assert cli.main([]) == 1


def write_cached_report(directory, meter_id="old"):
    (directory / "latest.json").write_text(
        json.dumps({"location": {"meter_id": meter_id, "room_name": "老房间"}}),
        encoding="utf-8",
    )


def test_pay_url_uses_the_explicit_target(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "pay_url_from_env", lambda: PAY_TEMPLATE)
    write_cached_report(tmp_path)
    url = cli.pay_url_for(Target(meter_id="new", room_name="新房间"))
    assert "new" in url
    assert "old" not in url


def test_pay_url_falls_back_to_the_last_report(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "pay_url_from_env", lambda: PAY_TEMPLATE)
    write_cached_report(tmp_path)
    assert "old" in cli.pay_url_for(None)


def test_write_report_leaves_no_temporary_file(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    path = cli.write_report(sample_report())
    payload = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert payload["location"]["meter_id"] == "meter"
    assert path == os.path.join(str(tmp_path), "latest.json")
    assert os.listdir(tmp_path) == ["latest.json"]


def test_write_report_keeps_the_old_file_when_writing_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    old = tmp_path / "latest.json"
    old.write_text("old", encoding="utf-8")

    def boom(report):
        raise ValueError("boom")

    monkeypatch.setattr(cli, "generate_json", boom)
    with pytest.raises(ValueError):
        cli.write_report(sample_report())
    assert old.read_text(encoding="utf-8") == "old"
    assert os.listdir(tmp_path) == ["latest.json"]


def test_open_url_rejects_a_non_http_scheme(monkeypatch):
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url))
    with pytest.raises(cli.ConfigError):
        cli.open_url("file:///C:/Windows/System32/calc.exe")
    assert opened == []


def test_pay_page_reports_a_rejected_scheme(monkeypatch, capsys):
    monkeypatch.setattr(cli, "pay_url_for", lambda target: "file:///etc/passwd")
    monkeypatch.setattr(cli, "resolve_target", lambda options: Target(meter_id="m"))
    assert cli.pay_page(cli.CliOptions()) == 1
    assert "http" in capsys.readouterr().out


EXTRAS_TEMPLATE = "https://pay.example/{meter_id}/{area_name}/{room_id}"


def write_location(directory, **location):
    (directory / "latest.json").write_text(
        json.dumps({"location": location}), encoding="utf-8"
    )


def test_pay_url_fills_report_fields_for_the_same_meter(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "pay_url_from_env", lambda: EXTRAS_TEMPLATE)
    write_location(tmp_path, meter_id="m", area_name="East", room_id="RID-1")
    assert cli.pay_url_for(Target(meter_id="m")) == ("https://pay.example/m/East/RID-1")


def test_pay_url_fills_report_fields_for_the_same_room(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "pay_url_from_env", lambda: EXTRAS_TEMPLATE)
    write_location(
        tmp_path,
        meter_id="m",
        area_name="East",
        room_id="RID-1",
        area_id="0004",
        building_name="Building",
        floor=3,
        room_name="301",
    )
    target = Target(area_id="0004", building_name="Building", floor=3, room_name="301")
    assert cli.pay_url_for(target).endswith("/East/RID-1")


def test_pay_url_keeps_placeholders_for_another_room(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "pay_url_from_env", lambda: EXTRAS_TEMPLATE)
    write_location(
        tmp_path,
        meter_id="old",
        area_name="West",
        room_id="OLD-1",
        area_id="0001",
        building_name="Old",
        floor=1,
        room_name="101",
    )
    target = Target(area_id="0004", building_name="New", floor=3, room_name="301")
    url = cli.pay_url_for(target)
    assert url == "https://pay.example/{meter_id}/{area_name}/{room_id}"
    assert "West" not in url
    assert "OLD-1" not in url


def test_pay_url_skips_unknown_report_fields(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "pay_url_from_env", lambda: EXTRAS_TEMPLATE)
    write_location(tmp_path, meter_id="m", area_name="-", room_id="-")
    assert cli.pay_url_for(Target(meter_id="m")) == (
        "https://pay.example/m/{area_name}/{room_id}"
    )


def test_setup_logging_maps_a_non_level_name_to_warning(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        cli.logging, "basicConfig", lambda **options: captured.update(options)
    )
    monkeypatch.setenv(cli.LOG_LEVEL_ENV, "root")
    cli.setup_logging()
    assert captured["level"] == logging.WARNING


def test_setup_logging_accepts_a_level_name(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        cli.logging, "basicConfig", lambda **options: captured.update(options)
    )
    monkeypatch.setenv(cli.LOG_LEVEL_ENV, "debug")
    cli.setup_logging()
    assert captured["level"] == logging.DEBUG


def test_output_dir_uses_the_override(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUTPUT_DIR", str(tmp_path / "reports"))
    assert cli.output_dir() == str(tmp_path / "reports")
    assert (tmp_path / "reports").is_dir()


def test_main_forwards_the_env_file(monkeypatch):
    seen = []
    monkeypatch.setattr(
        cli, "load_environment", lambda explicit=None: seen.append(explicit)
    )

    def fail(env=None):
        raise cli.ConfigError("stop")

    monkeypatch.setattr(cli, "credentials_from_env", fail)
    assert cli.main(["--env-file", "custom.env"]) == 1
    assert seen == ["custom.env"]

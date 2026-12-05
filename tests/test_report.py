import json

import pytest

from epower.report import (
    format_kwh,
    format_money,
    format_value,
    generate_json,
)


def report():
    return {
        "query_time": "2025-07-11 12:00:00 CST",
        "query_time_iso": "2025-07-11T12:00:00+08:00",
        "location": {"meter_id": "m"},
        "balance": {
            "remain_money": 1.5,
            "yesterday_usage_kwh": 2.0,
            "yesterday_charge": 0.2,
            "meter_status": "online",
            "last_read_time": "2025-07-11 11:00:00",
            "raw": {"secret": "payload"},
        },
        "daily_usage": [{"dayValue": "1"}],
        "monthly_bills": [],
        "recharge_history": [],
        "errors": [],
    }


def test_generate_json_drops_raw_payload():
    payload = json.loads(generate_json(report()))
    assert "raw" not in payload["balance"]
    assert payload["balance"]["remain_money"] == 1.5
    assert payload["location"]["meter_id"] == "m"


def test_generate_json_refuses_non_finite_numbers():
    payload = report()
    payload["daily_usage"] = [{"dayValue": float("nan")}]
    with pytest.raises(ValueError):
        generate_json(payload)


def test_format_helpers():
    assert format_money(1.5) == "¥1.50"
    assert format_money(None) == "-"
    assert format_kwh(2) == "2.00 度"
    assert format_value("") == "-"
    assert format_value("x") == "x"


def test_generate_json_strips_the_recharge_identifiers():
    payload = report()
    payload["recharge_history"] = [
        {
            "orderTime": "2025-07-01 10:00:00",
            "orderMoney": "50",
            "orderState": "成功",
            "orderCashtype": "微信",
            "orderId": "secret-order",
            "orderTranJnl": "secret-jnl",
            "BankTradeID": "secret-bank",
            "orderUserID": "secret-user",
        }
    ]
    record = json.loads(generate_json(payload))["recharge_history"][0]
    assert record == {
        "orderTime": "2025-07-01 10:00:00",
        "orderMoney": "50",
        "orderState": "成功",
        "orderCashtype": "微信",
    }
    assert "secret" not in json.dumps(record, ensure_ascii=False)


def test_generate_json_ignores_junk_recharge_records():
    payload = report()
    payload["recharge_history"] = ["junk", {"orderMoney": "1"}]
    assert json.loads(generate_json(payload))["recharge_history"] == [
        {"orderMoney": "1"}
    ]


def test_generate_json_defaults_to_an_empty_recharge_history():
    payload = report()
    payload.pop("recharge_history")
    assert json.loads(generate_json(payload))["recharge_history"] == []

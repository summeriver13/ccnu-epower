from epower.config import DEFAULT_PAY_URL, PAY_URL_ENV, pay_url_from_env
from epower.widget import pay_url, pay_values

TEMPLATE = "https://pay.example/charge?room={room_name}&meter={meter_id}"


def test_pay_values_strings_every_field():
    values = pay_values({"room_name": "南1-101", "floor": 3, "meter_id": None})
    assert values["room_name"] == "南1-101"
    assert values["floor"] == "3"
    assert values["meter_id"] == ""


def test_pay_values_survives_an_empty_location():
    assert pay_values(None)["room_id"] == ""
    assert pay_values({})["building_name"] == ""


def test_pay_url_fills_and_quotes_the_placeholders():
    values = {"room_name": "南1-101", "meter_id": "1001.021943.1"}
    assert pay_url(TEMPLATE, values) == (
        "https://pay.example/charge?room=%E5%8D%971-101&meter=1001.021943.1"
    )


def test_pay_url_keeps_unknown_placeholders():
    assert pay_url("https://pay.example/{nope}", {}) == "https://pay.example/{nope}"


def test_pay_url_keeps_a_placeholder_without_a_value():
    assert pay_url(TEMPLATE, {"room_name": "南1-101"}) == (
        "https://pay.example/charge?room=%E5%8D%971-101&meter={meter_id}"
    )


def test_pay_url_is_empty_without_a_template():
    assert pay_url("", {"room_name": "南1-101"}) == ""
    assert pay_url("   ", {}) == ""


def test_pay_url_from_env_defaults_to_the_platform():
    assert pay_url_from_env({}) == DEFAULT_PAY_URL
    configured = "https://pay.example/{room_name}"
    assert pay_url_from_env({PAY_URL_ENV: configured}) == configured
    assert pay_url_from_env({PAY_URL_ENV: "  "}) == DEFAULT_PAY_URL

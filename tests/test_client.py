import json
import logging
import time
from datetime import datetime, timezone

import pytest
import requests

from epower import client
from epower.client import RateLimiter, parse_retry_after, retry_on_transient
from epower.errors import APIError, AuthError, NetworkError, ParseError


def test_retry_recovers_after_transient_error(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise NetworkError("boom")
        return "ok"

    assert retry_on_transient(flaky) == "ok"
    assert len(calls) == 3


def test_retry_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    def always_fail():
        raise NetworkError("boom")

    with pytest.raises(NetworkError):
        retry_on_transient(always_fail, max_retries=2)


def test_retry_does_not_retry_api_error(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    calls = []

    def fail():
        calls.append(1)
        raise APIError("bad code")

    with pytest.raises(APIError):
        retry_on_transient(fail)
    assert len(calls) == 1


def test_parse_retry_after():
    response = requests.Response()
    response.headers["Retry-After"] = "7"
    assert parse_retry_after(response) == 7.0
    assert parse_retry_after(None) == client.DEFAULT_RETRY_AFTER_SECONDS
    response.headers["Retry-After"] = "soon"
    assert parse_retry_after(response) == client.DEFAULT_RETRY_AFTER_SECONDS


def test_rate_limiter_sleeps(monkeypatch):
    slept = []
    monkeypatch.setattr(time, "sleep", slept.append)
    limiter = RateLimiter(min_interval=10.0)
    limiter.wait()
    limiter.wait()
    assert slept
    assert slept[0] > 0


def test_handle_429_raises_network_error(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    api = client.NewAPI(session=None, auth=None)  # type: ignore[arg-type]
    response = requests.Response()
    response.status_code = 429
    response.headers["Retry-After"] = "0"
    error = requests.HTTPError(response=response)
    with pytest.raises(NetworkError):
        api._handle_http_error(error, "ep", {}, retry_auth=False)


def test_handle_401_without_retry_raises_auth_error():
    api = client.NewAPI(session=None, auth=None)  # type: ignore[arg-type]
    response = requests.Response()
    response.status_code = 401
    error = requests.HTTPError(response=response)
    with pytest.raises(AuthError):
        api._handle_http_error(error, "ep", {}, retry_auth=False)


def payload_api(payload, calls=None):
    api = client.NewAPI(session=None, auth=None)  # type: ignore[arg-type]

    def request(endpoint, params):
        if calls is not None:
            calls.append(endpoint)
        return payload

    api.request = request  # type: ignore[method-assign]
    return api


@pytest.mark.parametrize("payload", [None, [], "ok", 3])
def test_check_code_rejects_a_non_object_payload(payload):
    with pytest.raises(ParseError):
        client.NewAPI._check_code(payload, "ep")


def test_check_code_accepts_an_object_payload():
    assert client.NewAPI._check_code({"Code": 0}, "ep") == {"Code": 0}


def test_balance_returns_empty_when_data_is_null():
    assert payload_api({"Code": 0, "Data": None}).get_balance("meter") == {}


def test_list_endpoints_return_empty_when_data_is_null():
    api = payload_api({"Code": 0, "Data": None})
    assert api.get_daily_usage("meter", "2025-7-1", "2025-7-2") == []
    assert api.get_monthly_bill("meter", "202505", "202507") == []
    assert api.get_recharge_history("meter") == []
    assert api.get_building_list("0004") == []
    assert api.get_room_list("B1", 3) == []


def test_list_endpoints_reject_a_non_list_field():
    api = payload_api({"Code": 0, "Data": {"DayValues": "nope"}})
    with pytest.raises(ParseError):
        api.get_daily_usage("meter", "2025-7-1", "2025-7-2")


def test_list_endpoints_reject_a_non_object_element():
    api = payload_api({"Code": 0, "Data": {"DayValues": ["nope"]}})
    with pytest.raises(ParseError) as excinfo:
        api.get_daily_usage("meter", "2025-7-1", "2025-7-2")
    assert "DayValues[0]" in str(excinfo.value)

    api = payload_api({"Code": 0, "Data": {"roomInfoList": [{"RoomNo": "101"}, 3]}})
    with pytest.raises(ParseError) as excinfo:
        api.get_room_list("B1", 3)
    assert "roomInfoList[1]" in str(excinfo.value)


def test_object_endpoints_reject_a_list_data():
    api = payload_api({"Code": 0, "Data": []})
    with pytest.raises(ParseError):
        api.get_room_meter_info("room")
    with pytest.raises(ParseError):
        api.get_balance("meter")


def test_area_list_is_cached():
    calls = []
    api = payload_api(
        {"Code": 0, "Data": {"areaInfoList": [{"AreaID": "0004"}]}}, calls
    )
    assert api.get_area_list() == [{"AreaID": "0004"}]
    assert api.get_area_list() == [{"AreaID": "0004"}]
    assert calls == ["v3/XINTF/GetAreaInfo"]


def test_retry_log_hides_the_login_credentials(caplog):
    def fail():
        raise requests.ConnectionError(
            "Max retries exceeded with url: "
            "https://example/v3/XINTFLg/SpecialSignIn"
            "?p1=user&p2=deadbeef&p3=999&t=1&s=cafebabe"
        )

    caplog.set_level(logging.WARNING, logger="ccnu_epower")
    with pytest.raises(requests.ConnectionError):
        retry_on_transient(fail, max_retries=1, base_delay=0.0)
    assert "p2=deadbeef" not in caplog.text
    assert "s=cafebabe" not in caplog.text
    assert "?<redacted>" in caplog.text


class FakeAuth:
    def __init__(self) -> None:
        self.refreshes = 0

    def get_auth_headers(self) -> dict:
        return {}

    def refresh_jwt(self) -> str:
        self.refreshes += 1
        return "token"


class FakeSession:
    def __init__(self, *responses):
        self._responses = list(responses)
        self.calls = 0

    def get(self, *_args, **_kwargs):
        self.calls += 1
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]


def json_response(payload, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(payload).encode()
    return response


def html_response(status=200):
    response = requests.Response()
    response.status_code = status
    response._content = b"<html></html>"
    return response


def api_for(*responses):
    auth = FakeAuth()
    api = client.NewAPI(
        FakeSession(*responses),
        auth,
        limiter=RateLimiter(0.0),  # type: ignore[arg-type]
    )
    return api, auth


def test_malformed_json_is_a_parse_error():
    api, _ = api_for(html_response())
    with pytest.raises(ParseError):
        api._request_once("ep", {}, retry_auth=False)


def test_server_error_is_a_network_error():
    api, _ = api_for(json_response({}, 503))
    with pytest.raises(NetworkError):
        api._request_once("ep", {}, retry_auth=False)


def test_forbidden_is_an_auth_error():
    api, _ = api_for(json_response({}, 403))
    with pytest.raises(AuthError):
        api._request_once("ep", {}, retry_auth=False)


def test_other_client_errors_are_api_errors():
    api, _ = api_for(json_response({}, 400))
    with pytest.raises(APIError):
        api._request_once("ep", {}, retry_auth=False)


def test_401_refreshes_the_token_and_retries_once():
    api, auth = api_for(json_response({}, 401), json_response({"Code": 0}))
    assert api._request_once("ep", {}, retry_auth=True) == {"Code": 0}
    assert auth.refreshes == 1


def test_429_waits_for_the_capped_retry_after(monkeypatch):
    slept = []
    monkeypatch.setattr(time, "sleep", slept.append)
    response = json_response({}, 429)
    response.headers["Retry-After"] = "120"
    api, _ = api_for(response)
    with pytest.raises(NetworkError):
        api._request_once("ep", {}, retry_auth=False)
    assert slept == [60.0]


def test_429_without_a_delay_does_not_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(time, "sleep", slept.append)
    response = json_response({}, 429)
    response.headers["Retry-After"] = "0"
    api, _ = api_for(response)
    with pytest.raises(NetworkError):
        api._request_once("ep", {}, retry_auth=False)
    assert slept == []


def retry_response(value):
    response = requests.Response()
    if value is not None:
        response.headers["Retry-After"] = value
    return response


def test_parse_retry_after_caps_the_wait():
    assert parse_retry_after(retry_response("7")) == 7.0
    assert parse_retry_after(retry_response("0")) == 0.0
    assert parse_retry_after(retry_response("120")) == client.MAX_RETRY_AFTER_SECONDS


@pytest.mark.parametrize("value", ["-1", "-inf", "nan", "inf", "soon"])
def test_parse_retry_after_rejects_bad_values(value):
    assert (
        parse_retry_after(retry_response(value)) == client.DEFAULT_RETRY_AFTER_SECONDS
    )


def test_parse_retry_after_reads_an_http_date():
    now = datetime(2015, 10, 21, 7, 27, 50, tzinfo=timezone.utc)
    response = retry_response("Wed, 21 Oct 2015 07:28:00 GMT")
    assert parse_retry_after(response, now) == 10.0


def test_parse_retry_after_clamps_a_past_date_to_zero():
    now = datetime(2015, 10, 21, 8, 0, 0, tzinfo=timezone.utc)
    response = retry_response("Wed, 21 Oct 2015 07:28:00 GMT")
    assert parse_retry_after(response, now) == 0.0

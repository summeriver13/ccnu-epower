"""JSON REST API client with rate limiting, retries, and JWT refresh."""

from __future__ import annotations

import logging
import math
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Optional, TypeVar

import requests

from .auth import SM2Auth
from .config import (
    API_BASE,
    DEFAULT_RETRY_AFTER_SECONDS,
    MAX_RETRIES,
    RATE_LIMIT_MIN_INTERVAL_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    RETRY_BASE_DELAY_SECONDS,
)
from .errors import APIError, AuthError, NetworkError, ParseError

logger = logging.getLogger("ccnu_epower")

T = TypeVar("T")

MAX_RETRY_AFTER_SECONDS = 60.0
QUERY_PATTERN = re.compile(r"\?[^\s'\"]*")


def redact_query(text: str) -> str:
    """Drop URL query strings so login credentials never reach a log."""
    return QUERY_PATTERN.sub("?<redacted>", text)


def retry_on_transient(
    func: Callable[[], T],
    max_retries: int = MAX_RETRIES,
    base_delay: float = RETRY_BASE_DELAY_SECONDS,
) -> T:
    """Call func with exponential backoff on transient network errors.

    Retries ConnectionError, Timeout, and NetworkError. All other
    CCNUEWError subclasses propagate immediately.
    """
    for attempt in range(max_retries + 1):
        try:
            return func()
        except (requests.ConnectionError, requests.Timeout, NetworkError) as exc:
            if attempt >= max_retries:
                raise
            delay = base_delay * (2**attempt)
            logger.warning(
                "Transient error (attempt %d/%d), retrying in %.1fs: %s",
                attempt + 1,
                max_retries,
                delay,
                redact_query(str(exc)),
            )
            time.sleep(delay)
    raise AssertionError("unreachable")


def parse_retry_after(response: Optional[Any], now: Optional[datetime] = None) -> float:
    """Return the Retry-After delay in seconds, capped at one minute.

    Accepts both the delta-seconds and the HTTP-date form. Missing,
    unreadable, negative, and non-finite values fall back to five seconds.
    """
    raw = _retry_after_header(response)
    if raw is None:
        return DEFAULT_RETRY_AFTER_SECONDS
    seconds = _delta_seconds(raw, now)
    if seconds is None:
        return DEFAULT_RETRY_AFTER_SECONDS
    return min(MAX_RETRY_AFTER_SECONDS, seconds)


def _retry_after_header(response: Optional[Any]) -> Optional[str]:
    if response is None:
        return None
    raw = response.headers.get("Retry-After")
    return raw.strip() if isinstance(raw, str) and raw.strip() else None


def _delta_seconds(raw: str, now: Optional[datetime]) -> Optional[float]:
    try:
        seconds = float(raw)
    except ValueError:
        return _date_seconds(raw, now)
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return seconds


def _date_seconds(raw: str, now: Optional[datetime]) -> Optional[float]:
    try:
        when = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return max(0.0, (when - current).total_seconds())


class RateLimiter:
    """Keep a minimum interval between consecutive API calls."""

    def __init__(self, min_interval: float = RATE_LIMIT_MIN_INTERVAL_SECONDS) -> None:
        self._min_interval = min_interval
        self._last_call = 0.0

    def wait(self) -> None:
        elapsed = time.monotonic() - self._last_call
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call = time.monotonic()


def _data_dict(payload: dict[str, Any], endpoint: str) -> dict[str, Any]:
    """Return the Data object of a payload, or {} when the API sent none."""
    data = payload.get("Data")
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ParseError(f"{endpoint} 的 Data 不是对象：{type(data).__name__}")
    return data


def _data_list(
    payload: dict[str, Any], endpoint: str, key: str
) -> list[dict[str, Any]]:
    """Return one list field inside Data, or [] when the API sent none."""
    values = _data_dict(payload, endpoint).get(key)
    if values is None:
        return []
    if not isinstance(values, list):
        raise ParseError(f"{endpoint} 的 {key} 不是数组：{type(values).__name__}")
    for index, item in enumerate(values):
        if not isinstance(item, dict):
            raise ParseError(
                f"{endpoint} 的 {key}[{index}] 不是对象：{type(item).__name__}"
            )
    return values


class NewAPI:
    """JSON REST API client. All endpoints require a bearer token."""

    def __init__(
        self,
        session: requests.Session,
        auth: SM2Auth,
        limiter: Optional[RateLimiter] = None,
    ) -> None:
        self._session = session
        self._auth = auth
        self._limiter = limiter or RateLimiter()
        self._area_cache: Optional[list[dict[str, Any]]] = None

    def request(
        self, endpoint: str, params: dict[str, str], *, retry_auth: bool = True
    ) -> dict[str, Any]:
        return retry_on_transient(
            lambda: self._request_once(endpoint, params, retry_auth=retry_auth)
        )

    def _request_once(
        self, endpoint: str, params: dict[str, str], *, retry_auth: bool
    ) -> dict[str, Any]:
        self._limiter.wait()
        url = f"{API_BASE}/{endpoint}"
        try:
            response = self._session.get(
                url,
                params=params,
                headers=self._auth.get_auth_headers(),
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
        except requests.HTTPError as exc:
            return self._handle_http_error(exc, endpoint, params, retry_auth=retry_auth)
        except requests.JSONDecodeError as exc:
            raise ParseError(f"JSON 解析失败 [{endpoint}]：{exc}") from exc
        except requests.RequestException as exc:
            raise NetworkError(f"JSON API 网络错误 [{endpoint}]：{exc}") from exc
        return self._check_code(payload, endpoint)

    def _handle_http_error(
        self,
        error: requests.HTTPError,
        endpoint: str,
        params: dict[str, str],
        *,
        retry_auth: bool,
    ) -> dict[str, Any]:
        response = error.response
        status = response.status_code if response is not None else 0
        if status == 429:
            retry_after = parse_retry_after(response)
            logger.warning(
                "429 rate-limited on [%s], waiting %.1fs", endpoint, retry_after
            )
            if retry_after > 0:
                time.sleep(retry_after)
            raise NetworkError(
                f"请求过于频繁 [{endpoint}]，等待 {retry_after:.0f}s"
            ) from error
        if status == 401 and retry_auth:
            logger.info("Received 401, refreshing JWT and retrying once")
            self._auth.refresh_jwt()
            return self._request_once(endpoint, params, retry_auth=False)
        if status in (401, 403):
            raise AuthError(f"JSON API 认证失败 [{endpoint}]：HTTP {status}") from error
        if 500 <= status <= 599:
            raise NetworkError(
                f"JSON API 服务端错误 [{endpoint}]：HTTP {status}"
            ) from error
        raise APIError(f"JSON API 请求失败 [{endpoint}]：HTTP {status}") from error

    @staticmethod
    def _check_code(payload: Any, endpoint: str) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ParseError(f"{endpoint} 的响应不是对象：{type(payload).__name__}")
        code = payload.get("Code")
        if code != 0:
            raise APIError(
                f"API 返回错误 [{endpoint}]：Code={code}，{payload.get('Mess', '')}"
            )
        return payload

    def get_balance(self, meter_id: str) -> dict[str, Any]:
        endpoint = "v3/XINTF/GetReserve"
        payload = self.request(endpoint, {"MeterID": meter_id})
        return _data_dict(payload, endpoint)

    def get_daily_usage(
        self, meter_id: str, start_date: str, end_date: str
    ) -> list[dict[str, Any]]:
        """Query daily usage. Dates use the yyyy-M-d format, no leading zeros."""
        endpoint = "v3/XINTF/GetMeterDayValue"
        payload = self.request(
            endpoint,
            {"MeterID": meter_id, "startDate": start_date, "endDate": end_date},
        )
        return _data_list(payload, endpoint, "DayValues")

    def get_monthly_bill(
        self, meter_id: str, start_month: str, end_month: str
    ) -> list[dict[str, Any]]:
        """Query monthly bills. Months use the yyyyMM format."""
        endpoint = "v3/XINTF/GetMeterMonthValue"
        payload = self.request(
            endpoint,
            {"MeterID": meter_id, "startMonth": start_month, "endMonth": end_month},
        )
        return _data_list(payload, endpoint, "MonthValues")

    def get_recharge_history(self, meter_id: str) -> list[dict[str, Any]]:
        endpoint = "v3/XINTF/GetMeterOrderHistory"
        payload = self.request(endpoint, {"MeterID": meter_id})
        return _data_list(payload, endpoint, "orderInfoList")

    def get_area_list(self) -> list[dict[str, Any]]:
        if self._area_cache is None:
            endpoint = "v3/XINTF/GetAreaInfo"
            payload = self.request(endpoint, {})
            self._area_cache = _data_list(payload, endpoint, "areaInfoList")
        return self._area_cache

    def get_building_list(self, area_id: str) -> list[dict[str, Any]]:
        endpoint = "v3/XINTF/GetArchitectureInfo"
        payload = self.request(endpoint, {"AreaID": area_id})
        return _data_list(payload, endpoint, "architectureInfoList")

    def get_room_list(self, building_id: str, floor: int) -> list[dict[str, Any]]:
        endpoint = "v3/XINTF/GetRoomInfo"
        payload = self.request(
            endpoint, {"ArchitectureID": building_id, "Floor": str(floor)}
        )
        return _data_list(payload, endpoint, "roomInfoList")

    def get_room_meter_info(self, room_id: str) -> dict[str, Any]:
        endpoint = "v3/XINTF/GetRoomMeterInfo"
        payload = self.request(endpoint, {"RoomID": room_id})
        return _data_dict(payload, endpoint)

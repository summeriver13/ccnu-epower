"""Pure helpers for the taskbar band."""

from __future__ import annotations

import math
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping, Optional, Sequence, Tuple
from urllib.parse import quote, urlsplit

from .config import LOW_BALANCE_THRESHOLD_RMB
from .errors import ConfigError

REFRESH_ENV = "CCNU_REFRESH_MINUTES"
DEFAULT_REFRESH_MINUTES = 60
RETRY_MINUTES = 5
BAND_LABEL = "电费"
PENDING_TEXT = "获取中…"
FAILED_TEXT = "取数失败"
STALE_MARK = "⚠"

COLOR_OK_DARK = (255, 255, 255)
COLOR_OK_LIGHT = (32, 32, 32)
COLOR_LOW = (217, 119, 6)
COLOR_ERROR = (220, 38, 38)

FULLSCREEN_STATES = (3, 4)

BREATH_ENV = "CCNU_BREATH"
BREATH_PERIOD_SECONDS = 4.0
BREATH_PERIOD_LOW_SECONDS = 2.0
BREATH_PERIOD_STALE_SECONDS = 8.0
BREATH_DEPTH = 0.12
BREATH_DEPTH_LOW = 0.30
BREATH_STILL = 0.0
BREATH_NONE = 0.0
BREATH_OFF_VALUES = ("off", "0", "false", "no")
STALE_READING_HOURS = 24.0
CST = timezone(timedelta(hours=8))
METER_ONLINE_MARK = "在线"
READ_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
FULL_CIRCLE = 2.0 * math.pi
PAY_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
PAY_KEYS = (
    "meter_id",
    "area_id",
    "area_name",
    "building_name",
    "floor",
    "room_name",
    "room_id",
)
ALLOWED_URL_SCHEMES = ("http", "https")

Color = Tuple[int, int, int]


def balance_value(report: Optional[Mapping[str, Any]]) -> Optional[float]:
    """Return the remaining balance in CNY, or None when missing."""
    value = _balance(report).get("remain_money")
    if isinstance(value, (int, float)):
        return float(value)
    return None


def room_name(report: Optional[Mapping[str, Any]]) -> str:
    """Return the room shown on the taskbar, or an empty string."""
    if not report:
        return ""
    location = report.get("location")
    if not isinstance(location, Mapping):
        return ""
    name = location.get("room_name")
    return name if isinstance(name, str) else ""


def band_text(report: Optional[Mapping[str, Any]], failed: bool = False) -> str:
    """Return the text drawn on the taskbar, such as 电费 南1-101 \u00a574.39."""
    return band_text_variants(report, failed)[0]


def band_text_variants(
    report: Optional[Mapping[str, Any]], failed: bool = False
) -> Tuple[str, ...]:
    """Return the band texts from the widest to the narrowest.

    A failed refresh marks the last known balance, so the band never passes
    stale numbers off as fresh ones.
    """
    tail = tail_text(report, failed)
    room = room_name(report)
    variants = [f"{BAND_LABEL} {tail}"]
    if room:
        variants.insert(0, f"{BAND_LABEL} {room} {tail}")
        variants.insert(1, f"{room} {tail}")
    variants.append(tail)
    return tuple(dict.fromkeys(variants))


def tail_text(report: Optional[Mapping[str, Any]], failed: bool = False) -> str:
    """Return the part of the band text that carries the balance.

    Before the first fetch the band waits; after a failure it says so, and a
    surviving balance carries the stale mark.
    """
    if report is None:
        return FAILED_TEXT if failed else PENDING_TEXT
    value = balance_value(report)
    if value is None:
        return FAILED_TEXT
    tail = f"\u00a5{value:.2f}"
    return f"{tail} {STALE_MARK}" if failed else tail


def fitting_text(
    texts: Sequence[str], measure: Callable[[str], int], available: int
) -> Optional[str]:
    """Return the widest text that fits the available width."""
    for text in texts:
        if measure(text) <= available:
            return text
    return None


def text_color(
    report: Optional[Mapping[str, Any]],
    light_taskbar: bool,
    failed: bool = False,
) -> Color:
    """Return the text colour for the current balance state."""
    normal = COLOR_OK_LIGHT if light_taskbar else COLOR_OK_DARK
    if failed:
        return (
            COLOR_LOW
            if balance_value(report) is not None
            else _error_color(light_taskbar)
        )
    if report is None:
        return normal
    value = balance_value(report)
    if value is None:
        return _error_color(light_taskbar)
    if value < LOW_BALANCE_THRESHOLD_RMB:
        return COLOR_LOW
    return normal


def _error_color(light_taskbar: bool) -> Color:
    """Return the red that stays readable on this taskbar theme."""
    return COLOR_ERROR if not light_taskbar else (185, 28, 28)


def alert_due(value: Optional[float], alerted: bool) -> bool:
    """Return True when the balance is low and no alert was sent yet."""
    return value is not None and value < LOW_BALANCE_THRESHOLD_RMB and not alerted


def alert_cleared(value: Optional[float]) -> bool:
    """Return True when the balance is back above the alert threshold."""
    return value is not None and value >= LOW_BALANCE_THRESHOLD_RMB


def breath_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    """Return False when CCNU_BREATH turns the breathing off."""
    source = os.environ if env is None else env
    return source.get(BREATH_ENV, "").strip().lower() not in BREATH_OFF_VALUES


def breath_profile(
    report: Optional[Mapping[str, Any]], now: Optional[datetime] = None
) -> Tuple[float, float]:
    """Return the breath period in seconds and the depth, or two zeros still."""
    value = balance_value(report)
    if value is None or not _meter_online(report):
        return BREATH_STILL, BREATH_NONE
    if _reading_is_stale(report, now):
        return BREATH_PERIOD_STALE_SECONDS, BREATH_DEPTH
    if value < LOW_BALANCE_THRESHOLD_RMB:
        return BREATH_PERIOD_LOW_SECONDS, BREATH_DEPTH_LOW
    return BREATH_PERIOD_SECONDS, BREATH_DEPTH


def breath_phase(period: float, seconds: float) -> float:
    """Return where the breath stands in its cycle, from zero to below one."""
    if period <= BREATH_STILL:
        return 0.0
    return (seconds / period) % 1.0


def breath_color(color: Color, background: Color, phase: float, depth: float) -> Color:
    """Return the colour faded toward the background at this phase."""
    weight = depth * (1.0 - math.cos(FULL_CIRCLE * phase)) / 2.0
    return (
        _mix(color[0], background[0], weight),
        _mix(color[1], background[1], weight),
        _mix(color[2], background[2], weight),
    )


def _mix(start: int, end: int, weight: float) -> int:
    """Blend one colour channel toward the target."""
    bounded = min(1.0, max(0.0, weight))
    return int(round(start + (end - start) * bounded))


def _balance(report: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    """Return the balance mapping, or an empty one."""
    if not report:
        return {}
    balance = report.get("balance")
    return balance if isinstance(balance, Mapping) else {}


def _meter_online(report: Optional[Mapping[str, Any]]) -> bool:
    """Return False only when the meter reports that it is offline."""
    status = _balance(report).get("meter_status")
    if not isinstance(status, str) or not status:
        return True
    return METER_ONLINE_MARK in status


def _reading_is_stale(
    report: Optional[Mapping[str, Any]], now: Optional[datetime]
) -> bool:
    """Return True when the last meter reading is older than a day.

    The platform reports CST without a timezone, so a naive timestamp is
    treated as CST and an aware one is converted before the comparison.
    """
    raw = _balance(report).get("last_read_time")
    if not isinstance(raw, str) or not raw:
        return False
    try:
        read_at = datetime.strptime(raw, READ_TIME_FORMAT)
    except ValueError:
        try:
            read_at = datetime.fromisoformat(_iso_timestamp(raw))
        except ValueError:
            return False
    current = now or datetime.now(CST)
    elapsed = _cst(current) - _cst(read_at)
    return elapsed.total_seconds() > STALE_READING_HOURS * 3600.0


def _iso_timestamp(raw: str) -> str:
    """Turn the Z suffix into +00:00, which Python 3.9 can parse."""
    return f"{raw[:-1]}+00:00" if raw.endswith("Z") else raw


def _cst(moment: datetime) -> datetime:
    """Attach CST to a naive timestamp, or convert an aware one."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=CST)
    return moment.astimezone(CST)


def pay_values(location: Optional[Mapping[str, Any]]) -> dict[str, str]:
    """Return the placeholder values a payment page template can use.

    Floor 0 or "0" means the room was not discovered, so the placeholder
    stays in the address instead of reading as a real floor.
    """
    source = location or {}
    values = {key: _pay_value(source.get(key)) for key in PAY_KEYS}
    if _floor_unknown(source.get("floor")):
        values["floor"] = ""
    return values


def _pay_value(value: Any) -> str:
    return "" if value is None or value == "" else str(value)


def _floor_unknown(value: Any) -> bool:
    return value is None or value == "" or value == 0 or value == "0"


def web_url(url: str) -> str:
    """Return the URL when it uses http or https, else raise ConfigError."""
    scheme = urlsplit(url.strip()).scheme.lower()
    if scheme not in ALLOWED_URL_SCHEMES:
        raise ConfigError(
            f"充值页面协议不受支持：{scheme or '缺失'}（仅支持 http/https）"
        )
    return url


def pay_url(template: str, values: Mapping[str, str]) -> str:
    """Fill a payment page template, or return an empty string when unset.

    A placeholder stays in place when the value is unknown, so a missing
    field shows up in the opened address instead of disappearing.
    """
    if not template.strip():
        return ""

    def fill(match: re.Match[str]) -> str:
        value = values.get(match.group(1), "")
        return quote(value, safe="") if value else match.group(0)

    return PAY_PLACEHOLDER.sub(fill, template)


def fullscreen_active(state: int, covers_monitor: bool, on_monitor: bool) -> bool:
    """Return True when a fullscreen app owns the band's monitor.

    QUNS_BUSY is not tied to a monitor, so it only hides the band when the
    foreground root sits on the same monitor. A geometry match always wins,
    even when the root monitor differs. D3D fullscreen and presentation mode
    stay global.
    """
    if state in FULLSCREEN_STATES or covers_monitor:
        return True
    return state == 2 and on_monitor


def band_color(
    report: Optional[Mapping[str, Any]],
    background: Color,
    seconds: float,
    light_taskbar: bool,
    breathing: bool = True,
    failed: bool = False,
) -> Color:
    """Return the band colour at this moment, the breath included."""
    base = text_color(report, light_taskbar, failed)
    if not breathing:
        return base
    period, depth = breath_profile(report)
    if period <= BREATH_STILL:
        return base
    return breath_color(base, background, breath_phase(period, seconds), depth)


def refresh_minutes(env: Optional[Mapping[str, str]] = None) -> int:
    """Return the refresh interval in minutes, at least one."""
    source = os.environ if env is None else env
    raw = source.get(REFRESH_ENV, "").strip()
    if not raw:
        return DEFAULT_REFRESH_MINUTES
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_REFRESH_MINUTES


def next_refresh_minutes(
    report: Optional[Mapping[str, Any]],
    env: Optional[Mapping[str, str]] = None,
    failed: bool = False,
) -> int:
    """Return the wait before the next fetch, short after a failed one.

    Only a missing balance or a wholly failed refresh retries soon; a report
    whose recharge history or bills failed still has a usable balance.
    """
    if failed or report is None or balance_value(report) is None:
        return RETRY_MINUTES
    return refresh_minutes(env)

from datetime import datetime, timezone

from epower.widget import (
    BREATH_DEPTH,
    BREATH_DEPTH_LOW,
    BREATH_ENV,
    BREATH_PERIOD_LOW_SECONDS,
    BREATH_PERIOD_SECONDS,
    BREATH_PERIOD_STALE_SECONDS,
    COLOR_ERROR,
    COLOR_LOW,
    COLOR_OK_DARK,
    COLOR_OK_LIGHT,
    DEFAULT_REFRESH_MINUTES,
    FAILED_TEXT,
    LOW_BALANCE_THRESHOLD_RMB,
    PENDING_TEXT,
    REFRESH_ENV,
    RETRY_MINUTES,
    STALE_MARK,
    alert_cleared,
    alert_due,
    balance_value,
    band_color,
    band_text,
    band_text_variants,
    breath_color,
    breath_enabled,
    breath_phase,
    breath_profile,
    fitting_text,
    fullscreen_active,
    next_refresh_minutes,
    refresh_minutes,
    room_name,
    tail_text,
    text_color,
)


def report(money=74.39, errors=None):
    return {"balance": {"remain_money": money}, "errors": errors or []}


def test_balance_value_reads_remain_money():
    assert balance_value(report()) == 74.39


def test_balance_value_returns_none_for_bad_payloads():
    assert balance_value(None) is None
    assert balance_value({}) is None
    assert balance_value({"balance": {"remain_money": "74"}}) is None


def test_band_text_formats_two_decimals():
    assert band_text(report()) == "电费 \u00a574.39"


def test_band_text_shows_the_room():
    payload = report()
    payload["location"] = {"room_name": "南1-101"}
    assert band_text(payload) == "电费 南1-101 \u00a574.39"


def test_band_text_without_data():
    assert band_text(None) == "电费 获取中…"
    assert band_text({"balance": {}}) == "电费 取数失败"
    payload = {"balance": {}, "location": {"room_name": "南1-101"}}
    assert band_text(payload) == "电费 南1-101 取数失败"


def test_band_text_tells_pending_from_failed():
    assert tail_text(None) == PENDING_TEXT
    assert tail_text(None, failed=True) == FAILED_TEXT
    assert band_text(None) == "电费 获取中…"
    assert band_text(None, failed=True) == "电费 取数失败"


def test_failed_refresh_marks_the_last_balance():
    payload = report()
    payload["location"] = {"room_name": "南1-101"}
    assert band_text(payload, failed=True) == f"电费 南1-101 ¥74.39 {STALE_MARK}"
    assert f"¥74.39 {STALE_MARK}" in band_text_variants(payload, failed=True)


def test_band_text_variants_run_from_widest_to_narrowest():
    payload = report()
    payload["location"] = {"room_name": "南1-101"}
    assert band_text_variants(payload) == (
        "电费 南1-101 ¥74.39",
        "南1-101 ¥74.39",
        "电费 ¥74.39",
        "¥74.39",
    )


def test_band_text_variants_without_a_room():
    assert band_text_variants(report()) == ("电费 ¥74.39", "¥74.39")
    assert band_text_variants(None) == ("电费 获取中…", "获取中…")


def test_fitting_text_takes_the_widest_text_that_fits():
    assert fitting_text(("abcd", "abc", "ab"), len, 3) == "abc"
    assert fitting_text(("abcd", "abc"), len, 2) is None
    assert fitting_text((), len, 100) is None


def test_room_name_ignores_bad_payloads():
    assert room_name(None) == ""
    assert room_name({"location": {}}) == ""
    assert room_name({"location": {"room_name": 5}}) == ""


def test_text_colour_follows_the_balance():
    assert text_color(report(), light_taskbar=False) == COLOR_OK_DARK
    assert text_color(report(), light_taskbar=True) == COLOR_OK_LIGHT
    low = report(LOW_BALANCE_THRESHOLD_RMB - 1)
    assert text_color(low, light_taskbar=False) == COLOR_LOW


def test_text_colour_on_failure():
    assert text_color(report(money=None), light_taskbar=False) == COLOR_ERROR
    assert text_color(report(errors=["boom"]), light_taskbar=False) == COLOR_OK_DARK
    assert text_color(None, light_taskbar=False) == COLOR_OK_DARK


def test_text_colour_marks_a_failed_refresh():
    assert text_color(report(), light_taskbar=False, failed=True) == COLOR_LOW
    assert text_color(None, light_taskbar=False, failed=True) == COLOR_ERROR
    assert text_color(None, light_taskbar=True, failed=True) == (185, 28, 28)


def test_band_color_uses_the_failure_colour():
    color = band_color(
        report(), (0, 0, 0), 2.0, light_taskbar=False, failed=True, breathing=False
    )
    assert color == COLOR_LOW


def test_refresh_minutes_default_and_override():
    assert refresh_minutes({}) == DEFAULT_REFRESH_MINUTES
    assert refresh_minutes({REFRESH_ENV: "15"}) == 15
    assert refresh_minutes({REFRESH_ENV: "0"}) == 1
    assert refresh_minutes({REFRESH_ENV: "soon"}) == DEFAULT_REFRESH_MINUTES


def test_next_refresh_minutes_retries_soon_after_a_failure():
    assert next_refresh_minutes(None) == RETRY_MINUTES
    assert next_refresh_minutes(None, failed=True) == RETRY_MINUTES
    assert next_refresh_minutes(report(money=None)) == RETRY_MINUTES
    assert next_refresh_minutes(report(), failed=True) == RETRY_MINUTES


def test_next_refresh_minutes_keeps_the_interval_after_partial_errors():
    assert next_refresh_minutes(report(errors=["orders"])) == DEFAULT_REFRESH_MINUTES
    assert next_refresh_minutes(report(), {REFRESH_ENV: "15"}) == 15


def test_alert_due_only_once_per_drop():
    low = LOW_BALANCE_THRESHOLD_RMB - 0.01
    assert alert_due(low, False) is True
    assert alert_due(low, True) is False


def test_alert_due_ignores_safe_and_missing_values():
    assert alert_due(LOW_BALANCE_THRESHOLD_RMB, False) is False
    assert alert_due(LOW_BALANCE_THRESHOLD_RMB + 1.0, False) is False
    assert alert_due(None, False) is False


def test_alert_cleared_needs_a_value_at_or_above_the_threshold():
    assert alert_cleared(LOW_BALANCE_THRESHOLD_RMB) is True
    assert alert_cleared(LOW_BALANCE_THRESHOLD_RMB + 1.0) is True
    assert alert_cleared(LOW_BALANCE_THRESHOLD_RMB - 0.01) is False
    assert alert_cleared(None) is False


def meter_report(money=74.39, status="电表-在线--合闸", read_at=None):
    payload = report(money)
    payload["balance"]["meter_status"] = status
    if read_at is not None:
        payload["balance"]["last_read_time"] = read_at
    return payload


def test_fullscreen_goes_by_the_shell_state_or_by_the_geometry():
    assert fullscreen_active(5, False, True) is False
    assert fullscreen_active(2, False, True) is True
    assert fullscreen_active(2, False, False) is False
    assert fullscreen_active(2, True, False) is True
    assert fullscreen_active(3, False, False) is True
    assert fullscreen_active(4, False, False) is True
    assert fullscreen_active(0, True, True) is True
    assert fullscreen_active(5, True, True) is True


def test_breath_profile_breathes_when_online_and_safe():
    assert breath_profile(report()) == (BREATH_PERIOD_SECONDS, BREATH_DEPTH)


def test_breath_profile_quickens_when_the_balance_is_low():
    low = report(LOW_BALANCE_THRESHOLD_RMB - 1)
    assert breath_profile(low) == (BREATH_PERIOD_LOW_SECONDS, BREATH_DEPTH_LOW)


def test_breath_profile_slows_down_on_a_stale_reading():
    now = datetime(2026, 11, 15, 12, 0, 0)
    payload = meter_report(read_at="2026-11-13 09:00:00")
    assert breath_profile(payload, now) == (BREATH_PERIOD_STALE_SECONDS, BREATH_DEPTH)


def test_breath_profile_stays_quick_when_the_reading_is_fresh():
    now = datetime(2026, 11, 15, 12, 0, 0)
    payload = meter_report(read_at="2026-11-15 11:43:11")
    assert breath_profile(payload, now) == (BREATH_PERIOD_SECONDS, BREATH_DEPTH)


def test_stale_check_compares_in_cst_and_accepts_aware_times():
    now = datetime(2026, 11, 16, 6, 0, tzinfo=timezone.utc)  # 14:00 CST
    stale = meter_report(read_at="2026-11-15 09:00:00")
    fresh = meter_report(read_at="2026-11-16T05:00:00+00:00")  # 13:00 CST
    assert breath_profile(stale, now) == (BREATH_PERIOD_STALE_SECONDS, BREATH_DEPTH)
    assert breath_profile(fresh, now) == (BREATH_PERIOD_SECONDS, BREATH_DEPTH)


def test_stale_check_accepts_a_zulu_timestamp():
    now = datetime(2026, 11, 16, 6, 0, tzinfo=timezone.utc)  # 14:00 CST
    stale = meter_report(read_at="2026-11-14T09:00:00Z")
    fresh = meter_report(read_at="2026-11-16T05:00:00Z")  # 13:00 CST
    assert breath_profile(stale, now) == (BREATH_PERIOD_STALE_SECONDS, BREATH_DEPTH)
    assert breath_profile(fresh, now) == (BREATH_PERIOD_SECONDS, BREATH_DEPTH)


def test_breath_profile_stops_when_the_meter_is_offline():
    payload = meter_report(status="电表-离线--分闸")
    assert breath_profile(payload) == (0.0, 0.0)


def test_breath_profile_stops_without_a_balance():
    assert breath_profile(None) == (0.0, 0.0)
    assert breath_profile({"balance": {}}) == (0.0, 0.0)


def test_breath_profile_ignores_an_unreadable_time():
    payload = meter_report(read_at="yesterday")
    assert breath_profile(payload) == (BREATH_PERIOD_SECONDS, BREATH_DEPTH)


def test_breath_phase_runs_one_cycle():
    assert breath_phase(BREATH_PERIOD_SECONDS, 0.0) == 0.0
    assert breath_phase(BREATH_PERIOD_SECONDS, 2.0) == 0.5
    assert breath_phase(BREATH_PERIOD_SECONDS, 4.0) == 0.0
    assert breath_phase(0.0, 9.0) == 0.0


def test_breath_color_returns_the_palette_at_the_cycle_edges():
    assert breath_color((255, 255, 255), (0, 0, 0), 0.0, 0.5) == (255, 255, 255)
    assert breath_color((255, 255, 255), (0, 0, 0), 1.0, 0.5) == (255, 255, 255)


def test_breath_color_fades_halfway_through_the_breath():
    assert breath_color((255, 255, 255), (0, 0, 0), 0.5, 0.5) == (128, 128, 128)


def test_breath_color_keeps_the_colour_without_depth():
    assert breath_color((220, 38, 38), (0, 0, 0), 0.5, 0.0) == (220, 38, 38)


def test_breath_color_clamps_the_weight():
    assert breath_color((255, 255, 255), (0, 0, 0), 0.5, 4.0) == (0, 0, 0)


def test_breath_enabled_reads_the_env():
    assert breath_enabled({}) is True
    assert breath_enabled({BREATH_ENV: "off"}) is False
    assert breath_enabled({BREATH_ENV: " OFF "}) is False
    assert breath_enabled({BREATH_ENV: "on"}) is True


def test_band_color_breathes_between_the_palette_and_the_background():
    dark = (0, 0, 0)
    assert band_color(report(), dark, 0.0, light_taskbar=False) == COLOR_OK_DARK
    assert band_color(report(), dark, 2.0, light_taskbar=False) == (224, 224, 224)
    assert (
        band_color(report(), dark, 2.0, light_taskbar=False, breathing=False)
        == COLOR_OK_DARK
    )
    assert band_color(None, dark, 2.0, light_taskbar=False) == COLOR_OK_DARK

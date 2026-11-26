"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import webbrowser
from typing import Any, Optional, Sequence

import requests
from dotenv import load_dotenv

from .auth import SM2Auth
from .client import NewAPI
from .collect import collect_report
from .config import (
    DEFAULT_LOG_LEVEL,
    LOG_LEVEL_ENV,
    PAY_URL_ENV,
    CliOptions,
    Credentials,
    Target,
    credentials_from_env,
    pay_url_from_env,
    resolve_target,
)
from .errors import CCNUEWError, ConfigError, NetworkError
from .report import (
    LOW_BALANCE_THRESHOLD_RMB,
    format_kwh,
    format_money,
    format_value,
    generate_json,
)
from .widget import pay_url, pay_values

OUTPUT_DIR = "output"
OUTPUT_FILE = "latest.json"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="华师电费查询工具 — 查询宿舍电费并输出 JSON 报告",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  epower -m 1000.000000.1                # 电表 ID 直连\n"
            "  epower -a AREA -b BUILDING -f 1 -r ROOM  # 房间发现\n\n"
            "环境变量 (.env):\n"
            "  CCNU_ACCOUNT_ID / CCNU_ACCOUNT_PASS 必填\n"
            "  CCNU_METER_ID 或 CCNU_AREA/CCNU_BUILDING/CCNU_FLOOR/CCNU_ROOM"
        ),
    )
    parser.add_argument("-a", "--area", help="校区代码 (e.g. 0004)")
    parser.add_argument("-b", "--building", help="建筑名称，支持模糊匹配")
    parser.add_argument("-f", "--floor", type=int, help="楼层号")
    parser.add_argument("-r", "--room", help="房间名，支持模糊匹配")
    parser.add_argument("-m", "--meter-id", help="直接指定电表 ID，跳过房间发现")
    parser.add_argument("--pay", action="store_true", help="打开电费充值页面，然后退出")
    parser.add_argument(
        "--print-pay-url", action="store_true", help="打印充值页面地址，然后退出"
    )
    return parser


def configure_stdout() -> None:
    """Force UTF-8 output on Windows consoles that default to a legacy code page."""
    if sys.platform != "win32":
        return
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")


def setup_logging() -> None:
    level_name = os.getenv(LOG_LEVEL_ENV, DEFAULT_LOG_LEVEL).upper()
    logging.basicConfig(
        level=getattr(logging, level_name, logging.WARNING),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def write_report(report: dict[str, Any]) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, OUTPUT_FILE)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(generate_json(report))
    return path


def cached_report() -> Optional[dict[str, Any]]:
    """Return the last report on disk, or None."""
    try:
        with open(os.path.join(OUTPUT_DIR, OUTPUT_FILE), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def target_location(target: Optional[Target]) -> dict[str, Any]:
    """Return target fields under the keys that a report uses."""
    if target is None:
        return {}
    return {
        "meter_id": target.meter_id,
        "area_id": target.area_id,
        "building_name": target.building_name,
        "floor": target.floor,
        "room_name": target.room_name,
    }


def pay_url_for(target: Optional[Target]) -> str:
    """Return the recharge page, preferring the location in the last report."""
    report = cached_report()
    location = report.get("location") if isinstance(report, dict) else None
    return pay_url(pay_url_from_env(), pay_values(location or target_location(target)))


def open_url(url: str) -> None:
    """Open a URL in the default browser."""
    if sys.platform == "win32":
        os.startfile(url)  # noqa: S606
    else:
        webbrowser.open(url)


def pay_page(options: CliOptions, print_only: bool = False) -> int:
    """Open the recharge page, or print its address."""
    try:
        target = resolve_target(options)
    except ConfigError as exc:
        print(f"❌ {exc}")
        return 1
    url = pay_url_for(target)
    if not url:
        print(f"❌ 未配置充值页面：请在 .env 设置 {PAY_URL_ENV}")
        return 1
    if print_only:
        print(url)
        return 0
    open_url(url)
    print(f"🧾 已打开充值页面：{url}")
    return 0


def print_summary(report: dict[str, Any], json_path: str) -> None:
    balance = report["balance"]
    print(
        f"""
✅ 查询完成！

  📊 JSON 数据: {json_path}

  💰 剩余金额: {format_money(balance["remain_money"])}
  ⚡ 昨日用量: {format_kwh(balance["yesterday_usage_kwh"])}
  📅 昨日计费: {format_money(balance["yesterday_charge"])}
  🕐 最近抄表: {format_value(balance["last_read_time"])}"""
    )
    remain_money = balance["remain_money"]
    if remain_money is not None and remain_money < LOW_BALANCE_THRESHOLD_RMB:
        print(f"\n  ⚠️ 余额不足！剩余仅 {format_money(remain_money)}，请及时充值！")
    elif remain_money is not None:
        print("\n  ✅ 余额正常。")

    errors = report["errors"]
    if errors:
        print(f"\n  ⚠️ 部分数据获取失败 ({len(errors)} 项):")
        for error in errors:
            print(f"     - {error}")


def print_usage(parser: argparse.ArgumentParser) -> None:
    parser.print_help()
    print("\n❌ 请通过以下方式之一指定目标：")
    print("   电表 ID:   -m 12345678  或  CCNU_METER_ID=12345678")
    print("   房间发现:  -a 0004 -b BUILDING -f 1 -r ROOM")
    print(
        "   环境变量:  CCNU_AREA=0004 CCNU_BUILDING=BUILDING"
        " CCNU_FLOOR=1 CCNU_ROOM=ROOM"
    )


def query(credentials: Credentials, target: Target) -> dict[str, Any]:
    session = build_session()
    auth = SM2Auth(session, credentials)
    api = NewAPI(session, auth)
    return collect_report(api, target)


def collect_once() -> dict[str, Any]:
    """Run one query for the configured target and write the JSON report."""
    target = resolve_target(CliOptions())
    if target is None:
        raise ConfigError("缺少目标宿舍：请在 .env 设置 CCNU_METER_ID 或四个房间变量")
    report = query(credentials_from_env(), target)
    write_report(report)
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    load_dotenv()
    configure_stdout()
    setup_logging()
    parser = build_parser()
    args = parser.parse_args(argv)
    options = CliOptions(
        meter_id=args.meter_id,
        area=args.area,
        building=args.building,
        floor=args.floor,
        room=args.room,
    )

    if args.pay or args.print_pay_url:
        return pay_page(options, print_only=args.print_pay_url)

    try:
        credentials = credentials_from_env()
        target = resolve_target(options)
    except ConfigError as exc:
        print(f"❌ {exc}")
        return 1

    if target is None:
        print_usage(parser)
        return 1

    if target.uses_meter_id:
        print(f"🔍 正在查询电表 {target.meter_id} …")
    else:
        print(f"🔍 正在查找 {target.building_name} {target.room_name} …")

    print("🔗 正在连接校园网 …")
    try:
        report = query(credentials, target)
    except CCNUEWError as exc:
        print(f"\n❌ {exc}")
        if isinstance(exc, NetworkError):
            print("   请确认已连接到 CCNU 校园网络后重试。")
        return 1

    json_path = write_report(report)
    print_summary(report, json_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

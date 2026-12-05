"""Runtime configuration from environment variables and CLI arguments."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from dotenv import find_dotenv, load_dotenv

from .errors import ConfigError

API_BASE = "https://jnb.ccnu.edu.cn/ICBS_V2_Server"

SYS_ID_ENV = "CCNU_SYS_ID"
ACCOUNT_ID_ENV = "CCNU_ACCOUNT_ID"
ACCOUNT_PASS_ENV = "CCNU_ACCOUNT_PASS"
APP_PRIVATE_KEY_ENV = "CCNU_APP_PRIVATE_KEY"
AREA_ENV = "CCNU_AREA"
BUILDING_ENV = "CCNU_BUILDING"
FLOOR_ENV = "CCNU_FLOOR"
ROOM_ENV = "CCNU_ROOM"
METER_ID_ENV = "CCNU_METER_ID"
LOG_LEVEL_ENV = "CCNU_LOG_LEVEL"
PAY_URL_ENV = "CCNU_PAY_URL"

DEFAULT_SYS_ID = "999"
DEFAULT_LOG_LEVEL = "WARNING"
DEFAULT_PAY_URL = ""
LOW_BALANCE_THRESHOLD_RMB = 20.0
APP_NAME = "ccnu-epower"
ENV_FILE_NAME = ".env"
LOCAL_APP_DIR_ENV = "LOCALAPPDATA"

REQUEST_TIMEOUT_SECONDS = 15
MAX_RETRIES = 3
RETRY_BASE_DELAY_SECONDS = 1.0
DEFAULT_RETRY_AFTER_SECONDS = 5.0
RATE_LIMIT_MIN_INTERVAL_SECONDS = 0.5


@dataclass(frozen=True)
class Credentials:
    """Platform account used by the SM2 login handshake.

    A password signs in with that account. Without a password, the private
    key decrypts the shared account that the platform frontend logs in with.
    """

    sys_id: str
    account_id: str = ""
    account_pass: str = ""
    app_private_key: str = ""


@dataclass(frozen=True)
class Target:
    """Room to query, or a bare meter ID when ``meter_id`` is set."""

    meter_id: str = ""
    area_id: str = ""
    building_name: str = ""
    floor: int = 0
    room_name: str = ""

    @property
    def uses_meter_id(self) -> bool:
        return bool(self.meter_id)


@dataclass(frozen=True)
class CliOptions:
    """Raw command line values before environment fallback."""

    meter_id: Optional[str] = None
    area: Optional[str] = None
    building: Optional[str] = None
    floor: Optional[int] = None
    room: Optional[str] = None


def log_level(raw: str) -> int:
    """Return a logging level for a name, else the warning level.

    getattr(logging, name) would return a module or a function for names like
    root or basicConfig, and setLevel would then raise TypeError.
    """
    parsed = logging.getLevelName(raw.strip().upper())
    return parsed if isinstance(parsed, int) else logging.WARNING


def _source(env: Optional[Mapping[str, str]]) -> Mapping[str, str]:
    return os.environ if env is None else env


def pay_url_from_env(env: Optional[Mapping[str, str]] = None) -> str:
    """Return the configured recharge page, or an empty string when unset."""
    return _source(env).get(PAY_URL_ENV, "").strip() or DEFAULT_PAY_URL


def credentials_from_env(env: Optional[Mapping[str, str]] = None) -> Credentials:
    """Read the platform account from the environment.

    Raises:
        ConfigError: When neither a password nor a private key is set.
    """
    source = _source(env)
    account_id = source.get(ACCOUNT_ID_ENV, "").strip()
    account_pass = source.get(ACCOUNT_PASS_ENV, "").strip()
    app_private_key = source.get(APP_PRIVATE_KEY_ENV, "").strip()
    if account_pass and not account_id:
        raise ConfigError(
            f"缺少账号：已设置 {ACCOUNT_PASS_ENV}，还需设置 {ACCOUNT_ID_ENV}"
        )
    if not account_pass and not app_private_key:
        raise ConfigError(
            f"缺少平台账号：请设置 {ACCOUNT_PASS_ENV}，"
            f"或设置 {APP_PRIVATE_KEY_ENV} 使用平台共享账号"
        )
    return Credentials(
        sys_id=source.get(SYS_ID_ENV, "").strip() or DEFAULT_SYS_ID,
        account_id=account_id,
        account_pass=account_pass,
        app_private_key=app_private_key,
    )


def parse_floor(raw: str) -> int:
    """Convert a floor string to int, or raise ConfigError."""
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{FLOOR_ENV} 不是有效整数：'{raw}'") from exc


def resolve_target(
    options: CliOptions, env: Optional[Mapping[str, str]] = None
) -> Optional[Target]:
    """Combine CLI options and environment variables into one target.

    Priority: an explicit meter ID, then any explicit room option (missing
    fields fall back to the environment), then ``CCNU_METER_ID``, then the
    four room environment variables. Returns None when no target is set.

    Raises:
        ConfigError: When an explicit room option leaves a field unfillable.
    """
    source = _source(env)
    meter_id = _clean(options.meter_id)
    if meter_id:
        return Target(meter_id=meter_id)

    if _has_room_options(options):
        return Target(
            area_id=_room_field(options.area, AREA_ENV, source),
            building_name=_room_field(options.building, BUILDING_ENV, source),
            floor=_room_floor(options.floor, source),
            room_name=_room_field(options.room, ROOM_ENV, source),
        )

    env_meter_id = _clean(source.get(METER_ID_ENV))
    if env_meter_id:
        return Target(meter_id=env_meter_id)

    area = _clean(source.get(AREA_ENV))
    building = _clean(source.get(BUILDING_ENV))
    floor_raw = _clean(source.get(FLOOR_ENV))
    room = _clean(source.get(ROOM_ENV))
    if area and building and floor_raw and room:
        return Target(
            area_id=area,
            building_name=building,
            floor=parse_floor(floor_raw),
            room_name=room,
        )
    return None


def _clean(value: Optional[str]) -> str:
    return (value or "").strip()


def _has_room_options(options: CliOptions) -> bool:
    return any(
        value is not None
        for value in (options.area, options.building, options.room, options.floor)
    )


def _room_field(
    cli_value: Optional[str], env_name: str, source: Mapping[str, str]
) -> str:
    value = _clean(cli_value) or _clean(source.get(env_name))
    if not value:
        raise ConfigError(f"缺少房间参数：请用命令行提供，或设置 {env_name}")
    return value


def _room_floor(cli_floor: Optional[int], source: Mapping[str, str]) -> int:
    if cli_floor is not None:
        return cli_floor
    raw = _clean(source.get(FLOOR_ENV))
    if not raw:
        raise ConfigError(f"缺少房间参数：请用命令行提供楼层，或设置 {FLOOR_ENV}")
    return parse_floor(raw)


def project_root() -> Optional[Path]:
    """Return the repository root when the package runs from a source tree."""
    root = Path(__file__).resolve().parents[2]
    return root if (root / "pyproject.toml").exists() else None


def find_env_file(explicit: Optional[str] = None) -> Optional[str]:
    """Return the .env to load: explicit path, cwd chain, then source tree."""
    if explicit:
        return os.path.abspath(explicit)
    found = find_dotenv(usecwd=True)
    if found:
        return found
    root = project_root()
    if root is None:
        return None
    candidate = root / ENV_FILE_NAME
    return str(candidate) if candidate.is_file() else None


def load_environment(explicit: Optional[str] = None) -> Optional[str]:
    """Load the .env found for this run without overriding the real environment."""
    path = find_env_file(explicit)
    if path is not None and os.path.isfile(path):
        load_dotenv(path)
        return path
    return None


def data_dir(candidate: str) -> str:
    """Return candidate when it is writable, else the per-user app directory.

    The band starts from System32 at logon, where a relative directory cannot
    be created, so the report and the log move under LOCALAPPDATA there.
    """
    if _is_writable(candidate):
        return candidate
    fallback = _local_app_dir()
    os.makedirs(fallback, exist_ok=True)
    return fallback


def _is_writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return False
    return os.access(path, os.W_OK)


def _local_app_dir() -> str:
    base = os.getenv(LOCAL_APP_DIR_ENV) or os.path.join(
        os.path.expanduser("~"), ".local", "share"
    )
    return os.path.join(base, APP_NAME)

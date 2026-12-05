<div align="center">

# ccnu-epower

Query the CCNU dormitory electricity balance, usage, and bills from the
terminal. Keep the balance on the Windows taskbar.

[![CI](https://github.com/summeriver13/ccnu-epower/actions/workflows/ci.yml/badge.svg)](https://github.com/summeriver13/ccnu-epower/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

</div>

> [!WARNING]
> This project is not affiliated with, endorsed by, or supported by Central
> China Normal University. It calls a private API that the university can
> change or close at any time. Use it only with an account you are allowed to
> use, and at a low request rate. You are responsible for following the campus
> network and platform terms.

## What you get

```
$ uv run epower
🔍 正在查找 南湖01栋 南1-101 …
🔗 正在连接校园网 …

✅ 查询完成！

  📊 JSON 数据: output\latest.json

  💰 剩余金额: ¥73.64
  ⚡ 昨日用量: 9.62 度
  📅 昨日计费: ¥5.37
  🕐 最近抄表: 2026-11-04 04:03:57
```

```
          taskbar
   ┌──────────────────────┐
   │ 电费 南1-101 ¥74.39  │  ← epower-band
   └──────────────────────┘
```

| Entry point | What it does |
| --- | --- |
| `epower` | One query. Writes `output/latest.json`. |
| `epower-band` | Taskbar band. Timer refresh, low-balance alert, optional autostart. |

## Requirements

| Item | Detail |
| --- | --- |
| Python | 3.9 or newer |
| Package manager | [uv](https://docs.astral.sh/uv/) |
| Network | Campus network only. The API is not reachable from the internet. |
| Credentials | Your platform account, or the shared-account key (see [Shared account](#shared-account)) |

## Quick start

```bash
git clone https://github.com/summeriver13/ccnu-epower.git
cd ccnu-epower
uv sync
cp .env.example .env      # then fill it in
uv run epower
```

## Configuration

Both entry points load `.env` before anything else. Without `--env-file`, the
search walks from the current directory up to the filesystem root, then falls
back to the `.env` at the repository root. Variables already exported in the
shell win over the file. CLI arguments win over both.

```bash
uv run epower --env-file C:\path\to\.env
uv run epower-band --env-file C:\path\to\.env
```

### Target room

Set `CCNU_METER_ID` for a direct query, or the four room variables for
discovery. Building and room names match by substring.

An explicit meter ID wins. Any room flag on the command line beats
`CCNU_METER_ID`, and room flags left out fall back to the matching environment
variable. `CCNU_METER_ID` beats the four room variables.

```ini
CCNU_AREA=0004
CCNU_BUILDING=BUILDING-NAME
CCNU_FLOOR=1
CCNU_ROOM=ROOM-NAME
```

### Credentials

Set the password pair, or the shared-account key below. Without either the tool
stops with a configuration error.

```ini
CCNU_ACCOUNT_ID=your-account-id
CCNU_ACCOUNT_PASS=your-account-password
```

### Shared account

The platform frontend logs in without a password. It reads an encrypted
account from `/v1/Authentication/GetAP` and decrypts it with an SM2 private
key that ships in the frontend bundle. The tool can do the same:

```ini
CCNU_APP_PRIVATE_KEY=<key from the frontend bundle>
```

Leave `CCNU_ACCOUNT_PASS` empty to use this path. The tool fetches and
decrypts the shared account on every run, so a password rotation does not
break it. The key stays out of this repository.

This path uses a campus-wide account. Check that your use follows the platform
terms.

### All variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `CCNU_ACCOUNT_ID` | none | Platform account name |
| `CCNU_ACCOUNT_PASS` | none | Platform account password |
| `CCNU_APP_PRIVATE_KEY` | none | SM2 key for the shared account |
| `CCNU_SYS_ID` | `999` | Platform system ID |
| `CCNU_METER_ID` | none | Meter ID. Skips room discovery |
| `CCNU_AREA` | none | Campus code |
| `CCNU_BUILDING` | none | Building name |
| `CCNU_FLOOR` | none | Floor number |
| `CCNU_ROOM` | none | Room name |
| `CCNU_LOG_LEVEL` | `WARNING` | `DEBUG`, `INFO`, `WARNING`, or `ERROR` |
| `CCNU_REFRESH_MINUTES` | `60` | Band refresh interval |
| `CCNU_BREATH` | `on` | `off` keeps the band a single colour |
| `CCNU_PAY_URL` | none | Recharge page. See [Recharge page](#recharge-page) |

## Usage

```bash
# Room discovery
uv run epower -a 0004 -b BUILDING-NAME -f 1 -r ROOM-NAME

# Meter ID. Fewer requests, no discovery.
uv run epower -m 1000.000000.1
```

| Flag | Meaning |
| --- | --- |
| `-a`, `--area` | Campus code, such as `0004` |
| `-b`, `--building` | Building name, substring match |
| `-f`, `--floor` | Floor number |
| `-r`, `--room` | Room name, substring match |
| `-m`, `--meter-id` | Meter ID, skips room discovery |
| `--pay` | Open the recharge page, then exit |
| `--print-pay-url` | Print the recharge page address, then exit |
| `--env-file` | Load this `.env` instead of the discovered one |

The report goes to `output/latest.json` and overwrites the previous file. When
`output/` is not writable — the band starts in System32 at logon — the report
and `band.log` move to `%LOCALAPPDATA%\ccnu-epower`.

| Key | Meaning |
| --- | --- |
| `location` | Area, building, floor, room, meter ID |
| `balance.remain_money` | Remaining balance in CNY |
| `balance.yesterday_usage_kwh` | Yesterday usage in kWh |
| `balance.yesterday_charge` | Yesterday charge in CNY |
| `balance.meter_status` | Meter state reported by the platform |
| `daily_usage` | Usage per day for the current month |
| `monthly_bills` | Last three monthly bills |
| `recharge_history` | Recharge orders, identifiers removed |
| `errors` | Endpoints that failed during this run |

`recharge_history` keeps only the display fields: order time, amount, state,
payment type, and the price fields. Order numbers, bank references, and
account IDs never reach the file.

The command prints a warning when the balance is below 20 CNY.

## Recharge page

The tool cannot pay for you, but it can take you there.

```bash
uv run epower --pay              # open the recharge page
uv run epower --print-pay-url    # print the address
```

Right click the band and pick 去充值 for the same jump. The address comes from
`CCNU_PAY_URL`, and the fields under [Target room](#target-room) fill the
placeholders:

| Placeholder | Value |
| --- | --- |
| `{meter_id}` | Meter ID |
| `{area_id}` | Campus code |
| `{area_name}` | Campus name |
| `{building_name}` | Building name |
| `{floor}` | Floor number |
| `{room_name}` | Room name |
| `{room_id}` | Room ID from the report |

A placeholder stays in the address when its value is unknown, so a gap shows up
instead of vanishing. Values are URL encoded.

A command line target only carries the fields you typed, the matching
environment variables, and the meter ID. `{area_name}` and `{room_id}` come
from `output/latest.json` only when that report describes the same meter or the
same room; a report from another room never leaks into the address. Without a
target, `--pay` fills the address from the cached report itself.

The account and the recharge flow live in the platform frontend, which the tool
does not touch. To capture the deep link, open the platform on campus, walk to
the recharge page, and copy the address bar with the field values replaced by
placeholders:

```ini
CCNU_PAY_URL=https://example.edu/charge?meterId={meter_id}&roomId={room_id}
```

The platform root answers with a bare `ok`, and the frontend sits at a path the
tool cannot guess; a wrong guess answers 404. So there is no default: set
`CCNU_PAY_URL` to the recharge page you copied from the address bar. With it
unset, 去充值 shows a reminder instead of opening a dead page.

## Taskbar band

```bash
uv run epower-band
```

The band shows `电费 南1-101 ¥74.39` at the left edge of the taskbar. The
centred app icons keep the middle of the taskbar.

Windows 11 has no supported taskbar plugin API. The taskbar draws itself on a
XAML island and ignores the geometry of its child windows, so the band is a
borderless topmost window owned by the taskbar. Once a second it reads the
taskbar pixels and picks the widest text that clears the icons:

| Band text | Picked when |
| --- | --- |
| `电费 南1-101 ¥74.39` | The full text fits |
| `南1-101 ¥74.39` | The label does not fit |
| `电费 ¥74.39` | The room name does not fit |
| `¥74.39` | Only the balance fits |
| none | Nothing fits, the band hides |

```bash
uv run epower-band --taskbar-align left     # app icons on the left, band on the right
uv run epower-band --taskbar-align center   # app icons in the middle
```

| Balance | Band |
| --- | --- |
| 20 CNY or more | White text |
| Below 20 CNY | Amber text, one system notification |
| Balance missing | Red text |
| Fetch failed, last balance kept | Amber text with a `⚠` mark |
| First fetch still running | `获取中…` in the normal colour |

- The band sits at the left edge, so the widest text has about 500 px of
  room before the app icons reach it.
- Left click does nothing. Everything sits in the right-click menu.
- Right click refreshes, opens the recharge page, opens the report, or quits.
- The notification repeats only after the balance goes back above 20 CNY. The
  flag lives in `output/alert.json`, so restarting the band does not repeat the
  balloon while the balance is still low. Windows drops balloons from hidden
  icons, so a tray icon shows for 15 seconds around the balloon and then goes
  away.
- A refresh runs every 60 minutes. Set `CCNU_REFRESH_MINUTES` to change it.
- A failed fetch keeps the last balance on screen with a `⚠` mark and retries
  after 5 minutes. Red appears only while no balance is known. A failed
  sub-query does not change the colour.
- The band follows a light or dark theme switch and a DPI change without a
  restart.

### Breathing

The band breathes while the data is fresh. The period and the depth come from
the report, so a low balance looks restless and a dead meter looks asleep.

| State | Period | Depth | Reads as |
| --- | --- | --- | --- |
| Balance at or above 20 CNY | 4 s | 12 % | Calm |
| Balance below 20 CNY | 2 s | 30 % | Restless |
| Last reading older than 24 hours | 8 s | 12 % | Sleepy |
| Meter offline, or no balance | still | 0 | Asleep |

Each breath fades the text toward the taskbar colour, so the band never blinks.
The band repaints four times a second, and only when the shade changes.

Set `CCNU_BREATH=off` to keep the text a single colour.

### Start at logon

```bash
uv run epower-band --install-autostart      # writes the HKCU Run key
uv run epower-band --uninstall-autostart
```

Fill `.env` before you install the autostart entry. The band runs without a
console, so a missing setting shows up in the band text. The Run key stores the
resolved `.env` path as `--env-file`, so Explorer can start the band from any
directory.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Report written |
| 1 | Missing configuration, network failure, or authentication failure |

## Development

```bash
uv sync --group dev
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## License

MIT. See `LICENSE`.

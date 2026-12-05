"""Shared fixtures: test isolation and a stand-in network client."""

from __future__ import annotations

import os
from typing import Any, Iterator

import pytest

from epower.errors import NetworkError

ENV_PREFIX = "CCNU_"


@pytest.fixture(autouse=True)
def isolated_environment() -> Iterator[None]:
    """Keep host CCNU_* variables and .env loading out of every test."""
    saved = {
        name: value for name, value in os.environ.items() if name.startswith(ENV_PREFIX)
    }
    for name in saved:
        del os.environ[name]
    try:
        yield
    finally:
        for name in [n for n in os.environ if n.startswith(ENV_PREFIX)]:
            del os.environ[name]
        os.environ.update(saved)


class FakeAPI:
    def __init__(self) -> None:
        self.balance: dict[str, Any] = {}
        self.daily: list[dict[str, Any]] = []
        self.monthly: list[dict[str, Any]] = []
        self.orders: list[dict[str, Any]] = []
        self.areas: list[dict[str, Any]] = []
        self.buildings: list[dict[str, Any]] = []
        self.rooms: list[dict[str, Any]] = []
        self.room_meter: dict[str, Any] = {"meterList": []}
        self.fail_on: set[str] = set()
        self.calls: list[str] = []

    def _record(self, name: str) -> None:
        self.calls.append(name)
        if name in self.fail_on:
            raise NetworkError(f"{name} failed")

    def get_balance(self, meter_id: str) -> dict[str, Any]:
        self._record("balance")
        return self.balance

    def get_daily_usage(
        self, meter_id: str, start_date: str, end_date: str
    ) -> list[dict[str, Any]]:
        self._record("daily")
        return self.daily

    def get_monthly_bill(
        self, meter_id: str, start_month: str, end_month: str
    ) -> list[dict[str, Any]]:
        self._record("monthly")
        return self.monthly

    def get_recharge_history(self, meter_id: str) -> list[dict[str, Any]]:
        self._record("orders")
        return self.orders

    def get_area_list(self) -> list[dict[str, Any]]:
        self._record("areas")
        return self.areas

    def get_building_list(self, area_id: str) -> list[dict[str, Any]]:
        self._record("buildings")
        return self.buildings

    def get_room_list(self, building_id: str, floor: int) -> list[dict[str, Any]]:
        self._record("rooms")
        return self.rooms

    def get_room_meter_info(self, room_id: str) -> dict[str, Any]:
        self._record("meter")
        return self.room_meter


@pytest.fixture()
def api() -> FakeAPI:
    return FakeAPI()

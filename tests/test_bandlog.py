import logging

import pytest

from epower import bandlog


@pytest.fixture()
def band_logger():
    logger = logging.getLogger("ccnu_epower.band")
    saved_handlers = list(logger.handlers)
    saved_level = logger.level
    logger.handlers = []
    try:
        yield logger
    finally:
        for handler in list(logger.handlers):
            handler.close()
        logger.handlers = saved_handlers
        logger.setLevel(saved_level)


def test_setup_writes_to_the_log_file(tmp_path, monkeypatch, band_logger):
    monkeypatch.setattr(bandlog, "LOG_DIR", str(tmp_path))
    logger = bandlog.setup()
    logger.warning("hello")
    assert (tmp_path / "band.log").read_text(encoding="utf-8").endswith("hello\n")


def test_setup_falls_back_on_an_invalid_level(tmp_path, monkeypatch, band_logger):
    monkeypatch.setattr(bandlog, "LOG_DIR", str(tmp_path))
    monkeypatch.setenv(bandlog.LOG_LEVEL_ENV, "chatty")
    assert bandlog.setup().level == logging.WARNING


def test_setup_rejects_a_module_name_as_level(tmp_path, monkeypatch, band_logger):
    monkeypatch.setattr(bandlog, "LOG_DIR", str(tmp_path))
    monkeypatch.setenv(bandlog.LOG_LEVEL_ENV, "root")
    assert bandlog.setup().level == logging.WARNING


def test_setup_accepts_a_level_name(tmp_path, monkeypatch, band_logger):
    monkeypatch.setattr(bandlog, "LOG_DIR", str(tmp_path))
    monkeypatch.setenv(bandlog.LOG_LEVEL_ENV, "debug")
    assert bandlog.setup().level == logging.DEBUG


def test_setup_survives_an_unwritable_log_dir(monkeypatch, band_logger):
    def boom(_candidate):
        raise OSError("locked")

    monkeypatch.setattr(bandlog, "data_dir", boom)
    assert bandlog.setup() is band_logger
    assert band_logger.handlers == []

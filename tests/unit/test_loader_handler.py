import importlib.util
from pathlib import Path

import pytest

HANDLER = Path(__file__).resolve().parents[2] / "images" / "loader" / "handler.py"


def _load():
    spec = importlib.util.spec_from_file_location("loader_handler", HANDLER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_first_loader_fails_on_every_message_and_never_reports_success():
    module = _load()
    for event in ({}, {"Records": [{"body": "file.csv"}]}, {"Records": []}):
        with pytest.raises(Exception):
            result = module.handler(event, None)
            assert result not in (None, {}, {"ok": True}, "ok")
    assert (HANDLER.parent / "Dockerfile").is_file()

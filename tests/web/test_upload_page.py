"""Upload list cleanup, dataset change, and temporary folder removal."""

from __future__ import annotations

import csv
import os
import subprocess
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from catalog.app.server import cleanup_old_upload_folders, create_app

TOKEN = {"X-Catalog-Token": "test-token"}
WEB = Path(__file__).resolve().parents[2] / "web"


def _csv(path: Path, order_id: str = "1001") -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code", "UNITS JAN"])
        writer.writerow([order_id, "001", "4"])
    return path


def _upload_dirs() -> set[Path]:
    return {path for path in Path(tempfile.gettempdir()).glob("catalog-app-upload-*") if path.is_dir()}


def test_upload_list_keeps_failed_files_and_asks_before_changing_dataset():
    script = r"""
const state = require(process.argv[1]);
const files = [
  { name: "orders.csv", fileDate: "2026-12-24 12:00:00", sourceUrl: "https://example.test/orders", notes: "ok" },
  { name: "bad.csv", fileDate: "2026-12-24 12:00:00", sourceUrl: "", notes: "retry", reason: "unknown header" },
];
const kept = state.keptFilesAfterLoad(files, [
  { file_name: "orders.csv", status: "loaded" },
  { file_name: "bad.csv", status: "rejected", reason: "unknown header" },
]);
if (kept.length !== 1 || kept[0].name !== "bad.csv") throw new Error("failed file should stay");
if (kept[0].fileDate !== "2026-12-24 12:00:00" || kept[0].notes !== "retry") throw new Error("failed file lost its fields");
const again = state.keptFilesAfterLoad(files, [
  { file_name: "orders.csv", status: "already_loaded" },
  { file_name: "bad.csv", status: "rejected" },
]);
if (again.length !== 1 || again[0].name !== "bad.csv") throw new Error("already loaded file should leave");
if (state.loadButtonLabel(1) !== "Load 1 file") throw new Error("singular load label");
if (state.loadButtonLabel(2) !== "Load 2 files") throw new Error("plural load label");
if (state.keepFilesQuestion(2, "other_sample.orders") !== "Keep these 2 files for other_sample.orders?") {
  throw new Error("dataset question");
}
const confirm = state.loadConfirmMessage("retail_logistics.orders", ["orders.csv", "bad.csv"]);
if (!confirm.includes("retail_logistics.orders") || !confirm.includes("orders.csv") || !confirm.includes("bad.csv")) {
  throw new Error("confirm text");
}
"""
    result = subprocess.run(
        ["node", "-e", script, str(WEB / "upload_state.js")],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    source = (WEB / "app.js").read_text(encoding="utf-8")
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "data-remove" in source
    assert "Clear all" in source
    assert "input.value = \"\"" in source
    assert "openUpload(el.dataset.upload)" in source
    assert "askKeepFiles" in source
    assert "keptFilesAfterLoad" in source
    assert "Keep files" in html
    assert "Clear list" in html
    assert "loadBusy ? \"disabled\"" in source
    assert "Wait for the load to finish" in source
    assert "if (state.loadBusy)" in source
    assert 'id="file-input"' in source
    assert "file-input" in source and "disabled" in source


def test_remove_and_clear_all_are_wired():
    source = (WEB / "app.js").read_text(encoding="utf-8")
    assert "async function removeUploadFile" in source
    assert "async function clearUploadFiles" in source
    assert "state.preview = null" in source
    assert "if (state.loadBusy) return;" in source


def test_adding_files_is_blocked_while_a_load_is_running():
    source = (WEB / "app.js").read_text(encoding="utf-8")
    add_files = source.split("async function addFiles", 1)[1].split("async function openUpload", 1)[0]
    assert 'showBanner("Wait for the load to finish")' in add_files
    assert "if (state.loadBusy)" in add_files
    drop = source.split('const drop = $("drop");', 1)[1].split('$("upload-dataset")', 1)[0]
    assert "Wait for the load to finish" in drop
    assert "input.click()" in drop
    assert "addFiles(event.dataTransfer.files)" in drop
    assert "file-input" in source
    assert "Wait for the load to finish" in source.split("id=\"drop\"", 1)[1][:400]


def test_temporary_upload_folders_are_deleted_after_success_and_error(client: TestClient, tmp_path: Path):
    sample = _csv(tmp_path / "orders.csv")
    before = _upload_dirs()
    with sample.open("rb") as handle:
        preview = client.post(
            "/api/preview",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders"},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert preview.status_code == 200, preview.text
    assert sample.is_file()
    assert _upload_dirs() <= before

    with sample.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["results"][0]["status"] == "loaded"
    assert sample.is_file()
    assert _upload_dirs() <= before

    with sample.open("rb") as handle:
        failed = client.post(
            "/api/preview",
            headers=TOKEN,
            data={"dataset": "retail_logistics.missing"},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert failed.status_code == 400
    assert sample.is_file()
    assert _upload_dirs() <= before

    with sample.open("rb") as handle:
        bad_json = client.post(
            "/api/preview",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "leave_out": "not-json"},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert bad_json.status_code == 400
    assert sample.is_file()
    assert _upload_dirs() <= before

    with sample.open("rb") as handle:
        refused = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "confirm": "false", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert refused.status_code == 400
    assert sample.is_file()
    assert _upload_dirs() <= before


def test_old_temporary_upload_folders_are_removed_on_start(tmp_path: Path, monkeypatch):
    old = Path(tempfile.mkdtemp(prefix="catalog-app-upload-"))
    recent = Path(tempfile.mkdtemp(prefix="catalog-app-upload-"))
    original = tmp_path / "orders.csv"
    original.write_text("keep me\n", encoding="utf-8")
    old_time = time.time() - 90000
    os.utime(old, (old_time, old_time))
    try:
        cleanup_old_upload_folders()
        assert not old.exists()
        assert recent.is_dir()
        assert original.is_file()
        create_app("test-token")
        assert recent.is_dir()
    finally:
        if old.exists():
            old.rmdir()
        if recent.exists():
            recent.rmdir()

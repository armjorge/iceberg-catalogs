"""Local FastAPI server for the catalog page."""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import tempfile
import time
import webbrowser
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from catalog.app import api
from catalog.load.rules import RuleError
from catalog.load.settings import read_rules_folder, save_rules_folder
from catalog.load.upload import resolve_rules_folder

TOKEN = ""
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


def web_root() -> Path:
    override = os.environ.get("CATALOG_WEB_ROOT")
    if override:
        return Path(override)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "web"
        if (candidate / "index.html").is_file():
            return candidate
    return Path.cwd() / "web"


def create_app(token: str | None = None) -> FastAPI:
    global TOKEN
    TOKEN = token or os.environ.get("CATALOG_APP_TOKEN") or secrets.token_urlsafe(32)
    cleanup_old_upload_folders()
    app = FastAPI(title="Iceberg catalog", docs_url=None, redoc_url=None)
    root = web_root()
    if root.is_dir():
        app.mount("/static", StaticFiles(directory=root), name="static")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0].lower()
        allowed = set(ALLOWED_HOSTS)
        if os.environ.get("CATALOG_TEST") == "1":
            allowed.add("testserver")
        if host not in allowed:
            return JSONResponse({"error": "this page accepts requests only from its own address"}, status_code=403)
        if request.url.path.startswith("/api/"):
            given = (
                request.headers.get("x-catalog-token")
                or request.query_params.get("token")
                or request.cookies.get("catalog_token")
            )
            if given != TOKEN:
                return JSONResponse({"error": "this request is missing the page token"}, status_code=403)
        response = await call_next(request)
        if request.query_params.get("token") == TOKEN:
            response.set_cookie("catalog_token", TOKEN, httponly=True, samesite="strict")
        return response

    @app.get("/")
    def index(request: Request):
        given = request.query_params.get("token") or request.cookies.get("catalog_token")
        if given != TOKEN:
            return JSONResponse({"error": "this request is missing the page token"}, status_code=403)
        page = web_root() / "index.html"
        return FileResponse(page)

    @app.get("/api/status")
    def api_status():
        return api.status()

    @app.post("/api/rules-folder")
    async def api_rules(request: Request):
        payload = await request.json()
        return _call(lambda: api.remember_rules(payload.get("folder") or ""))

    @app.get("/api/catalog")
    def api_catalog(initiative: str | None = None, search: str = "", tags: str = "", mode: str = "all"):
        selected = [item for item in tags.split(",") if item]
        return _call(lambda: api.catalog_list(initiative, search, selected, mode))

    @app.get("/api/table/{dataset}")
    def api_table(dataset: str):
        return _call(lambda: api.table_detail(dataset))

    @app.post("/api/preview")
    async def api_preview(dataset: str = Form(...), files: list[UploadFile] = File(...), leave_out: str = Form("[]")):
        import json

        folder, paths = await _store_uploads(files)
        try:
            try:
                flags = json.loads(leave_out or "[]")
            except json.JSONDecodeError:
                return JSONResponse({"error": "leave_out must be a JSON list"}, status_code=400)
            return _call(lambda: api.preview_uploads(dataset, paths, flags))
        finally:
            _delete_upload_folder(folder)

    @app.get("/api/suggest-date")
    def api_suggest_date(name: str):
        from catalog.load.upload import suggest_file_date

        return {"file_date": suggest_file_date(name)}

    @app.post("/api/load")
    async def api_load(request: Request):
        payload = await request.json()
        return _call(lambda: api.load_uploads(payload["dataset"], payload.get("files") or [], confirm=bool(payload.get("confirm"))))

    @app.post("/api/draft")
    async def api_draft(
        dataset: str = Form(...),
        schema_mode: str = Form(...),
        files: list[UploadFile] = File(default=[]),
    ):
        folder, paths = (None, [])
        if files:
            folder, paths = await _store_uploads(files)
        try:
            return _call(lambda: api.draft_many(paths, dataset, schema_mode))
        finally:
            _delete_upload_folder(folder)

    @app.post("/api/dataset")
    async def api_save_dataset(request: Request):
        payload = await request.json()
        return _call(
            lambda: api.save_dataset_rule(
                payload["dataset"],
                payload["rule"],
                confirm=bool(payload.get("confirm")),
                replace=bool(payload.get("replace")),
                initiative=payload.get("initiative") or "",
                database=payload.get("database") or "",
            )
        )

    @app.get("/api/initiatives")
    def api_initiatives():
        return _call(api.list_saved_initiatives)

    @app.post("/api/initiatives")
    async def api_save_initiatives(request: Request):
        payload = await request.json()
        return _call(lambda: api.save_initiative_list(payload.get("initiatives") or []))

    @app.post("/api/initiatives/rename")
    async def api_rename_initiative(request: Request):
        payload = await request.json()
        return _call(lambda: api.rename_saved_initiative(payload.get("old") or "", payload.get("new") or ""))

    @app.post("/api/file-date")
    async def api_file_date(request: Request):
        payload = await request.json()
        return _call(lambda: api.correct_loaded_date(payload["dataset"], payload["file_id"], payload["file_date"]))

    @app.post("/api/schema-switch")
    async def api_schema_switch(request: Request):
        payload = await request.json()
        return _call(lambda: api.switch_schema(payload["dataset"], payload["schema"], confirm=bool(payload.get("confirm"))))

    @app.post("/api/warehouse")
    async def api_warehouse(request: Request):
        payload = await request.json()
        return _call(
            lambda: api.warehouse_connect(
                payload.get("databases") or [],
                confirm=bool(payload.get("confirm")),
                replace_key=bool(payload.get("replace_key")),
            )
        )

    @app.get("/api/warehouse/setup")
    def api_warehouse_setup():
        return _call(api.warehouse_setup)

    @app.get("/api/table/{dataset}/query")
    def api_table_query(dataset: str):
        return _call(lambda: api.copy_table_query(dataset))

    @app.get("/api/rule/{dataset}")
    def api_rule(dataset: str):
        return _call(lambda: api.table_detail(dataset))

    @app.post("/api/rule/{dataset}")
    async def api_save_rule(dataset: str, request: Request):
        payload = await request.json()
        return _call(lambda: api.save_rule_document(dataset, payload.get("rule") or {}, confirm=bool(payload.get("confirm"))))

    @app.post("/api/rule/{dataset}/test")
    async def api_test_rule(dataset: str, file: UploadFile = File(...), rule: str = Form("")):
        import json

        folder, paths = await _store_uploads([file])
        try:
            try:
                document = json.loads(rule) if rule else None
            except json.JSONDecodeError:
                return JSONResponse({"error": "the rule must be JSON"}, status_code=400)
            return _call(lambda: api.test_rule_file(dataset, paths[0], document))
        finally:
            _delete_upload_folder(folder)

    @app.post("/api/inspect")
    async def api_inspect(file: UploadFile = File(...)):
        folder, paths = await _store_uploads([file])
        try:
            return _call(lambda: api.inspect_read_file(paths[0]))
        finally:
            _delete_upload_folder(folder)

    @app.post("/api/markdown")
    async def api_markdown(request: Request):
        payload = await request.json()
        return api.render(payload.get("text") or "")

    @app.get("/api/description/{target}")
    def api_get_description(target: str):
        return _call(lambda: api.get_description(target))

    @app.post("/api/description/{target}")
    async def api_put_description(target: str, request: Request):
        payload = await request.json()
        return _call(lambda: api.put_description(target, payload))

    @app.post("/api/tags/database/{database}")
    async def api_db_tags(database: str, request: Request):
        payload = await request.json()
        return _call(lambda: api.put_database_tags(database, payload.get("tags") or []))

    @app.post("/api/tags/table/{dataset}")
    async def api_table_tags(dataset: str, request: Request):
        payload = await request.json()
        return _call(lambda: api.put_table_tags(dataset, payload.get("tags") or []))

    @app.get("/api/tags/{tag}/usage")
    def api_tag_usage(tag: str):
        return _call(lambda: api.tag_usage(tag))

    @app.post("/api/tags/rename")
    async def api_rename_tag(request: Request):
        payload = await request.json()
        return _call(lambda: api.rename_one_tag(payload["old"], payload["new"]))

    @app.post("/api/tags/delete")
    async def api_delete_tag(request: Request):
        payload = await request.json()
        return _call(lambda: api.delete_one_tag(payload["tag"]))

    @app.get("/api/github")
    def api_github_preview():
        return _call(api.github_preview)

    @app.post("/api/github")
    async def api_github_save(request: Request):
        payload = await request.json()
        return _call(lambda: api.github_save(payload.get("files")))

    @app.post("/api/publish")
    async def api_publish(request: Request):
        payload = await request.json()
        return _call(lambda: api.publish_description(payload["target"], confirm=bool(payload.get("confirm"))))

    @app.post("/api/stage-load")
    async def api_stage_load(
        dataset: str = Form(...),
        confirm: str = Form("false"),
        payload: str = Form("[]"),
        files: list[UploadFile] = File(...),
    ):
        import json

        folder, paths = await _store_uploads(files)
        try:
            try:
                items_meta = json.loads(payload)
            except json.JSONDecodeError:
                return JSONResponse({"error": "payload must be a JSON list"}, status_code=400)
            items = []
            for index, path in enumerate(paths):
                meta = items_meta[index] if index < len(items_meta) else {}
                items.append(
                    {
                        "path": str(path),
                        "file_date": meta.get("file_date") or "",
                        "source_url": meta.get("source_url") or "",
                        "notes": meta.get("notes") or "",
                        "yes": bool(meta.get("yes")),
                        "leave_out": bool(meta.get("leave_out")),
                    }
                )
            return _call(lambda: api.load_uploads(dataset, items, confirm=confirm.lower() in {"1", "true", "yes"}))
        finally:
            _delete_upload_folder(folder)

    return app


def _call(fn):
    try:
        return fn()
    except (RuleError, Exception) as exc:
        from catalog.docs.store import DocsError

        if isinstance(exc, (RuleError, DocsError)):
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse({"error": str(exc)}, status_code=400)


async def _store_uploads(files: list[UploadFile]) -> tuple[Path, list[Path]]:
    folder = Path(tempfile.mkdtemp(prefix="catalog-app-upload-"))
    saved = []
    try:
        for item in files:
            name = Path(item.filename or "upload.bin").name
            target = folder / name
            target.write_bytes(await item.read())
            saved.append(target)
        return folder, saved
    except Exception:
        _delete_upload_folder(folder)
        raise


def _delete_upload_folder(folder: Path | None) -> None:
    if folder is None:
        return
    shutil.rmtree(folder, ignore_errors=True)


def cleanup_old_upload_folders(max_age_seconds: int = 86400) -> None:
    root = Path(tempfile.gettempdir())
    cutoff = time.time() - max_age_seconds
    for path in root.glob("catalog-app-upload-*"):
        try:
            if path.is_dir() and path.stat().st_mtime < cutoff:
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            continue


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="catalog-app")
    parser.add_argument("--rules")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    if args.rules:
        resolve_rules_folder(args.rules)
    elif read_rules_folder() is None:
        pass
    cleanup_old_upload_folders()
    token = secrets.token_urlsafe(32)
    app = create_app(token)
    url = f"http://127.0.0.1:{args.port}/?token={token}"
    print(url)
    if not args.no_browser and os.environ.get("CATALOG_APP_NO_BROWSER") != "1":
        webbrowser.open(url)
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

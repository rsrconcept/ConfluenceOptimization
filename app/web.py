"""FastAPI web application for Rabo NextGen Confluence."""
import logging
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agent import make_agent
from app.config import settings
from app.confluence import ConfluenceError
from app.documents import UploadRejected

logger = logging.getLogger(__name__)

STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Rabo NextGen Confluence")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

agent = make_agent()


def _confluence_http_error(e: ConfluenceError) -> HTTPException:
    return HTTPException(status_code=e.status_code if e.status_code in (401, 403, 404) else 503, detail=e.message)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
async def status():
    return await agent.status()


@app.post("/api/ask")
async def ask_question(request: dict):
    question = str(request.get("question", "")).strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question required")
    try:
        return await agent.ask(question, scope="confluence")
    except ConfluenceError as e:
        raise _confluence_http_error(e)
    except Exception:
        logger.exception("Ask failed")
        raise HTTPException(status_code=500, detail="Something went wrong while answering")


@app.post("/api/search")
async def search_pages(request: dict):
    query = str(request.get("query", "")).strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query required")
    try:
        return {"pages": await agent.search(query)}
    except ConfluenceError as e:
        raise _confluence_http_error(e)


@app.get("/api/page/{page_id}")
async def get_page(page_id: str):
    try:
        return await agent.read_page(page_id)
    except ConfluenceError as e:
        raise _confluence_http_error(e)


@app.post("/api/explain")
async def explain_file(file: UploadFile = File(...)):
    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File too large (max {settings.max_upload_mb} MB)")

    # Only the extension of the client's filename is used, never the name itself.
    with tempfile.NamedTemporaryFile(suffix=Path(file.filename or "").suffix, delete=False) as tmp:
        tmp.write(content)
    path = Path(tmp.name)
    try:
        return await agent.explain_path(str(path))
    except (UploadRejected, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        path.unlink(missing_ok=True)


@app.on_event("shutdown")
async def shutdown():
    await agent.close()

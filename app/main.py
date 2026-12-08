from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

import uvicorn
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.aws_client import VaultDropAWSClient

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app = FastAPI(
    title="VaultDrop SaaS",
    description="Secure file drop & audit portal backed by AWS S3 and DynamoDB.",
    version="1.0.0",
)

aws_client = VaultDropAWSClient()


@app.get("/", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    uploaded: Optional[str] = None,
    error: Optional[str] = None,
) -> HTMLResponse:
    health = aws_client.get_resource_health()
    files = aws_client.list_files()
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "request": request,
            "health": health,
            "files": files,
            "list_error": aws_client.last_error,
            "uploaded_file": uploaded,
            "error_message": error,
        },
    )


@app.get("/health")
async def health_check() -> Dict[str, Any]:
    health = aws_client.get_resource_health()
    return {
        "service": "VaultDrop SaaS",
        "status": "ok" if health["healthy"] else "degraded",
        **health,
    }


@app.get("/api/files")
async def api_list_files() -> List[Dict[str, Any]]:
    return aws_client.list_files()


@app.post("/api/files/upload")
async def api_upload_file(
    file: UploadFile = File(...),
    uploader: str = Form("anonymous"),
) -> Dict[str, Any]:
    try:
        file_bytes = await file.read()
        record = aws_client.upload_file(
            file_bytes=file_bytes,
            filename=file.filename or "unnamed.bin",
            content_type=file.content_type or "application/octet-stream",
            uploader=uploader,
        )
        return {"status": "uploaded", "file": record}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise HTTPException(status_code=502, detail=f"AWS upload failed: {exc}") from exc


@app.post("/upload")
async def form_upload_file(
    file: UploadFile = File(...),
    uploader: str = Form("anonymous"),
) -> RedirectResponse:
    try:
        file_bytes = await file.read()
        record = aws_client.upload_file(
            file_bytes=file_bytes,
            filename=file.filename or "unnamed.bin",
            content_type=file.content_type or "application/octet-stream",
            uploader=uploader,
        )
        return RedirectResponse(
            url=f"/?uploaded={quote_plus(record['filename'])}",
            status_code=303,
        )
    except Exception as exc:
        return RedirectResponse(
            url=f"/?error={quote_plus(str(exc))}",
            status_code=303,
        )


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8080)

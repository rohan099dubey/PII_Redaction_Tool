"""
PII Redaction Tool — FastAPI Backend

Serves the REST API for the web frontend and also serves the
static Next.js build in production.

Endpoints:
    POST /api/redact   — Upload .docx + mode → redacted file + entity map
    GET  /api/download/{task_id}/{filename} — Download result files
    GET  /api/health    — Health check
"""

import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from main import redact_document

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(
    title="PII Redaction Tool",
    description="Detect and redact PII from .docx documents",
    version="2.0.0",
)

# CORS for local development (Next.js dev server on port 3000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Directory for temporary processing files
WORK_DIR = os.path.join(tempfile.gettempdir(), "pii_redaction")
os.makedirs(WORK_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Preload spaCy model at startup (not per-request)
# ---------------------------------------------------------------------------

print("[API] Preloading spaCy model...")
from pii_detector import create_analyzer
from config import SPACY_MODEL
_analyzer = create_analyzer()
print(f"[API] Model '{SPACY_MODEL}' loaded. Server ready.")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok", "model": SPACY_MODEL}


@app.post("/api/redact")
async def redact(
    file: UploadFile = File(...),
    mode: str = Form("fake"),
):
    """
    Upload a .docx file and get it redacted.

    Args:
        file: The .docx file to redact.
        mode: "fake" (realistic replacements) or "blackout" (█████ bars).

    Returns:
        JSON with task_id, stats, and download URLs.
    """
    # Validate file type
    if not file.filename or not file.filename.lower().endswith(".docx"):
        raise HTTPException(
            status_code=400,
            detail="Only .docx files are supported.",
        )

    if mode not in ("fake", "blackout"):
        raise HTTPException(
            status_code=400,
            detail="Mode must be 'fake' or 'blackout'.",
        )

    # Create a working directory for this task
    task_id = str(uuid.uuid4())[:8]
    task_dir = os.path.join(WORK_DIR, task_id)
    os.makedirs(task_dir, exist_ok=True)

    try:
        # Save uploaded file
        safe_name = file.filename.replace(" ", "_")
        input_path = os.path.join(task_dir, safe_name)
        output_name = f"redacted_{safe_name}"
        output_path = os.path.join(task_dir, output_name)
        map_path = os.path.join(task_dir, "entity_map.json")

        with open(input_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        # Run the pipeline
        result = redact_document(
            input_path=input_path,
            output_path=output_path,
            mode=mode,
            entity_map_path=map_path,
        )

        # Read entity map for preview
        with open(map_path, "r", encoding="utf-8") as f:
            entity_map = json.load(f)

        # Build preview (first 20 entries)
        preview = []
        for key, val in list(entity_map.items())[:20]:
            preview.append({
                "original": val["original"],
                "replacement": val["replacement"],
                "type": val["type"],
            })

        return JSONResponse({
            "task_id": task_id,
            "mode": mode,
            "stats": {
                "total_entities": result["total_entities"],
                "unique_entities": result["unique_entities"],
                "by_type": result["by_type"],
                "definitions_extracted": result["definitions_count"],
                "segments_processed": result["segments_count"],
            },
            "downloads": {
                "redacted": f"/api/download/{task_id}/{output_name}",
                "entity_map": f"/api/download/{task_id}/entity_map.json",
            },
            "preview": preview,
        })

    except Exception as e:
        # Clean up on error
        shutil.rmtree(task_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/download/{task_id}/{filename}")
async def download(task_id: str, filename: str):
    """Download a result file (redacted doc or entity map)."""
    file_path = os.path.join(WORK_DIR, task_id, filename)

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found.")

    # Determine content type
    if filename.endswith(".docx"):
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif filename.endswith(".json"):
        media_type = "application/json"
    else:
        media_type = "application/octet-stream"

    return FileResponse(
        file_path,
        media_type=media_type,
        filename=filename,
    )


# ---------------------------------------------------------------------------
# Serve Next.js static build in production
# ---------------------------------------------------------------------------

FRONTEND_DIR = Path(__file__).parent / "frontend" / "out"
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

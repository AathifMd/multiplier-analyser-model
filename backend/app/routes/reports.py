from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.app.config import MAX_UPLOAD_BYTES, REPORTS_DIR
from backend.app.services.reports import analyze_uploaded_report, scan_reports

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/summary")
def report_summary() -> dict:
    try:
        return scan_reports(REPORTS_DIR)
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(status_code=500, detail="Unable to scan the configured report directory.") from error


@router.post("/analyze")
async def analyze_report(file: UploadFile = File(...)) -> dict:
    file_name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if not file_name.lower().endswith(".rpt"):
        raise HTTPException(status_code=415, detail="Upload a Vivado report with the .rpt extension.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded report is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Report exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB upload limit.",
        )
    text = content.decode("utf-8", errors="replace")
    try:
        return analyze_uploaded_report(file_name, text)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

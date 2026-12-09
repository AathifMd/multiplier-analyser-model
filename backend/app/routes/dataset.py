from __future__ import annotations

from threading import Lock

from fastapi import APIRouter, HTTPException, Query

from backend.app.services.dataset import build_and_train, dataset_records, dataset_summary

router = APIRouter(prefix="/dataset", tags=["dataset"])
_build_lock = Lock()


@router.get("/summary")
def get_dataset_summary() -> dict:
    try:
        return dataset_summary()
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(status_code=500, detail="Unable to read the validated dataset summary.") from error


@router.get("/records")
def get_dataset_records(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> dict:
    try:
        return dataset_records(offset, limit)
    except OSError as error:
        raise HTTPException(status_code=500, detail="Unable to read dataset records.") from error


@router.post("/build")
def rebuild_dataset() -> dict:
    if not _build_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A dataset build is already in progress.")
    try:
        return build_and_train()
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(status_code=500, detail="Dataset build failed while reading or writing files.") from error
    finally:
        _build_lock.release()

from __future__ import annotations

import json

from fastapi import APIRouter

from backend.app.config import MODELS_DIR

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str | bool]:
    manifest_path = MODELS_DIR / "manifest.json"
    model_ready = False
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        model_ready = any(
            item.get("status") == "trained"
            for item in manifest.get("targets", {}).values()
        )
    return {"status": "ok", "prediction_model_ready": model_ready}

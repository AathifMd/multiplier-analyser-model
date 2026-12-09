from __future__ import annotations

import json
from pathlib import Path
import joblib
import pandas as pd
import sklearn
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.config import MODELS_DIR

router = APIRouter(prefix="/predictions", tags=["predictions"])
PREDICTION_FEATURE_COLUMNS = ["architecture", "adder_type", "bit_width"]


class PredictionRequest(BaseModel):
    target: str = "lut_placed"
    architecture: str = Field(min_length=1, max_length=50)
    adder_type: str = Field(min_length=1, max_length=20)
    bit_width: int = Field(gt=0, le=4096)


def _manifest() -> dict:
    path = MODELS_DIR / "manifest.json"
    if not path.is_file():
        raise HTTPException(status_code=503, detail="No trained model manifest is available.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=503, detail="The trained model manifest is invalid.") from error


def _safe_model_path(path_value: str) -> Path:
    model_path = Path(path_value).resolve()
    try:
        model_path.relative_to(MODELS_DIR.resolve())
    except ValueError as error:
        raise HTTPException(status_code=503, detail="Model path is outside the configured model directory.") from error
    return model_path


def _validate_model_schema(manifest: dict) -> None:
    if manifest.get("feature_columns") != PREDICTION_FEATURE_COLUMNS:
        raise HTTPException(status_code=503, detail="The trained model feature definition is invalid.")
    if manifest.get("scikit_learn_version") != sklearn.__version__:
        raise HTTPException(
            status_code=503,
            detail="The trained model was serialized with a different scikit-learn version.",
        )


@router.get("/status")
def prediction_status() -> dict:
    manifest = _manifest()
    _validate_model_schema(manifest)
    return {
        "available": any(
            target.get("status") == "trained" and _safe_model_path(target["model_path"]).is_file()
            for target in manifest.get("targets", {}).values()
            if target.get("model_path")
        ),
        "targets": {
            name: {
                "status": target["status"],
                "reason": target.get("reason"),
                "model": target.get("selected_model"),
                "target_definition": target.get("target_definition"),
                "unit": target.get("target_unit"),
                "eligible_samples": target.get("eligible_samples", 0),
                "metrics": target.get("holdout_metrics"),
                "supported_inputs": target.get("supported_inputs", []),
            }
            for name, target in manifest.get("targets", {}).items()
        },
        "limitations": manifest.get("limitations", []),
    }


@router.post("")
def predict(request: PredictionRequest) -> dict:
    manifest = _manifest()
    _validate_model_schema(manifest)
    target = manifest.get("targets", {}).get(request.target)
    if not target or target.get("status") != "trained":
        reason = target.get("reason") if target else "The requested target is not configured."
        raise HTTPException(status_code=503, detail=reason)
    if target.get("target_column") != request.target or not target.get("target_unit"):
        raise HTTPException(
            status_code=503,
            detail="The trained model target definition or unit is invalid.",
        )
    inputs = {
        "architecture": request.architecture,
        "adder_type": request.adder_type,
        "bit_width": request.bit_width,
    }
    if inputs not in target.get("supported_inputs", []):
        raise HTTPException(
            status_code=422,
            detail="This architecture, adder, and bit-width combination is not present in the validated dataset.",
        )
    model_path = _safe_model_path(target["model_path"])
    if not model_path.is_file():
        raise HTTPException(status_code=503, detail="The trained model artifact is missing.")
    try:
        model = joblib.load(model_path)
        value = float(model.predict(pd.DataFrame([inputs]))[0])
    except (OSError, ValueError, TypeError, AttributeError, ImportError) as error:
        raise HTTPException(status_code=500, detail="Prediction failed while loading or running the trained model.") from error
    return {
        "target": request.target,
        "target_definition": target["target_definition"],
        "prediction": value,
        "unit": target["target_unit"],
        "inputs": inputs,
        "model": target["selected_model"],
        "eligible_samples": target["eligible_samples"],
        "holdout_metrics": target["holdout_metrics"],
        "evaluation": target["evaluation"],
        "caveat": "Estimate from real Vivado observations; only validated observed input combinations are supported.",
    }

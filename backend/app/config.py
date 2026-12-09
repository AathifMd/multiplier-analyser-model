from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
REPORTS_DIR = Path(os.environ.get("ZENTRA_REPORTS_DIR", ROOT_DIR / "multidisciplinary2.runs")).resolve()
DATASET_DIR = Path(os.environ.get("ZENTRA_DATASET_DIR", ROOT_DIR / "ml" / "dataset")).resolve()
MODELS_DIR = Path(
    os.environ.get("ZENTRA_MODELS_DIR", ROOT_DIR / "ml" / "models" / "lut_verified")
).resolve()
MAX_UPLOAD_BYTES = int(os.environ.get("ZENTRA_MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "ZENTRA_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import CORS_ORIGINS
from backend.app.routes import dataset, health, predictions, reports

app = FastAPI(
    title="ZENTRA API",
    description="Provenance-aware Vivado report analysis and target-specific synthesis prediction.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(health.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(dataset.router, prefix="/api")
app.include_router(predictions.router, prefix="/api")

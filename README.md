# ZENTRA

ZENTRA is a focused VLSI research tool for analyzing Vivado reports, predicting measured implementation targets, and explaining results. Prediction is the primary workflow; estimates are shown only for targets and input combinations supported by validated source data.

## Data integrity

- The report parser reads `multidisciplinary2.runs` recursively and does not modify Vivado report files.
- Consolidation requires report names declared by adjacent `gen_run.xml` metadata and an exact run/design match. Unmatched or stale reports remain in the audit but are not added to the curated table.
- Architecture, adder type, and operand width come from the active Vivado run configuration, not run-folder suffixes.
- Missing values remain missing. The inspected timing reports have no user-specified constraints, so they do not provide an eligible timing label. The inspected power reports have low confidence and are not eligible for power training.
- Uploaded reports are parsed in memory. They are not added to training because an isolated upload cannot establish trusted run provenance.
- Dataset validation and model eligibility are target-specific: absent timing and low-confidence power do not invalidate a source-verified LUT label.

The original dataset and its parser audit remain under `ml/dataset/`. The active LUT training dataset is kept separately in `ml/dataset/lut_verified/`, and the active API model and manifest are under `ml/models/lut_verified/`. Existing root-level CSV and model artifacts are retained as historical inputs; they are not overwritten by the LUT verification workflow.

## Requirements

- Python 3.12 or newer
- Node.js and npm

Install the backend and ML dependencies from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Install frontend dependencies:

```powershell
npm install
```

## Build the real dataset and models

Create a fresh report extraction without overwriting the existing dataset, verify its LUT labels against the matching implementation reports and `gen_run.xml`, then train the LUT model:

```powershell
.\.venv\Scripts\python.exe -m ml.scripts.parse_reports --output-dir ml\dataset\source_rebuild
.\.venv\Scripts\python.exe -m ml.scripts.prepare_lut_dataset --dataset ml\dataset\source_rebuild\vlsi_metrics.csv --output ml\dataset\lut_verified\vlsi_metrics.csv
.\.venv\Scripts\python.exe -m ml.scripts.train_models --dataset ml\dataset\lut_verified\vlsi_metrics.csv --validation ml\dataset\lut_verified\validation_summary.json --models-dir ml\models\lut_verified --targets lut_placed
```

The report parser writes into `ml/dataset/source_rebuild/`:

- `vlsi_metrics.csv` — consolidated run/design records
- `report_audit.jsonl` — report-by-report provenance, parse status, and warnings
- `parse_summary.json` — report inventory and consolidation counts

The LUT preparation step writes only rows whose placed LUT count, report design, device, active source metadata, and exact Vivado output association agree. It leaves the input CSV untouched and records every excluded row and reason in `lut_dataset_audit.json`; its report-by-report verification summary is `source_validation_summary.json`. Training writes its target eligibility summary, model, and manifest alongside the verified LUT CSV. The `--targets lut_placed` option and API rebuild path explicitly prevent delay or power training in this phase. The manifest records supported observed inputs and grouped holdout metrics; treat those metrics as a small-data research evaluation, not a generalization guarantee.

To use a different Vivado run folder or output locations, set these optional environment variables before running the commands:

```powershell
$env:ZENTRA_REPORTS_DIR = "D:\vivado-project\project.runs"
$env:ZENTRA_DATASET_DIR = "D:\zentra-data\dataset"
$env:ZENTRA_MODELS_DIR = "D:\zentra-data\models"
```

## Run the application

Start the API from the repository root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal, start the frontend:

```powershell
npm run dev
```

Vite proxies `/api` requests to `http://127.0.0.1:8000`. Set `VITE_API_BASE_URL` at frontend build time only if the API is hosted elsewhere. The backend supports `ZENTRA_CORS_ORIGINS` as a comma-separated allowlist and limits report uploads to 20 MiB by default (`ZENTRA_MAX_UPLOAD_BYTES`).

## API

- `GET /api/health` — backend and model readiness
- `GET /api/reports/summary` — read-only configured report inventory
- `POST /api/reports/analyze` — analyze one `.rpt` multipart upload in memory
- `GET /api/dataset/summary` — dataset coverage, validation, and model readiness
- `GET /api/dataset/records?offset=0&limit=50` — paginated curated records
- `POST /api/dataset/build` — build a separate source snapshot, verify placed LUT records, and train eligible models without replacing the original CSV or root-level model artifacts
- `GET /api/predictions/status` — trained targets and supported observed input combinations
- `POST /api/predictions` — predict an available target for a supported configuration

The prediction page currently exposes only model-ready targets. It does not synthesize browser-side demo values or extrapolate to unobserved configurations. The assistant provides contextual explanations of extracted reports, prediction provenance, model evaluation, and unavailable targets.

## Tests and frontend checks

Run the parser, validation, and API tests:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s ml\tests -v
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
```

Run the frontend linter and production build:

```powershell
npm run lint
npm run build
```

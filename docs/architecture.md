# Architecture

The project has three main parts:

- The static frontend in `frontend/` accepts article text and sends it to the
  API.
- The FastAPI application in `backend/main.py` loads a trained pipeline from
  `models/baseline_model.joblib` (or `MODEL_PATH`) and exposes `/health` and
  `/classify`.
- Shared dataset-loading, text-preprocessing, and model-training code lives
  under `src/`.

For classification, the API preprocesses the submitted text, calls the loaded
pipeline, and returns its predicted category, confidence score, and suggested
department. CORS origins are configurable with `ALLOWED_ORIGINS`.

The training scripts read `data/raw/bbc_data.csv`, save model artifacts under
`models/`, and write evaluation results and figures under `reports/`. Datasets
and model artifacts are kept local and excluded from Git.

from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import joblib
import numpy as np
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from src.preprocessing.text_preprocessing import preprocess_text
from src.summarization.summarizer import summarize_text


logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

load_dotenv(BACKEND_DIR / ".env")

model_path = Path(
    os.getenv(
        "MODEL_PATH",
        "models/baseline_model.joblib"
    )
)

MODEL_PATH = (
    model_path
    if model_path.is_absolute()
    else PROJECT_ROOT / model_path
).resolve()


DEPARTMENT_MAP: dict[str, str] = {
    "business": "Finance & Corporate Strategy",
    "entertainment": "Brand, Media & Communications",
    "politics": "Public Policy & Legal Affairs",
    "sport": "Events, Sponsorships & Community",
    "tech": "Engineering & Product Operations",
}

DEFAULT_DEPARTMENT = "General Operations & Triage"


def get_routing_department(label: str) -> str:
    return DEPARTMENT_MAP.get(
        label.strip().lower(),
        DEFAULT_DEPARTMENT
    )


class ClassifyRequest(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        max_length=250_000,
        description="Document content to classify and summarize"
    )


class ClassifyResponse(BaseModel):
    label: str
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0
    )
    suggestion: str
    summary: str


def compute_confidence(model: Any, text: str) -> float:

    if hasattr(model, "predict_proba"):
        probs = model.predict_proba([text])[0]
        return float(np.max(probs))

    if hasattr(model, "decision_function"):
        scores = np.asarray(
            model.decision_function([text])[0],
            dtype=float
        )

        if scores.ndim == 0:
            return float(1.0 / (1.0 + np.exp(-scores)))

        shifted = scores - np.max(scores)
        exp_scores = np.exp(shifted)
        probs = exp_scores / np.sum(exp_scores)

        return float(np.max(probs))

    return 1.0


@asynccontextmanager
async def lifespan(app: FastAPI):

    try:
        app.state.pipeline = joblib.load(MODEL_PATH)

        logger.info(
            "Classification model loaded successfully from: %s",
            MODEL_PATH
        )

    except Exception as exc:
        raise RuntimeError(
            f"Failed to load model from '{MODEL_PATH}': {exc}"
        ) from exc

    yield

    app.state.pipeline = None


app = FastAPI(
    title="DocClassifier API",
    version="2.0.0",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:

    loaded = getattr(app.state, "pipeline", None) is not None

    return {
        "status": "ok" if loaded else "degraded"
    }


@app.post("/classify", response_model=ClassifyResponse)
def classify_document(
    payload: ClassifyRequest
) -> ClassifyResponse:

    cleaned_text = payload.text.strip()

    if not cleaned_text:
        raise HTTPException(
            status_code=422,
            detail="Document text cannot be empty or whitespace only."
        )

    pipeline = getattr(app.state, "pipeline", None)

    if pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Classification model is not loaded."
        )

    try:

        processed_text = preprocess_text(cleaned_text)

        predicted_label = str(
            pipeline.predict([processed_text])[0]
        )

        confidence = compute_confidence(
            pipeline,
            processed_text
        )

        summary = summarize_text(cleaned_text)

    except Exception:

        logger.exception(
            "Document classification or summarization failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Document processing failed."
        ) from None

    return ClassifyResponse(
        label=predicted_label,
        confidence=round(confidence, 4),
        suggestion=get_routing_department(predicted_label),
        summary=summary
    )
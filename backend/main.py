from contextlib import asynccontextmanager
import logging
import re

import torch

from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    AutoModelForSeq2SeqLM,
)

from langdetect import detect, LangDetectException, DetectorFactory

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.summarization.summarizer import summarize_text



logger = logging.getLogger(__name__)

DetectorFactory.seed = 0

HF_REPO = "ahmedsh-12/document-classifier-model"

MODEL_REVISION = "7fd2c534b9c5f9df70930a523ff16877a1906f26"


DEPARTMENT_MAP = {
    "business": "Finance & Corporate Strategy",
    "entertainment": "Brand, Media & Communications",
    "politics": "Public Policy & Legal Affairs",
    "sport": "Events, Sponsorships & Community",
    "tech": "Engineering & Product Operations",
}

DEFAULT_DEPARTMENT = "General Operations & Triage"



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



def detect_text_language(text: str) -> str:

    arabic_chars = re.findall(r"[\u0600-\u06FF]", text)

    english_chars = re.findall(r"[a-zA-Z]", text)

    if arabic_chars and english_chars:

        if len(arabic_chars) > len(english_chars) * 0.2:

            if len(english_chars) > len(arabic_chars) * 0.2:

                raise ValueError(
                    "Mixed Arabic and English text is not supported."
                )

    if arabic_chars:
        return "ar"

    try:

        language = detect(text)

        if language == "en":
            return "en"

        raise ValueError(
            "Only Arabic and English are supported."
        )

    except LangDetectException:

        raise ValueError(
            "Unable to detect the text language."
        )


def validate_text(text: str, language: str):

    text = text.strip()

    if len(text) < 50:

        raise ValueError(
            "Text is too short. Please enter a complete news article."
        )

    words = text.split()

    if len(words) < 8:

        raise ValueError(
            "Please enter a meaningful news article."
        )

    alphabetic_chars = re.findall(
        r"[a-zA-Z\u0600-\u06FF]",
        text
    )

    if len(alphabetic_chars) / max(len(text), 1) < 0.60:

        raise ValueError(
            "Invalid text. Please enter a meaningful article."
        )

    if language == "en":

        english_words = re.findall(
            r"[a-zA-Z]+",
            text.lower()
        )

        if len(english_words) < 8:

            raise ValueError(
                "Please enter a valid English article."
            )

        vowels = sum(
            1 for char in text.lower()
            if char in "aeiou"
        )

        letters = sum(
            1 for char in text.lower()
            if char.isalpha()
        )

        if letters > 0 and vowels / letters < 0.12:

            raise ValueError(
                "Invalid English text. Please enter a meaningful article."
            )


def translate_text(text, tokenizer, model, device):

    inputs = tokenizer(
        text,
        return_tensors="pt",
        truncation=True,
        max_length=512
    )

    inputs = {
        key: value.to(device)
        for key, value in inputs.items()
    }

    with torch.no_grad():

        translated_ids = model.generate(
            **inputs,
            max_length=512,
            num_beams=4
        )

    translated_text = tokenizer.decode(
        translated_ids[0],
        skip_special_tokens=True
    )

    return translated_text


def get_routing_department(label: str) -> str:

    return DEPARTMENT_MAP.get(
        label.strip().lower(),
        DEFAULT_DEPARTMENT
    )


@asynccontextmanager
async def lifespan(app: FastAPI):

    try:

        device = torch.device(
            "cuda" if torch.cuda.is_available() else "cpu"
        )

        logger.info("Loading models from Hugging Face...")
        logger.info("Repository: %s", HF_REPO)
        logger.info("Revision: %s", MODEL_REVISION)


        logger.info("Loading classification model...")

        app.state.classifier_tokenizer = (
            AutoTokenizer.from_pretrained(
                HF_REPO,
                revision=MODEL_REVISION
            )
        )

        app.state.classifier_model = (
            AutoModelForSequenceClassification.from_pretrained(
                HF_REPO,
                revision=MODEL_REVISION
            )
        )

        app.state.classifier_model.to(device)

        app.state.classifier_model.eval()

        logger.info("Classification model loaded successfully.")


        logger.info("Loading Arabic to English model...")

        app.state.ar_en_tokenizer = (
            AutoTokenizer.from_pretrained(
                HF_REPO,
                subfolder="translator_ar_en",
                revision=MODEL_REVISION
            )
        )

        app.state.ar_en_model = (
            AutoModelForSeq2SeqLM.from_pretrained(
                HF_REPO,
                subfolder="translator_ar_en",
                revision=MODEL_REVISION
            )
        )

        app.state.ar_en_model.to(device)

        app.state.ar_en_model.eval()

        logger.info("Arabic to English model loaded successfully.")

        logger.info("Loading English to Arabic model...")

        app.state.en_ar_tokenizer = (
            AutoTokenizer.from_pretrained(
                HF_REPO,
                subfolder="translator_en_ar",
                revision=MODEL_REVISION
            )
        )

        app.state.en_ar_model = (
            AutoModelForSeq2SeqLM.from_pretrained(
                HF_REPO,
                subfolder="translator_en_ar",
                revision=MODEL_REVISION
            )
        )

        app.state.en_ar_model.to(device)

        app.state.en_ar_model.eval()

        logger.info("English to Arabic model loaded successfully.")


        app.state.device = device

        logger.info("All models loaded successfully.")
        logger.info("Classification device: %s", device)

    except Exception as exc:

        logger.exception("Failed to load models.")

        raise RuntimeError(
            f"Model loading failed: {exc}"
        ) from exc

    yield

    # Cleanup
    app.state.classifier_model = None
    app.state.classifier_tokenizer = None

    app.state.ar_en_model = None
    app.state.ar_en_tokenizer = None

    app.state.en_ar_model = None
    app.state.en_ar_tokenizer = None



app = FastAPI(
    title="DocClassifier API",
    version="5.0.0",
    lifespan=lifespan
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.get("/health")
def health():

    loaded = (
        getattr(app.state, "classifier_model", None) is not None
        and getattr(app.state, "ar_en_model", None) is not None
        and getattr(app.state, "en_ar_model", None) is not None
    )

    return {
        "status": "ok" if loaded else "degraded"
    }



@app.post(
    "/classify",
    response_model=ClassifyResponse
)
def classify_document(payload: ClassifyRequest):

    original_text = payload.text.strip()

    if not original_text:

        raise HTTPException(
            status_code=422,
            detail="Document text cannot be empty."
        )

    try:

        language = detect_text_language(original_text)


        validate_text(original_text, language)

        if language == "ar":

            english_text = translate_text(
                original_text,
                app.state.ar_en_tokenizer,
                app.state.ar_en_model,
                app.state.device
            )

        else:

            english_text = original_text

        tokenizer = app.state.classifier_tokenizer

        model = app.state.classifier_model

        inputs = tokenizer(
            english_text,
            return_tensors="pt",
            truncation=True,
            max_length=512,
            padding=True
        )

        inputs = {
            key: value.to(app.state.device)
            for key, value in inputs.items()
        }

        with torch.no_grad():

            outputs = model(**inputs)

            probabilities = torch.softmax(
                outputs.logits,
                dim=1
            )

            predicted_id = torch.argmax(
                probabilities,
                dim=1
            ).item()

            confidence = probabilities[0][predicted_id].item()

        predicted_label = model.config.id2label[predicted_id]

        summary = summarize_text(english_text)

        if language == "ar":

            summary = translate_text(
                summary,
                app.state.en_ar_tokenizer,
                app.state.en_ar_model,
                app.state.device
            )

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except Exception:

        logger.exception("Document processing failed.")

        raise HTTPException(
            status_code=500,
            detail="Document processing failed."
        )

    return ClassifyResponse(
        label=predicted_label,
        confidence=round(confidence, 4),
        suggestion=get_routing_department(predicted_label),
        summary=summary
    )
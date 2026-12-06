"""
Inference for the fine-tuned Transformer news classifier.

Usage from Python (e.g. from the FastAPI backend):

    from src.models.predict_transformer import get_classifier
    clf = get_classifier()                 # loads the model once
    clf.predict("some article text ...")   # -> dict

Usage from the terminal (run from the project root):

    python src/models/predict_transformer.py "some article text ..."
    python src/models/predict_transformer.py --file article.txt
"""
import argparse
import json
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

# src/models/predict_transformer.py -> parents[2] is the project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_DIR = PROJECT_ROOT / "models" / "transformer" / "distilroberta-base"

# 512 tokens is roughly 2,500 characters, so anything past this is cut anyway.
# Limiting the characters only protects us from huge inputs.
MAX_INPUT_CHARS = 20_000


class TransformerClassifier:
    """Loads the fine-tuned checkpoint and classifies news articles."""

    def __init__(self, model_dir=DEFAULT_MODEL_DIR, device=None):
        model_dir = Path(model_dir)
        if not model_dir.exists():
            raise FileNotFoundError(
                f"Model folder not found: {model_dir}. "
                "Train the model first (notebooks/04_transformer_training.ipynb)."
            )

        # Use the same max_length the model was trained with
        self.max_length = 512
        config_path = model_dir / "training_config.json"
        if config_path.exists():
            with open(config_path, encoding="utf-8") as f:
                self.max_length = json.load(f)["max_length"]

        self.device = torch.device(
            device or ("cuda" if torch.cuda.is_available() else "cpu")
        )
        self.use_fp16 = self.device.type == "cuda"   # half precision only on GPU

        self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
        self.model = AutoModelForSequenceClassification.from_pretrained(
            str(model_dir)
        ).to(self.device)
        self.model.eval()   # turn off dropout

        self.id2label = {int(k): v for k, v in self.model.config.id2label.items()}

    @staticmethod
    def _validate(text):
        if not isinstance(text, str):
            raise ValueError("text must be a string")
        text = text.strip()
        if not text:
            raise ValueError("text must not be empty")
        return text[:MAX_INPUT_CHARS]

    def predict_batch(self, texts, batch_size=16):
        """Classify a list of texts. Returns one dict per text, in the same order."""
        clean = [self._validate(t) for t in texts]
        results = []

        for start in range(0, len(clean), batch_size):
            chunk = clean[start:start + batch_size]
            enc = self.tokenizer(
                chunk, truncation=True, max_length=self.max_length,
                padding=True, return_tensors="pt",
            ).to(self.device)

            with torch.inference_mode(), torch.autocast(
                device_type=self.device.type, dtype=torch.float16,
                enabled=self.use_fp16,
            ):
                logits = self.model(**enc).logits

            probs = torch.softmax(logits.float(), dim=-1).cpu()
            for p in probs:
                conf, idx = p.max(dim=0)
                results.append({
                    "predicted_category": self.id2label[int(idx)],
                    "confidence": round(float(conf), 4),
                    "scores": {self.id2label[i]: round(float(p[i]), 4)
                               for i in range(len(p))},
                })
        return results

    def predict(self, text):
        """Classify a single text."""
        return self.predict_batch([text])[0]


_classifier = None


def get_classifier():
    """Return one shared classifier (the model is loaded only the first time)."""
    global _classifier
    if _classifier is None:
        _classifier = TransformerClassifier()
    return _classifier


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Classify a news article.")
    parser.add_argument("text", nargs="?", help="the article text")
    parser.add_argument("--file", help="path to a UTF-8 text file")
    args = parser.parse_args()

    if args.file:
        article = Path(args.file).read_text(encoding="utf-8")
    elif args.text:
        article = args.text
    else:
        parser.error("give the text as an argument or use --file")

    print(json.dumps(get_classifier().predict(article), indent=2))
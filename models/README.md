# Model artifacts

Train models with `python src/models/train_baseline.py`. The training workflow
saves model pipelines and the TF-IDF vectorizer in this directory. The API
loads `baseline_model.joblib` by default; set `MODEL_PATH` to use another
pipeline.

Model artifacts are local and excluded from Git. See
[`../requirements-training.txt`](../requirements-training.txt) for training
dependencies.

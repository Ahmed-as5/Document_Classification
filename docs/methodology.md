# Methodology

The project classifies BBC news articles into Business, Entertainment,
Politics, Sport, or Tech. The source CSV is expected at
`data/raw/bbc_data.csv` and must provide `data` and `labels` columns. The data
loader drops duplicate rows and removes rows with missing article text or
labels.

Text preprocessing lowercases text, removes standalone numbers and
punctuation, tokenizes it, removes English stop words while retaining `no`,
`nor`, and `not`, then lemmatizes tokens using their part of speech.

The baseline training workflow splits the data into stratified 80% training
and 20% test sets with a fixed random seed. It compares Logistic Regression
and Linear SVM pipelines using TF-IDF features with up to 5,000 features and
unigrams plus bigrams. Macro F1 selects the saved baseline pipeline.

The evaluation script reports accuracy, macro F1, a classification report,
and confusion-matrix figures. Results are saved under `reports/`; the
evaluation figures are in `reports/figures/`.

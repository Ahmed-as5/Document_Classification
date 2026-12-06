# Model comparison: Transformer vs baseline

## Setup
- Dataset: `bbc_data.csv`, 2126 articles after removing duplicates, 5 classes: business, entertainment, politics, sport, tech.
- Test set: the same 426 articles used by the baseline (80/20 split, `random_state=42`, stratified).
  The test set was used once, for the final evaluation only.
- Transformer: `distilroberta-base`, fine-tuned on 1530 articles (+170 for validation),
  `max_length=512` (longer articles are truncated), 3 epochs, lr=3e-05, batch=8, seed=42.
  The best checkpoint (epoch 3) was chosen by validation Macro-F1.
- Baselines: Kareem's saved TF-IDF pipelines (Logistic Regression and Linear SVM), loaded without retraining,
  trained on the full 1700 training articles, using his preprocessing unchanged.
  The Transformer reads the raw text.

## Results on the test set
| model | accuracy | macro_precision | macro_recall | macro_f1 | n_errors | macro_f1_95%_CI |
|---|---|---|---|---|---|---|
| DistilRoBERTa (fine-tuned) | 0.9883 | 0.9877 | 0.9894 | 0.9883 | 5 | 0.9773 - 0.9977 |
| Logistic Regression (TF-IDF) | 0.9836 | 0.9838 | 0.9826 | 0.9832 | 7 | 0.9697 - 0.9934 |
| Linear SVM (TF-IDF) | 0.9789 | 0.9776 | 0.9788 | 0.9782 | 9 | 0.9641 - 0.9906 |

## Is the difference real? (exact McNemar test)
| baseline | only_transformer_correct | only_baseline_correct | p_value |
|---|---|---|---|
| Logistic Regression (TF-IDF) | 5 | 3 | 0.7266 |
| Linear SVM (TF-IDF) | 7 | 3 | 0.3438 |

The differences are NOT statistically significant (all McNemar p-values >= 0.05). With only 426 test articles we can say the Transformer made fewer errors on this test set, but we cannot claim it is better in general.

## Caveats
- The test set is small: one article is 0.23% accuracy, so the 95% intervals overlap a lot.
- One training run (one seed); we did not measure variation between runs.
- The Transformer trained on fewer examples (1530) than the baselines (1700).
- Near-duplicate articles exist across train and test (22 test articles have a train article with TF-IDF cosine >= 0.9),
  and 29% of articles contain a corrupted pound sign (`xc2xa3`). Both affect baselines and Transformer alike.
- Articles longer than 512 tokens are truncated for the Transformer; the baselines see the full text.

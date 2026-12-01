# Data

Place the source BBC news dataset at `data/raw/bbc_data.csv`. The CSV must
contain `data` (article text) and `labels` (category) columns. The loader
validates these columns, drops duplicate rows, and removes rows with missing
text or labels.

Raw and processed datasets are excluded from Git. Keep derived datasets in
`data/processed/`.

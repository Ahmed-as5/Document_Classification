# Error analysis: distilroberta-base

The model misclassified 5 of 426 test articles (accuracy 0.9883).

## Which confusions?
- business -> politics: 4
- entertainment -> tech: 1

## Truncation
- 146 of 426 test articles (34.3%) exceed 512 tokens and were truncated.
- Error rate on truncated articles: 4/146 = 2.7%;
  on non-truncated: 1/280 = 0.4%.
- With only 5 errors this is a hint, not a conclusion. For three of the four truncated errors,
  the article is only slightly over the limit (roughly 430-470 words), so little text was cut.
  The main pattern is topic overlap between business and politics.

## Comparison with the baselines (row ids of test errors)
- DistilRoBERTa (fine-tuned): [167, 370, 518, 543, 796]
- Logistic Regression (TF-IDF): [263, 370, 796, 1404, 1602, 1940, 2012]
- Linear SVM (TF-IDF): [167, 263, 389, 684, 788, 796, 1404, 1602, 1940]

Errors made by all three models: [796]

## Articles reviewed
### row 370: Aids and climate top Davos agenda
- true: **business** -> predicted: **politics** (confidence 0.8638, truncated: True)
- note: Davos / World Economic Forum agenda: business leaders, but the text is dominated by political topics (Blair's speech, Iran, Iraq, China). Real business-politics overlap. Also misclassified by Logistic Regression.

### row 796: G7 backs Africa debt relief plan
- true: **business** -> predicted: **politics** (confidence 0.9969, truncated: True)
- note: G7 debt relief: a finance topic dominated by political actors (Gordon Brown, US position). The longest of the errors (about 773 words), so a large part was cut by the token limit. Misclassified by all three models.

### row 518: Telegraph newspapers axe 90 jobs
- true: **business** -> predicted: **politics** (confidence 0.5266, truncated: True)
- note: Newspaper job cuts to fund new printing plants: a clear business story. The model was unsure (low confidence). Both baselines were correct. Cause not confirmed.

### row 167: New media battle for Bafta awards
- true: **entertainment** -> predicted: **tech** (confidence 0.9158, truncated: False)
- note: Bafta Interactive Awards: websites, digital TV and games sit between entertainment and tech. Genuinely ambiguous. Also misclassified by the SVM.

### row 543: US bank boss hails genius Smith
- true: **business** -> predicted: **politics** (confidence 0.9705, truncated: True)
- note: Greenspan lecture on Adam Smith hosted by the UK Chancellor: economics in a political setting. Both baselines were correct. Cause not confirmed.

## Limitations
- The notes above come from manually reading five articles; they are hypotheses, not proven causes.
- Row ids of all test predictions: `reports/transformer/test_predictions.csv` (article texts are not committed).

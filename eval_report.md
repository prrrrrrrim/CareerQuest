# CareerQuest evaluation report

Embedder: `tfidf` · samples: 12 synthetic resumes (4 roles x single-column / two-column PDF / DOCX)

## Per-file results

| file | layout detected | pages | bullet F1 | heading F1 | sections | text recall | cos before | cos after | impact before | impact after | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ai_engineer_docx.docx | docx | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.0759 | 0.1352 | 42 | 67 | 71.1 |
| ai_engineer_single.pdf | single-column | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.0759 | 0.1352 | 42 | 67 | 102.8 |
| ai_engineer_twocol.pdf | multi-column | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.0759 | 0.1352 | 42 | 67 | 22.5 |
| data_analyst_docx.docx | docx | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.1302 | 0.195 | 42 | 65 | 20.9 |
| data_analyst_single.pdf | single-column | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.1302 | 0.195 | 42 | 65 | 28.1 |
| data_analyst_twocol.pdf | multi-column | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.1302 | 0.195 | 42 | 65 | 24.8 |
| product_manager_docx.docx | docx | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.0806 | 0.115 | 39 | 63 | 18.4 |
| product_manager_single.pdf | single-column | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.0806 | 0.115 | 39 | 63 | 29.6 |
| product_manager_twocol.pdf | multi-column | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.0806 | 0.115 | 39 | 63 | 19.1 |
| software_engineer_docx.docx | docx | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.1413 | 0.178 | 45 | 64 | 13.4 |
| software_engineer_single.pdf | single-column | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.1413 | 0.178 | 45 | 64 | 21.0 |
| software_engineer_twocol.pdf | multi-column | 1 | 1.0 | 1.0 | 4/4 | 1.0 | 0.1413 | 0.178 | 45 | 64 | 19.7 |

## Summary

| metric | value |
|---|---|
| Mean cosine shift (after - before) | +0.0488 (min +0.0344, max +0.0647) |
| Parsing [docx] bullet F1 / heading F1 / section recall / text recall | 1.0 / 1.0 / 1.0 / 1.0 |
| Parsing [single] bullet F1 / heading F1 / section recall / text recall | 1.0 / 1.0 / 1.0 / 1.0 |
| Parsing [twocol] bullet F1 / heading F1 / section recall / text recall | 1.0 / 1.0 / 1.0 / 1.0 |
| Mean latency per document (parse+analyze+rewrite) | 32.6 ms |
| Mean latency per page | 32.6 ms |
| Rewrites that invented a number | 0 / 45 |

Notes: the samples are synthetic and the cosine similarity uses TF-IDF vectors unless sentence-transformers is installed; absolute values are not comparable across embedders.
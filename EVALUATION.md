# Evaluation report

Questions 1-35 below are retrieval hits: an accepted section in the top 5.
Whether the model then states the fact correctly is a `POST /ask` check and needs `GEMINI_API_KEY`.
That pass was not run in this report. Access control was checked with pytest and a direct MCP call.

## Retrieval accuracy

35 answerable questions, each asked with the key named in the answer key.
A hit is an accepted section in the top 5. all@5 means every required section is in the top 5.

| Configuration | hit@1 | hit@5 | all@5 | MRR | median latency |
| --- | --- | --- | --- | --- | --- |
| dense | 88.6% | 100.0% | 100.0% | 0.934 | 8 ms |
| bm25 | 85.7% | 100.0% | 97.1% | 0.921 | 0 ms |
| hybrid (RRF) | 91.4% | 100.0% | 97.1% | 0.952 | 8 ms |
| hybrid + cross-encoder rerank | 91.4% | 100.0% | 100.0% | 0.957 | 228 ms |

Leak check: 320 hits across every question and every key, **0** outside the caller's teams.

Misses under the default retriever:

- None. Every answerable question has an accepted section in the top 5.

## Chunking experiment (questions 15-35)

| Setting | average words | right chapter in top 5 | accepted section in top 5 |
| --- | --- | --- | --- |
| `##` chapters | 463.0 | 57.1% | 9.5% |
| `###` subsections | 55.2 | 100.0% | 100.0% |

The answer index uses subsection chunks, and the chapter title stays in each chunk path.
Chapter chunks are about 460 words. On this reranker, a chunk that size often scores below the relevance gate,
so the search returns nothing instead of a chapter the reader would still have to scan.
When a chapter chunk does come back, it cannot name the numbered subsection the answer key asks for.
Subsection chunks put the accepted section in the top 5 for every handbook question and are what the assistant indexes.

## Access control

Checked by `python -m pytest` without an LLM:

- missing, invalid, and revoked keys return the same 401 body
- a finance request for an HR section matches a request for a document that does not exist
- finance search for salary bands does not contain the HR document id or salary figures
- `list_sources` returns 5, 8, and 8 documents for general, finance, and HR
- Leave Policy v1 is not searchable; the indexed annual-leave section says 24 days
- the audit log stores no raw key

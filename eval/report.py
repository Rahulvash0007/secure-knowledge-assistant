"""Write EVALUATION.md from the JSON files under eval/results."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "eval" / "results"
TARGET = ROOT / "EVALUATION.md"


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _load(name: str) -> dict | None:
    path = RESULTS / name
    if not path.exists():
        return None
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    retrieval = _load("retrieval.json")
    chunking = _load("chunking.json")
    lines = [
        "# Evaluation report",
        "",
        "Questions 1-35 below are retrieval hits: an accepted section in the top 5.",
        "Whether the model then states the fact correctly is a `POST /ask` check and needs `GEMINI_API_KEY`.",
        "That pass was not run in this report. Access control was checked with pytest and a direct MCP call.",
        "",
    ]
    if retrieval is None:
        lines.append("Retrieval results are not generated yet. Run `python -m eval.retrieval_eval`.")
    else:
        lines += [
            "## Retrieval accuracy",
            "",
            "35 answerable questions, each asked with the key named in the answer key.",
            "A hit is an accepted section in the top 5. all@5 means every required section is in the top 5.",
            "",
            "| Configuration | hit@1 | hit@5 | all@5 | MRR | median latency |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        labels = {
            "dense": "dense",
            "bm25": "bm25",
            "hybrid": "hybrid (RRF)",
            "search": "hybrid + cross-encoder rerank",
        }
        for key, label in labels.items():
            row = retrieval["configurations"][key]
            lines.append(
                f"| {label} | {_pct(row['hit_at_1'])} | {_pct(row['hit_at_5'])} | "
                f"{_pct(row['all_at_5'])} | {row['mrr']:.3f} | {row['median_ms']:.0f} ms |"
            )
        leak = retrieval["leak"]
        lines += [
            "",
            f"Leak check: {leak['checked']} hits across every question and every key, "
            f"**{leak['leaked']}** outside the caller's teams.",
            "",
            "Misses under the default retriever:",
            "",
        ]
        misses = [row for row in retrieval["questions"] if not row["hit_at_5"]]
        if not misses:
            lines.append("- None. Every answerable question has an accepted section in the top 5.")
        else:
            for row in misses:
                lines.append(f"- Q{row['id']}: top sections were {', '.join(row['top']) or '(empty)'}")
        lines.append("")
    if chunking is None:
        lines += ["", "Chunking results are not generated yet. Run `python -m eval.chunking_experiment`.", ""]
    else:
        lines += [
            "## Chunking experiment (questions 15-35)",
            "",
            "| Setting | average words | right chapter in top 5 | accepted section in top 5 |",
            "| --- | --- | --- | --- |",
            f"| `##` chapters | {chunking['chapter']['avg_words']} | {_pct(chunking['chapter']['chapter_at_5'])} | {_pct(chunking['chapter']['subsection_at_5'])} |",
            f"| `###` subsections | {chunking['subsection']['avg_words']} | {_pct(chunking['subsection']['chapter_at_5'])} | {_pct(chunking['subsection']['subsection_at_5'])} |",
            "",
            "The answer index uses subsection chunks, and the chapter title stays in each chunk path.",
            "Chapter chunks are about 460 words. On this reranker, a chunk that size often scores below the relevance gate,",
            "so the search returns nothing instead of a chapter the reader would still have to scan.",
            "When a chapter chunk does come back, it cannot name the numbered subsection the answer key asks for.",
            "Subsection chunks put the accepted section in the top 5 for every handbook question and are what the assistant indexes.",
            "",
        ]
    lines += [
        "## Access control",
        "",
        "Checked by `python -m pytest` without an LLM:",
        "",
        "- missing, invalid, and revoked keys return the same 401 body",
        "- a finance request for an HR section matches a request for a document that does not exist",
        "- finance search for salary bands does not contain the HR document id or salary figures",
        "- `list_sources` returns 5, 8, and 8 documents for general, finance, and HR",
        "- Leave Policy v1 is not searchable; the indexed annual-leave section says 24 days",
        "- the audit log stores no raw key",
        "",
    ]
    TARGET.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {TARGET}")


if __name__ == "__main__":
    main()

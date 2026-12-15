"""Offline section-level benchmark. Run with python -m scripts.benchmark_rag_sections."""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean
from time import perf_counter

from app.rag.documents import load_markdown_corpus
from app.rag.hybrid import LocalHybridKnowledgeProvider
from app.rag.models import KnowledgeQuery
from app.rag.policy import EvidencePolicy, query_coverage

DATA = Path(__file__).resolve().parents[1] / "data"


class DisabledIndex:
    def search(self, text, limit):
        return ()


class TracePolicy(EvidencePolicy):
    def apply(self, query, hits):
        self.candidates = hits
        return super().apply(query, hits)


def cases(split):
    with (DATA / "evaluation/rag_sections_v1.tsv").open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["split"] == split:
                row["expected"] = [] if row["expected"] == "-" else row["expected"].split("+")
                yield row


def metrics(rows, field):
    positive = [row for row in rows if row["expected"]]
    negative = [row for row in rows if not row["expected"]]
    ranks = [
        [i for i, title in enumerate(row[field][:3], 1) if title in row["expected"]]
        for row in positive
    ]
    return {
        "questions": len(positive),
        "hit3": sum(bool(rank) for rank in ranks),
        "recall3": round(mean(len(rank) / len(row["expected"])
                              for rank, row in zip(ranks, positive)), 4),
        "mrr3": round(mean(1 / rank[0] if rank else 0 for rank in ranks), 4),
        "empty": sum(not row[field] for row in positive),
        "absent": len(negative),
        "false_returns": sum(bool(row[field]) for row in negative),
    }


def run(corpus, questions, mode, *, embedding_provider=None):
    policy = TracePolicy()
    provider = LocalHybridKnowledgeProvider(corpus, evidence_policy=policy,
                                            embedding_provider=embedding_provider,
                                            allow_embedding_fallback=False)
    if mode == "bm25":
        provider.dense = DisabledIndex()
    elif mode == "hash":
        provider.bm25 = DisabledIndex()
    rows = []
    for case in questions:
        query = KnowledgeQuery(text=case["query"], top_k=3)
        start = perf_counter()
        result = provider.search(query)
        elapsed = (perf_counter() - start) * 1000
        before = [hit.metadata.title for hit in policy.candidates]
        after = [hit.metadata.title for hit in result.hits]
        checks = {}
        for title in case["expected"]:
            if title not in before:
                checks[title] = {"stage": "missing"}
                continue
            hit = policy.candidates[before.index(title)]
            score = hit.metadata.attributes["bm25_score"]
            coverage = query_coverage(query.text, hit.matched_content or hit.content,
                                      denominator_cap=policy.config.coverage_denominator_cap)
            failed = []
            if score is None or score < policy.config.minimum_bm25_score:
                failed.append("bm25")
            if coverage < policy.config.minimum_query_coverage:
                failed.append("coverage")
            checks[title] = {
                "rank": before.index(title) + 1, "bm25": score, "coverage": coverage,
                "failed": failed, "stage": "selected" if title in after else
                ("support" if failed else "other_policy"),
            }
        rows.append(dict(case, before=before, after=after, checks=checks,
                         diagnostics=dict(result.diagnostics), ms=round(elapsed, 4)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "holdout"), default="dev")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    corpus = load_markdown_corpus(DATA / "rag_docs")
    questions = list(cases(args.split))
    titles = {parent.metadata.title for parent in corpus.parents}
    if len(titles) != len(corpus.parents) or any(
        set(case["expected"]) - titles for case in questions
    ):
        raise ValueError("Ambiguous or missing section title. Review benchmark labels.")
    report = {}
    for mode in ("bm25", "hash", "hybrid"):
        rows = run(corpus, questions, mode)
        summary = {field: metrics(rows, field) for field in ("before", "after")}
        summary["mean_ms"] = round(mean(row["ms"] for row in rows), 3)
        print(mode, summary)
        report[mode] = {"summary": summary, "rows": rows}
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Replay the same development candidates through different evidence thresholds."""

from dataclasses import replace
from itertools import product

from scripts.benchmark_rag_sections import (
    DATA, EvidencePolicy, KnowledgeQuery, LocalHybridKnowledgeProvider, TracePolicy,
    cases, metrics,
)


def capture():
    policy = TracePolicy()
    provider = LocalHybridKnowledgeProvider.from_directory(
        DATA / "rag_docs", evidence_policy=policy, allow_embedding_fallback=False
    )
    for case in cases("dev"):
        query = KnowledgeQuery(text=case["query"], top_k=3)
        result = provider.search(query)
        yield case, query, policy.candidates, result.hits


def replay(batch, score, coverage):
    config = replace(EvidencePolicy().config, minimum_bm25_score=score,
                     minimum_query_coverage=coverage)
    policy = EvidencePolicy(config=config)
    for case, query, candidates, original in batch:
        selected = policy.apply(query, candidates).hits
        if config == EvidencePolicy().config and selected != original:
            raise RuntimeError(f"Baseline mismatch for {case['id']}")
        yield dict(case, after=[hit.metadata.title for hit in selected])


def report():
    batch = list(capture())
    print("# 证据门槛对照实验\n")
    print("运行 `python -m scripts.benchmark_rag_thresholds`。只用合成开发题，每题固定同一批混合候选，"
          "重放完整审核流程。默认 15 / 18% 逐题核对实际返回。保留题未运行。\n")
    print("命中指 62 道有答案题里至少返回一个目标小节。找回与额外分别统计返回的标注内、"
          "标注外小节数。额外只统计有答案题，未标注也可能有帮助。误返按 18 道无答案题计。\n")
    print("|BM25|覆盖率|命中|找回 / 72|额外|误返|Q018 返回|")
    print("|---|---|---|---|---|---|---|")
    for score, coverage in product((15, 12, 10, 8, 6, 0), (0.18, 0.12, 0.08, 0)):
        rows = list(replay(batch, score, coverage))
        summary = metrics(rows, "after")
        pairs = [(set(row["after"]), set(row["expected"])) for row in rows if row["expected"]]
        correct = sum(len(found & gold) for found, gold in pairs)
        extra = sum(len(found - gold) for found, gold in pairs)
        example = next(row for row in rows if row["id"] == "Q018")
        print(f"|{score}|{coverage:.0%}|{summary['hit3']}|{correct}|{extra}|"
              f"{summary['false_returns']}|{'、'.join(example['after']) or '空'}|")
    print("\n## 6 / 8% 相较默认值的逐题变化\n")
    for row, (case, query, candidates, original) in zip(replay(batch, 6, 0.08), batch):
        before = [hit.metadata.title for hit in original]
        if row["after"] != before:
            print(f"- {case['id']} {query.text}  目标「{'、'.join(case['expected']) or '空'}」"
                  f"  {'、'.join(before) or '空'} → {'、'.join(row['after']) or '空'}")


if __name__ == "__main__":
    report()

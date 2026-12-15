"""Replay BGE hybrid candidates with an optional semantic support rule."""

import argparse
from pathlib import Path

from app.rag.policy import (
    EvidencePolicy, _is_applicable, _limit_per_source, _resolve_knowledge_keys,
    query_coverage,
)
from scripts.benchmark_rag_bge import BgeM3
from scripts.benchmark_rag_sections import (
    DATA, KnowledgeQuery, LocalHybridKnowledgeProvider, TracePolicy, cases, metrics,
)
from dataclasses import replace


def eligible(hit, threshold, first_only):
    attrs = hit.metadata.attributes
    score = attrs.get("dense_score")
    return (threshold is not None and score is not None and score >= threshold
            and (not first_only or attrs.get("dense_rank") == 1))


def select(policy, query, candidates, threshold=None, first_only=True):
    config = policy.config
    supported = []
    for hit in candidates:
        if not _is_applicable(hit, query.filters):
            continue
        coverage = query_coverage(query.text, hit.matched_content or hit.content,
                                  denominator_cap=config.coverage_denominator_cap)
        attrs = dict(hit.metadata.attributes, query_coverage=round(coverage, 8))
        score = attrs.get("bm25_score")
        lexical = (score is not None and score >= config.minimum_bm25_score
                   and coverage >= config.minimum_query_coverage)
        if lexical or eligible(hit, threshold, first_only):
            supported.append(replace(hit, metadata=replace(hit.metadata, attributes=attrs)))
    resolved, _ = _resolve_knowledge_keys(tuple(supported), query.filters)
    ranked = policy.reranker.rerank(query, resolved)
    return _limit_per_source(ranked, config.max_hits_per_source, query.top_k)[0]


def capture(encoder):
    policy = TracePolicy()
    provider = LocalHybridKnowledgeProvider.from_directory(
        DATA / "rag_docs", embedding_provider=encoder, evidence_policy=policy,
        allow_embedding_fallback=False,
    )
    for case in cases("dev"):
        query = KnowledgeQuery(text=case["query"], top_k=3)
        original = provider.search(query).hits
        candidates = policy.candidates
        if select(policy, query, candidates) != original:
            raise RuntimeError(f"Policy mismatch for {case['id']}")
        yield case, query, candidates, original


def replay(batch, threshold, first_only):
    policy = EvidencePolicy()
    for case, query, candidates, original in batch:
        hits = select(policy, query, candidates, threshold, first_only)
        yield dict(case, before=[hit.metadata.title for hit in original],
                   after=[hit.metadata.title for hit in hits])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    batch = list(capture(BgeM3(args.directory)))
    print("# BGE 语义证据审核实验\n")
    print("复用 docs/rag-bge-experiment.md 的模型和环境，运行 "
          "`python -m scripts.benchmark_rag_semantic $dir/model`。仅跑 80 道合成开发题，"
          "保留题未使用。固定 BM25 + BGE 候选，逐题断言关闭语义通道时结果与原策略完全一致。\n")
    print("在关键词条件之外，允许相似度达标的向量第一名或所有达标项通过支持检查。"
          "继续应用适用范围、冲突、排序及来源限制。相似度并非正确概率。\n")
    print("|语义范围|门槛|命中 / 62|新增命中|失去命中|有答案题的标注外小节数|无答案误返 / 18|")
    print("|---|---|---|---|---|---|---|")
    options = [(None, True)] + [(step / 100, first) for first in (True, False)
                                for step in range(40, 86, 5)]
    records = []
    for threshold, first in options:
        rows = list(replay(batch, threshold, first))
        summary = metrics(rows, "after")
        gained = lost = extra = 0
        for row in rows:
            gold = set(row["expected"])
            old = bool(gold.intersection(row["before"]))
            new = bool(gold.intersection(row["after"]))
            gained += new and not old
            lost += old and not new
            if gold:
                extra += len(set(row["after"]) - gold)
        scope = "关闭" if threshold is None else ("第一" if first else "全部")
        print(f"|{scope}|{threshold or '-'}|{summary['hit3']}|{gained}|{lost}|"
              f"{extra}|{summary['false_returns']}|")
        records.append((summary['false_returns'], -summary['hit3'], extra, scope, threshold, rows))
    best = min(records, key=lambda item: item[:3])
    print("\n先最小化误返，再最大化命中，再最小化标注外小节数。"
          "同分按表格顺序。标注外小节可能有用，结果仅供开发选型。\n")
    print(f"开发集候选为 {best[3]} / {best[4]}。以下列出所有返回变化及 Q018。\n")
    for row in best[-1]:
        if row["before"] != row["after"] or row["id"] == "Q018":
            print(f"- {row['id']} {row['query']} 目标「{'、'.join(row['expected']) or '空'}」"
                  f" {'、'.join(row['before']) or '空'} → {'、'.join(row['after']) or '空'}")


if __name__ == "__main__":
    main()

"""Evaluate one conservative fallback when lexical evidence is insufficient."""

import argparse
import csv
from pathlib import Path

from scripts.benchmark_rag_semantic import select
from scripts.benchmark_tactics import BgeM3, DATA, cases, prepare
from scripts.benchmark_rag_sections import KnowledgeQuery, LocalHybridKnowledgeProvider, TracePolicy


def fallback(policy, query, original):
    if original.hits or original.diagnostics["reason"] != "insufficient_evidence":
        return original.hits
    return select(policy, query, policy.candidates, 0.55, True)


def fresh():
    with (DATA / "evaluation/rescue_v1.tsv").open(encoding="utf8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            row["expected"] = [] if row["expected"] == "-" else [row["expected"]]
            yield row


def compare(provider, policy, text):
    query = KnowledgeQuery(text=text, top_k=3)
    result = provider.search(query)
    return [[hit.metadata.title for hit in hits] for hits in (
        result.hits, fallback(policy, query, result)
    )]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("--query")
    args = parser.parse_args()
    _, corpus, _, probes = prepare()
    policy = TracePolicy()
    provider = LocalHybridKnowledgeProvider(
        corpus, embedding_provider=BgeM3(args.model),
        evidence_policy=policy, allow_embedding_fallback=False,
    )
    if args.query:
        print(compare(provider, policy, args.query))
        return
    print("|题组|有答案|原命中|补充后命中|新增只给错节|无答案|原误返|补充后误返|")
    print("|---|---|---|---|---|---|---|---|")
    details = []
    for name, rows in (("开发", list(cases("dev"))), ("旧保留", list(cases("holdout"))),
                       ("战术", probes), ("新题", list(fresh()))):
        counts = [0] * 7
        for row in rows:
            gold = set(row["expected"])
            before, after = compare(provider, policy, row["query"])
            old = bool(gold.intersection(before))
            new = bool(gold.intersection(after))
            flags = [bool(gold), old, new, bool(gold and not before and after and not new),
                     not gold, bool(not gold and before), bool(not gold and after)]
            counts = [count + flag for count, flag in zip(counts, flags, strict=True)]
            if name == "新题" or before != after:
                cells = [name, row["query"], "、".join(row["expected"]) or "空",
                         "、".join(before) or "空", "、".join(after) or "空"]
                details.append("|" + "|".join(cells) + "|")
        print("|" + name + "|" + "|".join(map(str, counts)) + "|")
    print("\n|组别|问题|目标|原返回|补充后|\n|---|---|---|---|---|")
    print("\n".join(details))


if __name__ == "__main__":
    main()

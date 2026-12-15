"""Compare literal, document-side and query-side slang expansion offline."""

import argparse
import csv
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter

from scripts.benchmark_rag_bge import BgeM3
from scripts.benchmark_rag_sections import (
    DATA, KnowledgeQuery, LocalHybridKnowledgeProvider, TracePolicy, cases, load_markdown_corpus,
)


LEXICON = (
    (("被送回泉水", "暴毙"), "早期死亡", "死亡 15 分钟前死亡"),
    (("刮痧", "打不动人"), "伤害与输出占比", "伤害 输出占比 英雄定位"),
    (("漏刀", "吃不到线"), "补刀与经济", "补刀 经济 发育"),
    (("真眼", "扫眼"), "视野分", "视野分 控制守卫 排眼"),
    (("绝活哥", "一把封神"), "样本稳定性", "单英雄 少量对局 胜率"),
)


def expand(text):
    hints = []
    for terms, title, hint in LEXICON:
        if any(term in text for term in terms):
            if title == "早期死亡" and not any(
                cue in text for cue in ("对线期", "开局", "前期", "前15分钟")
            ):
                continue
            hints.append(hint)
    return " ".join([text, *hints])


def annotated(corpus):
    aliases = {title: " ".join(terms) for terms, title, hint in LEXICON}
    def annotate(chunk):
        suffix = aliases.get(chunk.metadata.title)
        if not suffix:
            return chunk
        return replace(chunk, content=chunk.content + " 搜索别名 " + suffix)
    return replace(corpus, parents=tuple(map(annotate, corpus.parents)),
                   children=tuple(map(annotate, corpus.children)))


def measure(corpus, model, rows, rewrite):
    observer = TracePolicy()
    provider = LocalHybridKnowledgeProvider(corpus, embedding_provider=model,
                                            evidence_policy=observer, allow_embedding_fallback=False)
    records = []
    for row in rows:
        start = perf_counter()
        text = rewrite(row["query"])
        result = provider.search(KnowledgeQuery(text=text, top_k=3))
        ms = (perf_counter() - start) * 1000
        before = [hit.metadata.title for hit in observer.candidates[:3]]
        after = [hit.metadata.title for hit in result.hits]
        records.append(dict(row, before=before, after=after, ms=ms, text=text))
    return records


def summarize(rows):
    positives = [row for row in rows if row["expected"]]
    negatives = [row for row in rows if not row["expected"]]
    def hits(field):
        return sum(bool(set(row[field]).intersection(row["expected"])) for row in positives)
    extra = sum(len(set(row["after"]) - set(row["expected"])) for row in positives)
    false = sum(bool(row["after"]) for row in negatives)
    return f"{hits('before')}/{len(positives)}|{hits('after')}/{len(positives)}|{extra}|{false}/{len(negatives)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--query")
    args = parser.parse_args()
    model = BgeM3(args.directory)
    corpus = load_markdown_corpus(DATA / "rag_docs")
    if args.query:
        row = measure(corpus, model, [{"query": args.query}], expand)[0]
        print(row["text"], row["after"])
        return
    with (DATA / "evaluation/rag_slang_v1.tsv").open(encoding="utf-8") as stream:
        special = list(csv.DictReader(stream, delimiter="\t"))
    for row in special:
        row["expected"] = [] if row["expected"] == "-" else [row["expected"]]
    rows = special + [dict(row, group="原开发集") for row in cases("dev")]
    results = []
    print("|方案|题组|前三命中|最终命中|标注外小节|无答案误返|搜索中位毫秒|")
    print("|---|---|---|---|---|---|---|")
    for label, source, rewrite in (("原版", corpus, str), ("文档加词", annotated(corpus), str),
                                   ("查询加词", corpus, expand)):
        records = measure(source, model, rows, rewrite)
        results.append(records)
        for group in ("已收录", "未收录", "歧义", "原开发集"):
            subset = [row for row in records if row["group"] == group]
            timing = median(row["ms"] for row in subset)
            print(f"|{label}|{group}|{summarize(subset)}|{timing:.1f}|")
    print("\n## 专项题与开发集变化\n")
    print("|问题|目标|实际查询扩展|原版|文档加词|查询加词|")
    print("|---|---|---|---|---|---|")
    for original, document, query in zip(*results, strict=True):
        if original["group"] == "原开发集" and original["after"] == document["after"] == query["after"]:
            continue
        values = [original["query"], "、".join(original["expected"]) or "空",
                  query["text"][len(original["query"]):] or "无"]
        print("|" + "|".join(values + ["、".join(row["after"]) or "空"
                                      for row in (original, document, query)]) + "|")


if __name__ == "__main__":
    main()

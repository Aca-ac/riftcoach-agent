"""Measure source-backed expansion without changing production documents."""
import argparse
import csv
from pathlib import Path

from app.rag.documents import KnowledgeCorpus
from scripts.benchmark_rag_slang import BgeM3, DATA, cases, load_markdown_corpus, measure


def fixtures():
    base = load_markdown_corpus(DATA / "rag_docs")
    extra = load_markdown_corpus(DATA / "evaluation/extra_sections")
    combined = KnowledgeCorpus(base.parents + extra.parents, base.children + extra.children)
    with (DATA / "evaluation/metric_pairs.tsv").open(encoding="utf8") as stream:
        pairs = list(csv.DictReader(stream, delimiter="\t"))
    return base, combined, pairs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    encoder = BgeM3(parser.parse_args().model)
    base, combined, pairs = fixtures()
    rows = list(cases("dev"))
    for corpus in (base, combined):
        results = measure(corpus, encoder, rows, str)
        hits = [sum(bool(set(row["expected"]).intersection(row[field])) for row in results)
                for field in ("before", "after")]
        errors = sum(bool(row["after"]) for row in results if not row["expected"])
        print(f"- {len(corpus.parents)} 节，原题前三 {hits[0]}/62，最终 {hits[1]}/62，无答案误返 {errors}/18")
    print("\n|输入|目标|易混项|前三|最终|")
    print("|---|---|---|---|---|")
    for row in measure(combined, encoder, pairs, str):
        print(f"|{row['query']}|{row['expected']}|{row['contrast']}|"
              f"{'、'.join(row['before'])}|{'、'.join(row['after']) or '空'}|")


if __name__ == "__main__":
    main()

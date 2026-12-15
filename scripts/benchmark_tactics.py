"""Offline contrastive adapter with explicit confusing alternatives."""
import argparse
import csv
from pathlib import Path

from scripts.benchmark_metric_pairs import fixtures, KnowledgeCorpus
from scripts.benchmark_rag_slang import BgeM3, DATA, load_markdown_corpus, measure, cases


def prepare():
    _, previous, metrics = fixtures()
    directory = DATA / "evaluation/tactics_v1"
    tactics = load_markdown_corpus(directory)
    corpus = KnowledgeCorpus(previous.parents + tactics.parents, previous.children + tactics.children)
    with (directory / "pairs.tsv").open(encoding="utf8") as stream:
        pairs = list(csv.DictReader(stream, delimiter="\t"))
    train = [(row["query"], row["expected"], row["contrast"]) for row in metrics]
    train.extend((row["training"], row["expected"], row["contrast"]) for row in pairs)
    probes = [dict(query=row["probe"], expected=[row["expected"]]) for row in pairs]
    return previous, corpus, train, probes


class Adapter:
    provider_name = "contrastive-query"
    dimensions = 1024

    def __init__(self, encoder, corpus, train):
        import numpy as np
        self.encoder = encoder
        self.docs = {child.metadata.title: child.content for child in corpus.children}
        self.source = np.array(encoder.embed(tuple(query for query, _, _ in train)))
        documents = dict(zip(self.docs, encoder.embed(tuple(self.docs.values())), strict=True))
        gaps = np.array([np.subtract(documents[pos], documents[neg]) for _, pos, neg in train])
        kernel = self.source @ self.source.T
        self.delta = np.zeros_like(self.source)
        for step in range(60):
            projected = self.source + kernel @ self.delta
            margin = (projected * gaps).sum(axis=1)
            gradient = gaps / (1 + np.exp(np.clip(margin / 0.1, -40, 40)))[:, None]
            self.delta += 0.04 * (gradient - 0.3 * self.delta)

    def embed(self, texts):
        import numpy as np
        vectors = np.array(self.encoder.embed(texts))
        for text, vector in zip(texts, vectors, strict=True):
            if text not in self.docs.values():
                vector += (vector @ self.source.T) @ self.delta
                vector /= np.linalg.norm(vector)
        return tuple(tuple(vector.tolist()) for vector in vectors)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("--query")
    args = parser.parse_args()
    previous, corpus, train, probes = prepare()
    base = BgeM3(args.model)
    adapted = Adapter(base, corpus, train)
    if args.query:
        row = measure(corpus, adapted, [{"query": args.query}], str)[0]
        print(row["before"], row["after"])
        return
    dev = list(cases("dev"))
    reserved = list(cases("holdout"))
    assert not {item[0] for item in train}.intersection(row["query"] for row in probes + dev + reserved)
    print("|配置|题组|首位|前三|最终|无答案误返|")
    print("|---|---|---|---|---|---|")
    details = []
    for label, docs, encoder in (("21节", previous, base), ("31节", corpus, base),
                                 ("31节加训练", corpus, adapted)):
        for name, rows in (("开发", dev), ("战术", probes), ("保留", reserved)):
            if docs is previous and rows is probes:
                continue
            results = measure(docs, encoder, rows, str)
            valid = [row for row in results if row["expected"]]
            empty = [row for row in results if not row["expected"]]
            def hits(field, limit):
                count = sum(bool(set(row["expected"]).intersection(row[field][:limit])) for row in valid)
                return f"{count}/{len(valid)}"
            errors = sum(bool(row["after"]) for row in empty)
            rate = f"{errors}/{len(empty)}" if empty else "—"
            print(f"|{label}|{name}|{hits('before', 1)}|{hits('before', 3)}|{hits('after', 3)}|{rate}|")
            if rows is probes or rows is reserved:
                for row in results:
                    cells = [label, row["query"], "、".join(row["expected"]) or "空",
                             "、".join(row["before"]), "、".join(row["after"]) or "空"]
                    details.append("|" + "|".join(cells) + "|")
    print("\n|配置|问题|原标注|前三|最终|\n|---|---|---|---|---|")
    print("\n".join(details))


if __name__ == "__main__":
    main()

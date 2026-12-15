"""Offline paired scoring on identical hybrid candidates."""
import argparse
import hashlib
from pathlib import Path
from statistics import median
from time import perf_counter

from app.rag.policy import EvidencePolicy, _is_applicable, _limit_per_source, _resolve_knowledge_keys
from scripts.benchmark_rag_semantic import BgeM3, capture, select


class CrossEncoder:
    def __init__(self, directory):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, expected in (
            ("model_int8.onnx", "2059d8ef0b6e935b4845e11b38c9af9e9e2e7b91f69fc99efe03254e0a7da8d3"),
            ("tokenizer.json", "48564c5c7d3fa64d85d95e65414a542385f88b0f128fd8d4163fd7a57f2be05c"),
        ):
            with (directory / name).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(name)
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(str(directory / "model_int8.onnx"), options,
                                            providers=["CPUExecutionProvider"])

    def score(self, query, candidates):
        import numpy as np

        tokens = self.tokenizer.encode_batch([(query.text, hit.content) for hit in candidates])
        if not tokens:
            return {}
        if len(tokens[0].ids) > 512:
            raise ValueError("Pair exceeds model limit")
        inputs = {"input_ids": np.array([item.ids for item in tokens], dtype=np.int64),
                  "attention_mask": np.array([item.attention_mask for item in tokens], dtype=np.int64)}
        values = self.session.run(["logits"], inputs)[0].flatten()
        if not np.isfinite(values).all():
            raise ValueError("Invalid score")
        return {hit.chunk_id: float(value) for hit, value in zip(candidates, values, strict=True)}


class ModelOrder:
    def __init__(self, scores):
        self.scores = scores

    def rerank(self, query, hits):
        return tuple(sorted(hits, key=lambda hit: -self.scores[hit.chunk_id]))


def model_gate(query, hits, order, config):
    accepted = tuple(hit for hit in hits if _is_applicable(hit, query.filters)
                     and order.scores[hit.chunk_id] >= 0)
    resolved, _ = _resolve_knowledge_keys(accepted, query.filters)
    return _limit_per_source(order.rerank(query, resolved), config.max_hits_per_source, query.top_k)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    root = parser.parse_args().directory
    encoder = CrossEncoder(root / "rank")
    elapsed = []
    totals = {label: [0] * 6 for label in "ABCD"}
    details = []
    policy = EvidencePolicy()
    for case, query, hits, original in capture(BgeM3(root / "model")):
        start = perf_counter()
        order = ModelOrder(encoder.score(query, hits))
        elapsed.append(1000 * (perf_counter() - start))
        custom = EvidencePolicy()
        custom.reranker = order
        groups = (original, select(policy, query, hits, 0.55), custom.apply(query, hits).hits,
                  model_gate(query, hits, order, policy.config))
        gold = set(case["expected"])
        columns = []
        for label, group in zip(totals, groups):
            titles = [hit.metadata.title for hit in group]
            matched = gold.intersection(titles)
            counts = [bool(matched), bool(gold.intersection(titles[:1])), bool(gold and not titles),
                      bool(gold and titles and not matched), len(set(titles) - gold) if gold else 0,
                      bool(not gold and titles)]
            totals[label] = [old + count for old, count in zip(totals[label], counts)]
            columns.append("、".join(titles) or "空")
        details.append("|" + "|".join([case["id"], query.text, "、".join(case["expected"]) or "空",
                                       *columns]) + "|")
    print("|组|命中|首位命中|有答案留空|仅返回标注外|标注外小节|无答案误返|")
    print("|---|---|---|---|---|---|---|")
    for label, counts in totals.items():
        print("|" + label + "|" + "|".join(map(str, counts)) + "|")
    print(f"\n每题候选整批评分中位数 {median(elapsed):.1f} 毫秒。\n")
    print("|编号|问题|目标|A|B|C|D|\n|---|---|---|---|---|---|---|")
    print("\n".join(details))


if __name__ == "__main__":
    main()

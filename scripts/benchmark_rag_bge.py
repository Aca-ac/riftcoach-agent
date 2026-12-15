"""Offline CPU experiment only. Never load remote code or fall back to hashing."""

import argparse
import hashlib
from pathlib import Path

from scripts.benchmark_rag_sections import DATA, cases, load_markdown_corpus, metrics, run


class BgeM3:
    provider_name = "Xenova/bge-m3-int8"
    dimensions = 1024

    def __init__(self, directory):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        path = directory / "model_int8.onnx"
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != "a206e10e995aa2a833924bcd725ba5dd6c3425cd34bac3cf2b5677cd2a1c51d6":
            raise ValueError("Expected Xenova/bge-m3 onnx/model_int8.onnx")
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

    def embed(self, texts):
        return tuple(self.vector(text) for text in texts)

    def vector(self, text):
        import numpy as np

        tokens = self.tokenizer.encode(text)
        if len(tokens.ids) > 8192:
            raise ValueError("Input exceeds BGE-M3 context")
        values = {"input_ids": tokens.ids, "attention_mask": tokens.attention_mask,
                  "token_type_ids": tokens.type_ids}
        inputs = {item.name: np.array([values[item.name]], dtype=np.int64)
                  for item in self.session.get_inputs()}
        output = self.session.run(["last_hidden_state"], inputs)[0]
        vector = output[0, 0]
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm <= 0 or vector.shape != (self.dimensions,):
            raise ValueError("Invalid BGE-M3 vector")
        return tuple((vector / norm).tolist())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    model = BgeM3(parser.parse_args().directory)
    corpus = load_markdown_corpus(DATA / "rag_docs")
    questions = list(cases("dev"))
    print("|方案|前三命中 / 62|首位命中 / 62|口语前三 / 13|最终命中 / 62|误返 / 18|Q018 前三|Q018 最终|")
    print("|---|---|---|---|---|---|---|---|")
    for label, mode, encoder in (
        ("BM25", "bm25", None), ("哈希", "hash", None), ("原混合", "hybrid", None),
        ("BGE", "hash", model), ("BM25 + BGE", "hybrid", model)
    ):
        rows = run(corpus, questions, mode, embedding_provider=encoder)
        before = metrics(rows, "before")
        after = metrics(rows, "after")
        first = sum(bool(row["before"]) and row["before"][0] in row["expected"] for row in rows)
        slang = sum(bool(set(row["before"][:3]) & set(row["expected"]))
                    for row in rows if row["category"] == "colloquial")
        example = next(row for row in rows if row["id"] == "Q018")
        print(f"|{label}|{before['hit3']}|{first}|{slang}|{after['hit3']}|"
              f"{after['false_returns']}|{'、'.join(example['before'][:3])}|"
              f"{'、'.join(example['after']) or '空'}|")


if __name__ == "__main__":
    main()

"""Compare local rewrites and a fitted query projection on held-aside slang."""
import argparse
import csv
from functools import lru_cache
from pathlib import Path
from statistics import median
from time import perf_counter

from scripts.benchmark_rag_slang import (
    BgeM3, DATA, annotated, cases, expand, load_markdown_corpus, measure,
)


class Rewrite:
    def __init__(self, directory):
        from tokenizers import Tokenizer
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.model = ort.InferenceSession(str(directory / "model_q4.onnx"), options,
                                          providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.times = []

    @lru_cache(maxsize=256)
    def __call__(self, text):
        import numpy as np
        start = perf_counter()
        prompt = ("<|im_start|>system\n将英雄联盟玩家的口语转换为简短的中文检索关键词。"
                  "保留原意，不回答，不编造事实。只输出关键词。<|im_end|>\n"
                  f"<|im_start|>user\n{text}<|im_end|>\n<|im_start|>assistant\n")
        ids = self.tokenizer.encode(prompt).ids
        cache = {item.name: np.zeros((1, 2, 0, 64), dtype=np.float32)
                 for item in self.model.get_inputs() if item.name.startswith("past_key_values")}
        position = 0
        generated = []
        for _ in range(16):
            end = position + len(ids)
            logits, *states = self.model.run(None, dict(
                cache, input_ids=np.array([ids], dtype=np.int64),
                attention_mask=np.ones((1, end), dtype=np.int64),
                position_ids=np.arange(position, end, dtype=np.int64)[None, :]))
            token = int(logits[0, -1].argmax())
            if token in (151643, 151645):
                break
            generated.append(token)
            cache = dict(zip(cache, states, strict=True))
            ids = [token]
            position = end
        self.times.append((perf_counter() - start) * 1000)
        return self.tokenizer.decode(generated).strip() or text


def contextual(text):
    if any(term in text for term in ("账号", "名字", "昵称", "ID", "价格", "售价", "按键",
                                     "客户端", "特效", "音效", "解锁", "第几局", "直播", "绑定")):
        return text
    return expand(text)


class QueryProjection:
    dimensions = 1024
    provider_name = "frozen-bge-query-adapter"

    def __init__(self, encoder, corpus, training):
        import numpy as np
        self.encoder = encoder
        self.documents = {child.content for child in corpus.children}
        targets = {child.metadata.title: child.content for child in corpus.children}
        source = np.array(encoder.embed(tuple(row["query"] for row in training)))
        target = np.array(encoder.embed(tuple(targets[row["expected"][0]] for row in training)))
        self.source = source
        self.weights = np.linalg.solve(source @ source.T + np.eye(len(source)), target - source)

    def embed(self, texts):
        import numpy as np
        vectors = np.array(self.encoder.embed(texts))
        for index, text in enumerate(texts):
            if text not in self.documents:
                vector = vectors[index]
                vector += (vector @ self.source.T) @ self.weights
                vector /= np.linalg.norm(vector)
        return tuple(map(tuple, vectors.tolist()))


def evaluation():
    for filename in ("rag_slang_v1.tsv", "rag_slang_transfer.tsv"):
        with (DATA / "evaluation" / filename).open(encoding="utf8") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                row["expected"] = [] if row["expected"] == "-" else [row["expected"]]
                yield row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    root = parser.parse_args().root
    rewrite = Rewrite(root / "qwen")
    encoder = BgeM3(root / "model")
    corpus = load_markdown_corpus(DATA / "rag_docs")
    rows = list(evaluation())
    training = [row for row in cases("dev") if len(row["expected"]) == 1]
    assert not {row["query"] for row in rows}.intersection(row["query"] for row in training)
    adapted = QueryProjection(encoder, corpus, training)
    results = {}
    print("|方案|已知 /10|陌生 /10|误返 /10|新增命中 /6|新增误返 /6|全部前三 /26|标注外小节|")
    print("|---|---|---|---|---|---|---|---|")
    for label, source, model, transform in (
        ("原版", corpus, encoder, str),
        ("文档补词", annotated(corpus), encoder, str),
        ("词典", corpus, encoder, expand),
        ("消歧词典", corpus, encoder, contextual),
        ("模型改写", corpus, encoder, rewrite),
        ("词典加模型", corpus, encoder, lambda text: contextual(text) + " " + rewrite(text)),
        ("向量适配", corpus, adapted, str),
    ):
        outputs = measure(source, model, rows, transform)
        results[label] = outputs
        def count(group, positive=True):
            subset = [row for row in outputs if row["group"] == group and bool(row["expected"]) == positive]
            return sum(bool(set(row["expected"]).intersection(row["after"])) if positive
                       else bool(row["after"]) for row in subset)
        top = sum(bool(set(row["expected"]).intersection(row["before"])) for row in outputs)
        extra = sum(len(set(row["after"]) - set(row["expected"])) for row in outputs if row["expected"])
        print(f"|{label}|{count('已收录')}|{count('未收录')}|{count('歧义', False)}|"
              f"{count('新题')}|{count('新题', False)}|{top}|{extra}|")
    print(f"\n训练 {len(training)} 对，首次改写中位 {median(rewrite.times):.0f} 毫秒。\n")
    print("|输入|目标|模型改写|" + "|".join(results) + "|")
    print("|" + "---|" * (3 + len(results)))
    for index, row in enumerate(rows):
        cells = [row["query"], "、".join(row["expected"]) or "空", rewrite(row["query"])]
        cells.extend("、".join(group[index]["after"]) or "空" for group in results.values())
        print("|" + "|".join(cell.replace("\n", " ").replace("|", "／") for cell in cells) + "|")


if __name__ == "__main__":
    main()

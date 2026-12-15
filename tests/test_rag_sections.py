from scripts.benchmark_rag_sections import DATA, cases, load_markdown_corpus, metrics, run
from app.rag.hybrid import LocalHybridKnowledgeProvider
from app.rag.models import KnowledgeQuery


def test_split_and_observer():
    dev, holdout = list(cases("dev")), list(cases("holdout"))
    assert (len(dev), len(holdout)) == (80, 20)
    for key in ("id", "query"):
        assert len({row[key] for row in dev + holdout}) == 100
    corpus = load_markdown_corpus(DATA / "rag_docs")
    normal = LocalHybridKnowledgeProvider(corpus)
    for row in run(corpus, dev, "hybrid"):
        result = normal.search(KnowledgeQuery(text=row["query"], top_k=3))
        assert row["after"] == [hit.metadata.title for hit in result.hits]
        assert row["diagnostics"] == result.diagnostics


def test_partial_evidence_and_false_return():
    rows = [
        {"expected": ["A", "B"], "after": ["C", "A", "D", "B"]},
        {"expected": [], "after": ["A"]},
        {"expected": ["D"], "after": []},
    ]
    assert metrics(rows, "after") == {
        "questions": 2, "hit3": 1, "recall3": 0.25, "mrr3": 0.25,
        "empty": 1, "absent": 1, "false_returns": 1,
    }

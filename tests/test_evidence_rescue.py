from types import SimpleNamespace

from scripts.benchmark_evidence_rescue import cases, fallback, fresh, prepare


def test_only_insufficient_evidence_can_retry():
    for reason in ("no_applicable_evidence", "unresolved_conflict"):
        original = SimpleNamespace(hits=(), diagnostics={"reason": reason})
        assert fallback(None, None, original) == ()
    assert fallback(None, None, SimpleNamespace(hits=("kept",))) == ("kept",)


def test_new_prompts_are_separate():
    _, corpus, train, probes = prepare()
    old = {row["query"] for row in list(cases("dev")) + list(cases("holdout")) + probes}
    old.update(item[0] for item in train)
    rows = list(fresh())
    assert len({row["query"] for row in rows} - old) == len(rows) == 24
    assert sum(bool(row["expected"]) for row in rows) == 12
    titles = {parent.metadata.title for parent in corpus.parents}
    assert all(set(row["expected"]) <= titles for row in rows)

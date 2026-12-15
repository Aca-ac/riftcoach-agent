from types import SimpleNamespace

from scripts.benchmark_rag_semantic import capture, eligible, replay


def test_semantic_threshold_and_rank():
    hit = SimpleNamespace(metadata=SimpleNamespace(attributes={"dense_score": 0.6, "dense_rank": 2}))
    assert eligible(hit, 0.6, False)
    assert not eligible(hit, 0.61, False)
    assert not eligible(hit, 0.6, True)
    assert not eligible(hit, None, False)
    hit.metadata.attributes = {}
    assert not eligible(hit, 0.0, False)


def test_default_replay_on_development_only():
    batch = list(capture(None))
    assert len(batch) == 80
    for row in replay(batch, None, True):
        assert row["split"] == "dev"
        assert row["before"] == row["after"]

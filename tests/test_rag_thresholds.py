from scripts.benchmark_rag_thresholds import capture, replay


def test_threshold_replay_preserves_candidates_and_baseline():
    batch = list(capture())
    assert len(batch) == 80
    assert all(case["split"] == "dev" for case, *_ in batch)
    default = list(replay(batch, 15, 0.18))
    rows = list(replay(batch, 6, 0.08))
    assert any(old["after"] != new["after"] for old, new in zip(default, rows))
    assert list(replay(batch, 15, 0.18)) == default
    for row, (_, _, candidates, original) in zip(default, batch):
        assert row["after"] == [hit.metadata.title for hit in original]
        assert set(row["after"]) <= {hit.metadata.title for hit in candidates}

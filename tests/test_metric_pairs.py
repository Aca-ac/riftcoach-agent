from scripts.benchmark_metric_pairs import fixtures


def test_pair_targets_and_distractors():
    base, combined, pairs = fixtures()
    titles = {item.metadata.title for item in combined.parents}
    assert len(titles) == len(combined.parents)
    assert len(combined.parents) - len(base.parents) == len(pairs) == 8
    for pair in pairs:
        assert pair["expected"] in titles
        assert pair["contrast"] in titles - {pair["expected"]}

from scripts.benchmark_tactics import prepare


def test_contrastive_examples_are_separate():
    previous, corpus, train, probes = prepare()
    assert len(corpus.parents) == len(previous.parents) + 10
    titles = {item.metadata.title for item in corpus.children}
    assert len(titles) == len(corpus.children)
    assert len(train) == 18
    for query, target, negative in train:
        assert target in titles and negative in titles - {target}
        assert query not in {row["query"] for row in probes}

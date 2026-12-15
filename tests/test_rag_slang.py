from scripts.benchmark_rag_slang import DATA, annotated, expand, load_markdown_corpus


def test_expansion_context_and_multiple_topics():
    for text in ("开局回泉水买装备", "团战暴毙", "开局白屏", "下路打架"):
        assert expand(text) == text
    query = "前期暴毙还漏刀"
    assert expand(query).startswith(query)
    assert "死亡" in expand(query) and "补刀" in expand(query)


def test_document_variant_keeps_ids_and_original_corpus():
    corpus = load_markdown_corpus(DATA / "rag_docs")
    variant = annotated(corpus)
    assert [row.child_id for row in corpus.children] == [row.child_id for row in variant.children]
    assert sum("搜索别名" in row.content for row in variant.children) == 5
    assert all("搜索别名" not in row.content for row in corpus.children)

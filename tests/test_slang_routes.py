from scripts.benchmark_slang_routes import contextual, evaluation


def test_context():
    assert contextual("刮痧这个ID怎么改") == "刮痧这个ID怎么改"
    assert "伤害" in contextual("为什么后期刮痧")
    assert contextual("主动回泉水") == "主动回泉水"


def test_split_counts():
    rows = list(evaluation())
    assert len({row["query"] for row in rows}) == 42
    assert sum(bool(row["expected"]) for row in rows) == 26

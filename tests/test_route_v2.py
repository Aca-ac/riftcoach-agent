from scripts.route_v2 import route, read_audit, choose


def test_route_uses_request_context():
    assert route("上周一共死亡多少次") == "match"
    assert route("怎么关闭死亡音效") == "support"
    assert route("为什么前期频繁死亡要看录像") == "knowledge"


def test_audit_coverage():
    rows = list(read_audit())
    assert len({row["query"] for row in rows}) == 32
    assert sum(bool(row["expected"]) for row in rows) == 16


def test_no_retry_on_conflict():
    from types import SimpleNamespace
    from scripts.route_v2 import Rule
    query = SimpleNamespace(text="如何训练")
    conflict = SimpleNamespace(hits=(), diagnostics={"reason": "unresolved_conflict"})
    assert choose(None, (query, conflict, (), [object()]), Rule(.55, 0, 3)) == ()

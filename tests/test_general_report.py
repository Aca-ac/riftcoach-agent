from app.lol.match_questions import answer
from app.lol.match_analyzer import aggregate_recent_matches
from tests.test_verified_questions import fixture


def test_mixed_roles():
    data = fixture()
    data["request"]["count"] = 4
    for index, row in enumerate(data["matches"]):
        row.update(role=("JUNGLE", "UTILITY", "TOP", "MIDDLE")[index],
                   assists=1, kda=1, cs_per_min=1, gold_per_min=1, damage_per_min=1,
                   vision_score=1, kill_participation=0, damage_share=0, gold_share=0)
    data["recent_summary"] = aggregate_recent_matches(data["matches"])
    result = answer("帮我复盘最近4局", data)
    for role in ("打野", "辅助", "上路", "中路"):
        assert role + " 1 局" in result
    assert "仅一局" in result and "可核实 0/1" in result
    assert "范围不符" in answer("帮我复盘最近十局", data)
    data["request"]["queue_fallback_used"] = True
    assert "回退" in answer("分析最近4局", data)

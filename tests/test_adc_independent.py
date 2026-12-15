from app.agent import adc_review as flow
from scripts.adc_workbench import Example


def test_bad_calculation_never_published(tmp_path, monkeypatch):
    monkeypatch.setattr(flow, "gold_delta", lambda *args: 9000)
    assert "未发布" in flow.review(Example(), "sample", "下路领先", tmp_path, True)
    assert not list(tmp_path.glob("*/output/final_report.md"))


def test_new_match_only(tmp_path, monkeypatch):
    source = Example()
    def run():
        return flow.review(source, "sample", "下路领先", tmp_path, True)
    run()
    assert "没有新对局" in run()
    monkeypatch.setattr(source, "get_recent_match_ids", lambda *args, **kwargs: ["DEMO_4", "DEMO_1"])
    assert "新见 1 局，可核实 1 局" in run()
    assert "没有新对局" in run()


def test_no_lead(tmp_path, monkeypatch):
    source = Example()
    original = source.get_match_timeline
    def behind(match):
        timeline = original(match)
        timeline["info"]["frames"][0]["participantFrames"]["4"]["totalGold"] = 5500
        return timeline
    monkeypatch.setattr(source, "get_match_timeline", behind)
    assert "未发现领先" in flow.review(source, "sample", "下路领先", tmp_path, True)

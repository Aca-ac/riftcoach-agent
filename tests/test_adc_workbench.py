from fastapi.testclient import TestClient

from app.agent import adc_review
from scripts import adc_workbench as web


def test_published_then_recalled(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    client = TestClient(web.app)
    assert "开始复盘" in client.get("/").text
    body = {"text": "我玩射手压着打怎么就输了"}
    first = client.post("/review", json=body).text
    assert "领先 2 局，其中输掉 1 局" in first, first
    assert "DEMO_1 · 负 · 经济差 +700 · 死亡 1 · 龙 0/1" in first
    assert "DEMO_3 · 负 · 经济差 未知" in first
    assert "上次目标" not in first and "[K1]" in first
    assert "上次目标" in client.post("/review", json=body).text
    assert len(list(tmp_path.glob("*/output/final_report.md"))) == 2


def test_rejection(tmp_path, monkeypatch):
    original = adc_review.Draft.prepare
    def corrupt(self, request):
        result = original(self, request)
        return adc_review.DraftPreparationResult(
            draft=adc_review.CoachDraft(result.draft.report.replace("+700", "+9000")),
            knowledge=result.knowledge)
    monkeypatch.setattr(adc_review.Draft, "prepare", corrupt)
    result = adc_review.review(web.Example(), "sample", "下路领先", tmp_path, True)
    assert "未发布" in result
    assert not list(tmp_path.glob("*/output/final_report.md"))
    monkeypatch.undo()
    assert "上次目标" not in adc_review.review(web.Example(), "sample", "下路领先", tmp_path, True)


def test_missing_and_no_lead(tmp_path, monkeypatch):
    source = web.Example()
    monkeypatch.setattr(source, "get_recent_match_ids", lambda *args, **kwargs: ["DEMO_3"])
    assert "无法验证领先" in adc_review.review(source, "sample", "下路领先", tmp_path, True)
    assert adc_review.gold_delta([{"timestamp": 900000, "participantFrames": {
        "4": {"totalGold": 100}, "9": {"totalGold": 300}}}], 4, 9) == -200
    assert adc_review.mid_deaths([dict(type="CHAMPION_KILL", victimId=4)], 4, 1) is None

import json
import subprocess
import sys
from datetime import datetime, timezone, timedelta

import pytest

from app.lol.match_analyzer import analyze_match_timeline, aggregate_recent_matches
from app.lol.match_questions import answer, evening
from app.lol.report_renderer import render_deterministic_report


def timeline(*events):
    return analyze_match_timeline({"info": {"frames": [{"events": [
        dict(type="CHAMPION_KILL", victimId=2, **event) for event in events
    ]}]}}, 2)


@pytest.mark.parametrize("event", [{}, {"timestamp": None}, {"timestamp": -1},
                                    {"timestamp": False}, {"timestamp": "400"}])
def test_unknown(event):
    row = timeline(event, {"timestamp": 70000})
    assert row["death_count"] == 2
    assert row["death_times"] == ["01:10"]
    assert row["unknown_death_times"] == 1
    assert row["deaths_before_10"] is row["deaths_before_15"] is None
    assert row["death_buckets"] == {}


def test_zero():
    assert timeline()["deaths_before_15"] == 0
    assert timeline({"timestamp": 0})["death_times"] == ["00:00"]


def fixture():
    start, end = evening(datetime.now(timezone.utc))
    rows = []
    for index, (instant, count) in enumerate([(start, 4), (end - timedelta(seconds=1), 7),
                                               (end, 70), (start, None)]):
        rows.append(dict(match_id=f"TEST_{index}", game_start_ms=int(instant.timestamp()*1000),
                         game_duration_seconds=1800, champion_id=1, champion_name="测试",
                         role="TOP", win=True, timeline_status="available", timeline_available=True,
                         included_in_aggregate=True, kills=0, deaths=1, assists=count,
                         **timeline({})))
    return dict(schema_version="1.0", metadata={}, request={}, recent_summary={},
                player=dict(game_name="sample", tag_line="test", riot_id="sample#test"), matches=rows)


def test_full_cli(tmp_path):
    data = fixture()
    data["matches"].append(data["matches"][0])
    path = tmp_path / "data.json"
    path.write_text(json.dumps(data), encoding="utf8")
    output = subprocess.check_output([sys.executable, "scripts/generate_markdown_report.py",
                                      "--input", str(path), "--question", "昨天晚上我总共收获多少助攻呀"],
                                     text=True, encoding="utf8")
    date = evening(datetime.now(timezone.utc))[0].date()
    assert output == f"""## 助攻核对 · {date} 18:00 至次日 00:00（北京时间，按开局，右端不含）
本地摘要，仅覆盖文件内对局
- TEST_0 助攻 4 次
- TEST_1 助攻 7 次
- TEST_3 助攻缺失
可核实 2 局，助攻小计 11 次。
另有 1 局无法核实，请补取详情。不能确定整晚总数。
如需核对整晚，请改用 --riot-id 查询。
"""
    print(output)


def test_full_report():
    data = fixture()
    for row in data["matches"]:
        row.update(assists=0, kda=0, cs_per_min=1, gold_per_min=1, damage_per_min=1,
                   vision_score=1, kill_participation=0, damage_share=0, gold_share=0)
    data["recent_summary"] = aggregate_recent_matches(data["matches"])
    report = render_deterministic_report(data)
    assert "00:00" not in report and "0/4" in report
    assert report.count("次时间未知") == 4
    assert "前 15 分钟平均死亡" not in report
    assert "15分钟前死亡 | N/A" in report


def test_transport(monkeypatch):
    from app.lol.riot_client import RiotClient
    monkeypatch.setenv("RIOT_API_KEY", "fake")
    def fake(self, url, timeout_s=15):
        if "by-riot-id" in url:
            return {"puuid": "player"}
        if "by-puuid" in url:
            assert "startTime=" in url and "endTime=" in url
            return ["A", "B"]
        if url.endswith("/B"):
            raise ValueError("unavailable")
        return {"metadata": {"matchId": "A"}, "info": {"gameStartTimestamp": 1767268800000,
                "participants": [{"puuid": "other", "assists": 88}, {"puuid": "player", "assists": 3}]}}
    monkeypatch.setattr(RiotClient, "_get", fake)
    from app.lol.match_questions import fetch
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    assert len(fetch(RiotClient(), "player#CN", *evening(now))["matches"]) == 2
    output = answer("昨晚几次助攻", riot_id="player#CN", now=now)
    assert "小计 3 次" in output and "88" not in output and "B 开局时间" in output


def test_clarify():
    assert "对线期还是团战" in answer("我怎么又暴毙了")
    assert "未知" in answer("前期死亡", fixture())

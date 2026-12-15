"""Bounded post-game workflow for bottom-lane gold leads."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import sqlite3
from uuid import uuid4

from requests import RequestException

from app.harness.models import HarnessConfig
from app.agent.adc_check import verify_rows
from app.harness.runtime import ReviewHarness
from app.harness.steps import (
    CoachDraft, DraftPreparationResult, EvaluationResult, EvaluationVerdict,
    KnowledgeCitation, KnowledgeEvidence,
)
from app.harness.store import FileRunStore
from app.rag.hybrid import LocalHybridKnowledgeProvider
from app.rag.models import KnowledgeQuery


def gold_delta(frames, player, opponent):
    for frame in frames:
        if frame.get("timestamp") != 900000:
            continue
        stats = frame.get("participantFrames", {})
        gold = [stats.get(str(target), {}).get("totalGold") for target in (player, opponent)]
        if all(type(value) is int and value >= 0 for value in gold):
            return gold[0] - gold[1]
    return None


def mid_deaths(events, player, total):
    times = [event.get("timestamp") for event in events
             if event.get("type") == "CHAMPION_KILL" and event.get("victimId") == player]
    if len(times) != total or any(type(moment) is not int or moment < 0 for moment in times):
        return None
    return sum(900000 < moment <= 1500000 for moment in times)


def resources(events, team, complete):
    if not complete:
        return None
    counts = [0, 0]
    for event in events:
        if event.get("type") != "ELITE_MONSTER_KILL" or event.get("monsterType") not in (
            "DRAGON", "BARON_NASHOR"
        ):
            continue
        moment = event.get("timestamp")
        if type(moment) is not int or moment < 0:
            return None
        if 900000 < moment <= 1500000:
            owner = event.get("killerTeamId")
            if owner not in (100, 200):
                return None
            counts[int(owner != team)] += 1
    return counts


def collect(client, subject, pool, raw):
    rows = []
    skipped = []
    for match in dict.fromkeys(client.get_recent_match_ids(subject, count=10, queue=420)):
        try:
            detail = client.get_match_detail(match)
            if detail["metadata"]["matchId"] != match:
                raise ValueError()
            info = detail["info"]
            players = info["participants"]
            player, = [row for row in players if row["puuid"] == subject]
            if player.get("teamPosition") != "BOTTOM" or info["gameDuration"] < 900:
                skipped.append(match)
                continue
            team = player["teamId"]
            if type(player["win"]) is not bool or team not in (100, 200):
                raise ValueError()
            opponents = [row["participantId"] for row in players
                         if row.get("teamPosition") == "BOTTOM" and row["teamId"] != team]
            row = dict(match=match, win=player["win"], delta=None, deaths=None, resources=None)
            rows.append(row)
            raw[match] = (detail, None)
        except (RequestException, KeyError, TypeError, ValueError):
            skipped.append(match)
            continue
        try:
            timeline = client.get_match_timeline(match)
            if timeline["metadata"]["matchId"] != match:
                continue
            raw[match] = (detail, timeline)
            frames = timeline["info"]["frames"]
            events = [event for frame in frames for event in frame["events"]]
            complete = bool(frames) and frames[-1]["timestamp"] >= min(1500000, info["gameDuration"] * 1000)
            tasks = {
                "deaths": pool.submit(mid_deaths, events, player["participantId"], player.get("deaths")),
                "resources": pool.submit(resources, events, team, complete),
            }
            if len(opponents) == 1:
                tasks["delta"] = pool.submit(gold_delta, frames, player["participantId"], opponents[0])
            for key, task in tasks.items():
                row[key] = task.result()
        except (RequestException, KeyError, TypeError, ValueError, AttributeError):
            continue
    return rows, skipped


def lookup(query):
    provider = LocalHybridKnowledgeProvider.from_directory(Path(__file__).resolve().parents[2] / "data/rag_docs")
    result = provider.search(KnowledgeQuery(text=query, top_k=2))
    citations = tuple(KnowledgeCitation(
        f"K{index}", hit.chunk_id, None, hit.metadata.source_id, hit.metadata.title, hit.content
    ) for index, hit in enumerate(result.hits, 1))
    return KnowledgeEvidence(context="\n".join(item.content for item in citations),
                             source_ids=tuple(item.source_id for item in citations),
                             citations=citations, abstained=not citations)


def target(rows):
    if not any(row["delta"] is not None for row in rows):
        return None
    if any(row["delta"] is not None and row["delta"] > 0 and not row["win"] for row in rows):
        return "接下来三局下路，每局记录领先后第一次死亡或争龙前的兵线和队友位置。"
    return "接下来三局下路，每局记录15分钟对位经济差，回看一次漏兵或回城。"


def render(facts, evidence):
    rows = facts["rows"]
    known = [row for row in rows if row["delta"] is not None]
    leads = [row for row in known if row["delta"] > 0]
    losses = [row for row in leads if not row["win"]]
    lines = [facts["source"], "最近最多10局单双排 · 按下路位置筛选",
             f"可核对15分钟经济差 {len(known)}/{len(rows)} 局，跳过 {len(facts['skipped'])} 局。"]
    if leads:
        lines.append(f"领先 {len(leads)} 局，其中输掉 {len(losses)} 局。")
    elif known:
        lines.append("可核实对局未发现领先，先检查对线阶段。")
    else:
        lines.append("无法验证领先，请检查分路、对手及15分钟时间线。")
    lines.append("经济差为本人减对位。死亡和双方龙数统计15分钟后至25分钟或结束，龙数含小龙和大龙。")
    for row in rows:
        gold = "未知" if row["delta"] is None else f"{row['delta']:+d}"
        deaths = "未知" if row["deaths"] is None else str(row["deaths"])
        dragons = "未知" if row["resources"] is None else "/".join(map(str, row["resources"]))
        lines.append(f"{row['match']} · {'胜' if row['win'] else '负'} · 经济差 {gold} · 死亡 {deaths} · 龙 {dragons}")
    for row in losses:
        if row["deaths"] or (row["resources"] and row["resources"][1] > row["resources"][0]):
            lines.append(f"建议回看 {row['match']} 的中期站位和资源争夺。统计不能证明具体败因。")
            break
    if any(None in (row["delta"], row["deaths"], row["resources"]) for row in rows):
        lines.append("未知项未作零值处理，请补取时间线或核对录像。")
    for item in evidence.citations:
        lines.append(f"[{item.citation_id}] {item.title} · {item.source_id}\n{item.content}")
    if not evidence.citations:
        lines.append("没有适用知识，以下仅提供记录建议。")
    if facts["previous"]:
        lines.append("上次目标 · " + facts["previous"])
        lines.append(facts["progress"])
    goal = target(rows)
    if goal:
        lines.append("训练目标 · " + goal)
    return "\n\n".join(lines)


class Draft:
    def __init__(self, coach=None):
        self.coach = coach

    def prepare(self, request):
        facts = request.player_summary
        evidence = lookup(facts["search"])
        text = render(facts, evidence)
        if self.coach and evidence.citations and target(facts["rows"]):
            text += self.coach(facts, evidence)
        return DraftPreparationResult(draft=CoachDraft(text), knowledge=evidence)


class Verify:
    def __init__(self, raw, subject):
        self.raw = raw
        self.subject = subject

    def evaluate(self, request):
        facts = request.player_summary
        expected = lookup(facts["search"])
        baseline = render(facts, expected)
        permitted = [baseline]
        if expected.citations and target(facts["rows"]):
            permitted.extend(baseline + option for option in PROMPTS)
        valid = (verify_rows(facts["rows"], self.raw, self.subject)
                 and request.knowledge == expected and request.report in permitted)
        return EvaluationResult(score=100 if valid else 0,
                                verdict=EvaluationVerdict.PASS if valid else EvaluationVerdict.FAIL,
                                summary="核对固定字段、全文与知识原文")


PROMPTS = (
    "\n\n模型建议 · 回看资源刷新前的站位，队友能否及时支援？",
    "\n\n模型建议 · 回看离线前的兵线，支援时有没有更安全的路线？",
)


def review(client, subject, question, root, demo=False, coach=None):
    if not any(term in question.lower() for term in ("adc", "下路", "射手")):
        return "请说明是否复盘下路对线优势与最终胜负。"
    if not any(term in question for term in ("优势", "领先", "压制", "压着", "压刀", "赢线")):
        return "你想核对下路对位经济和胜负吗？可以问“下路领先为什么还输？”"
    key = sha256(f"{demo}:{subject}".encode()).hexdigest()
    root.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        raw = {}
        rows, skipped = collect(client, subject, pool, raw)
    if not rows:
        return "没有可核实的下路样本，请检查战绩权限、分路和比赛时长。未更新训练目标。"
    with sqlite3.connect(root / "goals.sqlite") as db:
        db.execute("CREATE TABLE IF NOT EXISTS goals(player TEXT PRIMARY KEY, goal TEXT, run TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS observations(player TEXT, match TEXT, "
                   "PRIMARY KEY(player, match))")
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT goal FROM goals WHERE player=?", (key,)).fetchone()
        seen = {item[0] for item in db.execute("SELECT match FROM observations WHERE player=?", (key,))}
        fresh = [row for row in rows if row["match"] not in seen]
        known = [row for row in fresh if row["delta"] is not None]
        progress = "没有新对局，无法评价进展。"
        if fresh:
            leads = [row for row in known if row["delta"] > 0]
            progress = (f"新见 {len(fresh)} 局，可核实 {len(known)} 局，领先 {len(leads)} 局，"
                        f"领先后落败 {sum(not row['win'] for row in leads)} 局。"
                        "战绩不能证明训练动作已完成。")
        facts = dict(rows=rows, skipped=skipped, previous=previous[0] if previous else None,
                     progress=progress, source="模拟对局 · 仅演示" if demo else "Riot 对局详情及时间线",
                     search="赢局与输局比较 差异幅度 样本数量 录像检查方向 因果结论"
                     if target(rows) else "比赛统计 时间线 录像 证据分层")
        store = FileRunStore(root, "adc-" + uuid4().hex)
        harness = ReviewHarness(store=store, draft_preparer=Draft(coach), evaluator=Verify(raw, subject),
                                reviser=None, config=HarnessConfig(max_revisions=0,
                                                                  allow_deterministic_fallback=False))
        manifest = harness.run(player_summary=facts, deterministic_report="证据未通过，请重新检查对局。",
                               user_utterance=question)
        if manifest.status.value != "published":
            return "审核未通过，未发布，也未更新目标。"
        final = (store.run_directory / "output/final_report.md").read_text(encoding="utf8")
        goal = target(rows)
        db.executemany("INSERT OR IGNORE INTO observations VALUES (?,?)",
                       [(key, row["match"]) for row in fresh])
        if goal:
            db.execute("INSERT OR REPLACE INTO goals VALUES (?,?,?)", (key, goal, manifest.run_id))
        return final

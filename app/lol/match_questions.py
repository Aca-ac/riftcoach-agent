"""Deterministic player-facing answers backed by Riot Match-V5 or a local Summary."""

import re
from datetime import datetime, timedelta, timezone

from requests import RequestException

from app.lol.riot_client import RiotClient


def evening(now):
    midnight = now.astimezone(timezone(timedelta(hours=8))).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return midnight - timedelta(hours=6), midnight


def fetch(client, riot_id, start, end):
    name, tag = riot_id.rsplit("#", 1)
    puuid = client.get_account_by_riot_id(name, tag)["puuid"]
    ids = client.get_window_ids(puuid, int(start.timestamp()), int(end.timestamp()))
    rows = []
    for match_id in dict.fromkeys(ids):
        row = {"match_id": match_id}
        try:
            detail = client.get_match_detail(match_id)
            if detail["metadata"]["matchId"] != match_id:
                raise ValueError("Match identity mismatch")
            info = detail["info"]
            row["game_start_ms"] = info.get("gameStartTimestamp")
            player, = [person for person in info["participants"] if person.get("puuid") == puuid]
            row["assists"] = player.get("assists")
        except (RequestException, ValueError, KeyError, TypeError, AttributeError):
            pass
        rows.append(row)
    return {"matches": rows, "limited": len(ids) >= 100}


def assists(data, start, end, live):
    label = "Riot 对局详情" if live else "本地摘要，仅覆盖文件内对局"
    lines = [f"## 助攻核对 · {start:%Y-%m-%d} 18:00 至次日 00:00（北京时间，按开局，右端不含）", label]
    seen = {}
    missing = len(data.get("failed_matches", []))
    for row in data["matches"]:
        match_id = row.get("match_id")
        if not isinstance(match_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", match_id):
            missing += 1
            continue
        pair = (row.get("game_start_ms"), row.get("assists"))
        if match_id in seen and seen[match_id] != pair:
            pair = (None, None)
        seen[match_id] = pair
    counts = []
    for match_id, (instant, amount) in seen.items():
        if type(instant) is not int or instant <= 0:
            lines.append(f"- {match_id} 开局时间或详情缺失，无法确认归属")
        elif not start.timestamp() * 1000 <= instant < end.timestamp() * 1000:
            continue
        elif type(amount) is not int or amount < 0:
            lines.append(f"- {match_id} 助攻缺失")
        else:
            counts.append(amount)
            lines.append(f"- {match_id} 助攻 {amount} 次")
            continue
        missing += 1
    if counts:
        lines.append(f"可核实 {len(counts)} 局，助攻小计 {sum(counts)} 次。")
    else:
        lines.append("没有可核实的对局，无法统计助攻。")
    if missing:
        lines.append(f"另有 {missing} 局无法核实，请补取详情。不能确定整晚总数。")
    if data.get("limited"):
        lines.append("达到查询上限，可能仍有遗漏。")
    if not live:
        lines.append("如需核对整晚，请改用 --riot-id 查询。")
    return "\n".join(lines)


def answer(text, data=None, riot_id=None, now=None):
    request = re.fullmatch(
        r"(?:请)?(?:帮我|给我)?(?:复盘|分析)(?:一下)?(?:我)?(?:的)?最近(?:的)?(十|[1-9][0-9]?|100)(?:局|场)(?:比赛|对局)?[。？！?]?",
        text.strip(),
    )
    if request:
        from app.lol.report_renderer import render_deterministic_report

        count = 10 if request[1] == "十" else int(request[1])
        if data is None:
            return f"请先使用 build_player_summary.py --count {count} 生成摘要，再通过 --input 提供文件。"
        if data["request"].get("count") != count or data["request"].get("queue_fallback_used"):
            return "摘要请求范围不符或队列发生回退，请按指定场次和队列重新生成。"
        return render_deterministic_report(data)
    if "助攻" in text:
        if not re.search("昨晚|昨天晚上|昨夜", text) or not re.search("几|多少|总计|合计", text):
            return "请明确时间和统计项。目前支持“昨晚我一共拿了几个助攻？”"
        if re.search("排位|匹配|第.+局|最多|最少|平均|队友|对方|击杀|死亡", text):
            return "仅支持玩家本人昨晚所有队列的助攻合计，请确认范围。"
        start, end = evening(now or datetime.now(timezone.utc))
        if data is not None:
            return assists(data, start, end, False)
        if not riot_id or not re.fullmatch(r"[^#]+#[^#]+", riot_id):
            return "请提供 --riot-id 玩家名#标签 或 --input 玩家摘要文件。"
        try:
            client = RiotClient()
        except RuntimeError:
            return "缺少 RIOT_API_KEY，请在本地配置密钥或传入 --input 玩家摘要。"
        try:
            records = fetch(client, riot_id, start, end)
        except (RequestException, KeyError, ValueError, TypeError):
            return "无法获取战绩，请检查 Riot ID、区域、密钥及网络后重试。"
        return assists(records, start, end, True)
    if re.search("暴毙|被秒|阵亡|死亡|送回泉水", text):
        lane = bool(re.search("对线|前期|前15分钟", text))
        fight = "团战" in text
        if lane == fight:
            return "主要发生在对线期还是团战？请补充阶段和具体局次。"
        if fight:
            return "请提供团战录像和时间点，核对进场前的站位与队友距离。仅凭死亡次数无法确定原因。"
        if not data:
            return "请用 --input 提供含时间线的玩家摘要，以核对前15分钟死亡。"
        lines = ["## 前15分钟死亡核对（含第15分钟整，按文件逐局）"]
        for row in data["matches"]:
            count = row.get("deaths_before_15")
            valid = (row.get("timeline_available") is True and not row.get("unknown_death_times")
                     and not row.get("death_count_mismatch") and type(count) is int and count >= 0)
            value = f"{count} 次" if valid else "未知，请补取完整时间线"
            lines.append(f"- {row['match_id']} {value}")
        if len(lines) == 1:
            lines.append("摘要没有可核对的对局。")
        lines.append("计数不能确定原因，请回看死亡前的兵线和视野。")
        return "\n".join(lines)
    return "目前支持昨晚助攻合计和死亡复盘，请指定其中一项。"

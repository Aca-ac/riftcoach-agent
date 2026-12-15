"""Independent reconstruction from Match-V5 frames, never from rendered prose."""


def verify_rows(rows, raw, subject):
    if set(raw) != {row["match"] for row in rows}:
        return False
    for row in rows:
        detail, timeline = raw[row["match"]]
        players = detail["info"]["participants"]
        own, = [person for person in players if person["puuid"] == subject]
        if (detail["metadata"]["matchId"] != row["match"] or own["win"] != row["win"]
                or own["teamPosition"] != "BOTTOM"):
            return False
        expected = [None, None, None]
        if timeline is not None:
            if timeline["metadata"]["matchId"] != row["match"]:
                return False
            frames = timeline["info"]["frames"]
            events = [event for frame in frames for event in frame["events"]]
            enemy = [person for person in players if person.get("teamPosition") == "BOTTOM"
                     and person["teamId"] != own["teamId"]]
            snapshots = [frame for frame in frames if frame["timestamp"] == 900000]
            if len(enemy) == len(snapshots) == 1:
                wallet = snapshots[0].get("participantFrames", {})
                values = [wallet.get(str(person["participantId"]), {}).get("totalGold")
                          for person in (own, enemy[0])]
                if all(type(value) is int and value >= 0 for value in values):
                    expected[0] = values[0] - values[1]
            victims = [event.get("timestamp") for event in events
                       if event.get("type") == "CHAMPION_KILL"
                       and event.get("victimId") == own["participantId"]]
            if len(victims) == own.get("deaths") and all(
                type(time) is int and time >= 0 for time in victims
            ):
                expected[1] = len([time for time in victims if 900000 < time <= 1500000])
            if frames and frames[-1]["timestamp"] >= min(detail["info"]["gameDuration"], 1500) * 1000:
                owners = []
                for event in events:
                    if (event.get("type") != "ELITE_MONSTER_KILL"
                            or event.get("monsterType") not in {"BARON_NASHOR", "DRAGON"}):
                        continue
                    moment = event.get("timestamp")
                    if type(moment) is not int or moment < 0:
                        break
                    if 900000 < moment <= 1500000:
                        if event.get("killerTeamId") not in (100, 200):
                            break
                        owners.append(event["killerTeamId"])
                else:
                    allies = owners.count(own["teamId"])
                    expected[2] = [allies, len(owners) - allies]
        if expected != [row["delta"], row["deaths"], row["resources"]]:
            return False
    return True

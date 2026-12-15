"""Offline intent routing and evidence selection. No production settings changed."""

import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path

from scripts.benchmark_evidence_rescue import (
    BgeM3, DATA, KnowledgeQuery, LocalHybridKnowledgeProvider, TracePolicy,
    cases, fresh, prepare, select,
)


def route(text):
    if re.search("动画|退款|插件|音效|字体|背景图|表情|徽章|补偿|昵称|名字叫|积分升级|"
                 "按键|改名|快捷键|密码|维护|客户端|直播|设置|小地图|转区|点券|"
                 "怎么把.+变成|如何关闭|绑定|售价|特效|皮肤|屏蔽|账号|键位|音量", text):
        return "support"
    if re.search("谁击杀|被谁|第几局|哪一[局盘场]|是[哪谁]|一共|总共|"
                 "(昨天|上周|上个月|最近|这周|本周|昨晚|前天).*(几次|多少|几只|最高|最低|几把|几场|几局|几回|谁)", text):
        return "match"
    return "knowledge"


@dataclass(frozen=True)
class Rule:
    score: float
    gap: float
    max_rank: int


def capture(provider, policy, text):
    query = KnowledgeQuery(text=text, top_k=3)
    result = provider.search(query)
    dense = sorted((hit for hit in policy.candidates if hit.metadata.attributes["dense_rank"]),
                   key=lambda hit: hit.metadata.attributes["dense_rank"])
    return query, result, policy.candidates, dense


def choose(policy, state, rule):
    query, result, candidates, dense = state
    if rule is not None and route(query.text) != "knowledge":
        return ()
    if (rule is None or result.hits or not dense
            or result.diagnostics["reason"] != "insufficient_evidence"):
        return result.hits
    first = dense[0]
    margin = first.metadata.attributes["dense_score"]
    if len(dense) > 1:
        margin -= dense[1].metadata.attributes["dense_score"]
    if margin < rule.gap or first.rank > rule.max_rank:
        return ()
    return select(policy, query, candidates, rule.score, True)


def evaluate(policy, batch, rule):
    totals = [0] * 6
    details = []
    for row, state in batch:
        gold = set(row["expected"])
        hits = [hit.metadata.title for hit in choose(policy, state, rule)]
        correct = bool(gold.intersection(hits))
        values = [bool(gold), correct, bool(gold and hits and not correct), not gold,
                  bool(not gold and hits), len(set(hits) - gold) if gold else 0]
        totals = [total + value for total, value in zip(totals, values, strict=True)]
        details.append("、".join(hits) or "空")
    return totals, details


def read_audit():
    with (DATA / "evaluation/route_v2.tsv").open(encoding="utf8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            row["expected"] = [] if row["expected"] == "-" else [row["expected"]]
            yield row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("--audit", nargs=3, type=float)
    parser.add_argument("--query")
    args = parser.parse_args()
    if args.query and route(args.query) != "knowledge":
        print(route(args.query), "跳过知识检索")
        return
    _, corpus, _, probes = prepare()
    policy = TracePolicy()
    provider = LocalHybridKnowledgeProvider(corpus, embedding_provider=BgeM3(args.model),
                                            evidence_policy=policy, allow_embedding_fallback=False)
    if args.query:
        state = capture(provider, policy, args.query)
        rule = Rule(*args.audit) if args.audit else None
        print([hit.metadata.title for hit in choose(policy, state, rule)])
        return
    prior = list(cases("dev")) + list(cases("holdout")) + probes + list(fresh())
    rows = list(read_audit()) if args.audit else prior
    if args.audit:
        assert not {row["query"] for row in prior}.intersection(row["query"] for row in rows)
    batch = [(row, capture(provider, policy, row["query"])) for row in rows]
    options = [("原审核", None), ("只分流", Rule(2, 0, 31)), ("分流加宽松补查", Rule(.55, 0, 31))]
    baseline = evaluate(policy, batch, None)[0]
    if args.audit:
        best = Rule(*args.audit)
    else:
        trials = []
        for threshold in (.45, .5, .55, .6, .65, .7):
            for gap in (0, .01, .025, .05, .08):
                for rank in (1, 2, 3, 5, 31):
                    rule = Rule(threshold, gap, rank)
                    _, hits, wrong, _, false, extra = evaluate(policy, batch, rule)[0]
                    if false <= baseline[4] and wrong <= baseline[2] + 3:
                        trials.append(((hits, -false, -wrong, -extra, threshold, gap, -rank), rule))
        best = max(trials, key=lambda pair: pair[0])[1]
    print(f"参数 {best.score} {best.gap} {int(best.max_rank)}")
    options.append(("约束选型", best))
    print("|方案|可答|命中|只返标注外|不可答|误返|可答题额外小节|")
    print("|---|---|---|---|---|---|---|")
    outputs = []
    for label, rule in options:
        counts, titles = evaluate(policy, batch, rule)
        print("|" + label + "|" + "|".join(map(str, counts)) + "|")
        outputs.append(titles)
    print("\n|输入|目标|路由|原审核|只分流|宽松|选型|")
    print("|---|---|---|---|---|---|---|")
    for index, row in enumerate(rows):
        choices = [titles[index] for titles in outputs]
        if args.audit or len(set(choices)) > 1:
            print("|" + "|".join([row["query"], "、".join(row["expected"]) or "空",
                                  route(row["query"]), *choices]) + "|")


if __name__ == "__main__":
    main()

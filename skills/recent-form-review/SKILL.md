---
name: recent-form-review
description: Review a validated recent-match summary and deterministic report using attributable RiftCoach knowledge. Use for recent form, recent match trends, recurring weaknesses, or short training-priority requests.
---

# Recent Form Review

## Objective

Produce a grounded review of trends across multiple completed matches. Treat the supplied player summary and deterministic report as the only sources of player-specific facts.

## Workflow

1. Validate that the input contains Player Summary Schema v1.0 data.
2. Identify repeated patterns across the aggregate and match rows.
3. 如需解释指标、样本限制或训练原则，只调用一次 `knowledge.search`，用一个简短查询检索最关键的问题，最多返回两条。禁止按位置或指标并行检索。收到结果后直接写报告，证据不足时明确说明。按输入实际位置分组列出场次和胜负，保留对应对局依据。
4. Separate measured facts, cautious interpretations, and training actions.
5. 用中文 Markdown 在 450 字内完成复盘。只列整体胜负、各分路场次胜负（单局注明样本不足）、一局可核对的比赛编号与指标、一项带复查标准的训练建议和证据限制。引用检索结果时保留 source_id。不要重复输入表格，不输出 JSON。

## Evidence Rules

- Preserve all numbers from the deterministic inputs exactly.
- Cite retrieved knowledge by `source_id` when it affects a conclusion.
- State insufficient evidence when the summary or RAG result cannot support a claim.
- Treat correlations as review clues, not proven causes.

## Forbidden Behavior

- Do not infer live match state, hidden information, or real-time cooldowns.
- Do not invent rank, matchup, patch-meta, win-rate, build, or rune data.
- Do not call tools outside the manifest allowlist.
- Do not publish a model draft without the configured quality gate.

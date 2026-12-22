# Candidate input contract

Use one JSON object per line. Every candidate represents an event, not a duplicate article. The scorer accepts the following fields:

```json
{
  "topic_id": "T-20261222-001",
  "title": "候选标题",
  "event_summary": "已确认的事件摘要",
  "why_now": "传播窗口与受众需求",
  "audience": "目标受众",
  "angle": "账号观点与内容增量",
  "content_gain": "观众获得的解释、方法或判断",
  "recommended_platforms": ["douyin"],
  "recommended_format": "口播解释",
  "duration_seconds": 60,
  "hook_options": ["候选钩子"],
  "title_options": ["候选标题"],
  "cta": "CTA",
  "primary_kpi": "有效观看",
  "evidence_refs": ["source:primary-001", "snapshot:abc"],
  "risk_review": {
    "hard_filter_failures": [],
    "notes": "已检查版权、隐私与平台规则"
  },
  "dimensions": {
    "relevance": 4,
    "momentum": 4,
    "demand": 3,
    "evidence": 5,
    "content_gain": 4,
    "feasibility": 4,
    "commercial_potential": 3
  },
  "confidence": 0.8,
  "lane": "standard",
  "expiry_at": "2026-12-23T12:00:00+08:00",
  "deadline": "2026-12-22T22:00:00+08:00",
  "owner": "待填写",
  "decision": "DROP"
}
```

Rules:

- Dimension values are integers or decimals from 0 to 5.
- Use the anchors and weights in `config/scoring.yaml`; do not invent extra dimensions without changing configuration first.
- `risk_review.hard_filter_failures` contains IDs from `hard_filters` in the scoring configuration.
- A non-empty hard-filter list always produces `DROP`, regardless of score.
- `expiry_at <= deadline` produces `DROP`; missing or invalid timestamps remain blockers rather than being guessed.
- `decision` is a recommendation from the script, not G1 approval. The editor must replace it with a signed gate decision only after human review.

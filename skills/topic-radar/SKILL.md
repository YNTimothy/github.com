---
name: topic-radar
description: Evaluate authorized trend signals into evidence-backed short-video topic candidates and radar reports. Use for trend scanning, event clustering, topic scoring, and G1 preparation.
---

# Topic Radar

Turn collected signals into auditable topic recommendations. Stop before G1 approval and publication authority: the editor-in-chief must still make and record the decision.

## Required context

Read only the files needed for the current run:

- `config/accounts.yaml` if it exists, otherwise `config/accounts.example.yaml`;
- `config/editorial-mix.yaml` and `config/scoring.yaml`;
- `radar/sources.yaml` and `radar/topic-ontology.yaml`;
- `schemas/signal.schema.json` and `schemas/topic-card.schema.json`;
- existing snapshots and evidence referenced by the current input.

Use the repository root as the working directory.

## Workflow

1. Confirm the collection scope, account, observation window and lane. Stop if the source is not permitted by `radar/sources.yaml` or depends on bypassing login, CAPTCHA, access control or rate limits.
2. Save raw evidence before interpretation. For each signal, preserve source, timestamp, region, login context, original metric units and a snapshot or snapshot hash.
3. Cluster signals by event before scoring. Merge转载 and duplicates, but keep first report, follow-up, commentary and rumor separate as claim status.
4. Verify critical claims. Tier A primary evidence is required for critical facts; tier C discussion is demand or sentiment evidence only.
5. Score each event with the 0–5 anchors in `config/scoring.yaml`. Record uncertainty separately as confidence. Apply hard filters before considering high scores.
6. Write candidate JSONL according to [references/candidate-input.md](references/candidate-input.md) and run:

   ```powershell
   python skills/topic-radar/scripts/topic_radar.py score-candidates `
     radar/staging/candidates.jsonl `
     --scoring config/scoring.yaml `
     --output-dir radar/reports/YYYY-MM-DD
   ```

7. To validate and normalize collected signal JSONL:

   ```powershell
   python skills/topic-radar/scripts/topic_radar.py validate-signals `
     radar/staging/raw-signals.jsonl `
     --schema schemas/signal.schema.json `
     --output radar/staging/signals.jsonl
   ```

8. Review generated `topic_candidates.csv`, `topic_cards.jsonl` and `radar_report.md`. Check that high score did not override a hard risk, the expiry time is later than the minimum delivery time, and every important claim has traceable evidence.

## Output contract

The deterministic script calculates weighted scores and sorts recommendations, but it does not prove facts, access sources, or approve topics. Report:

- ranked `PRODUCE`, `WATCH`, and `DROP` recommendations;
- weighted score, confidence, dimension scores and hard-filter failures;
- evidence gaps, rights or platform risks, and time-window blockers;
- the next human action and responsible role.

Never mark G1 as passed without the editor-in-chief and required fact/compliance approval. Never start public publishing from this skill.

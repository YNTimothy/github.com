---
name: release-gate
description: Audit short-video release artifacts, claims, rights, AI records, subtitles, media specifications, and prior gates. Use before G5 release approval or when diagnosing why a release must be held.
---

# Release Gate

Produce an evidence-backed G5 audit. Codex recommends `PASS`, `HOLD`, or `FAIL`, but only the designated release approver can record final approval or authorize publication.

## Required inputs

Read the campaign artifacts and a release specification based on `templates/release-spec.yaml`. The specification must state:

- the final media files and each platform's dimensions, duration and audio requirements;
- subtitle files and legibility limits;
- required prior gates;
- the campaign directory containing `campaign.yaml`, `claims.csv`, `rights.csv`, `ai-manifest.csv` and gate records.

Read [references/audit-contract.md](references/audit-contract.md) when preparing or debugging the release specification.

## Workflow

1. Do not modify, rename or overwrite the final artifacts. Record their paths, sizes and hashes before checking.
2. Run the deterministic audit from the repository root:

   ```powershell
   python skills/release-gate/scripts/release_gate.py `
     --campaign-dir campaigns/YYYYMMDD_000_project `
     --spec campaigns/YYYYMMDD_000_project/release-spec.yaml `
     --output-dir campaigns/YYYYMMDD_000_project/07_qc
   ```

3. Review `release_gate_report.md` and `release_gate_result.json`. A missing tool, unreadable file, invalid schema or missing required evidence is a blocker, not a warning.
4. Manually inspect content that automation cannot prove: factual wording, context, brand meaning, music and visual fit, privacy, platform rules and public-release authority.
5. Treat `release_gate_record_HOLD.yaml` as a draft record. Change it to `PASS` only after every `CRITICAL` finding is resolved and the named approver signs. A named human may waive `MINOR` findings only with scope and expiry.

## Non-negotiable blockers

Hold release when any of the following is unresolved:

- required prior gate is absent or not passed;
- a claim, rights, AI record or platform variant is missing or unverified;
- ffprobe/ffmpeg is unavailable for a required technical check;
- dimensions, duration, streams, codec or measured loudness are outside the release specification;
- subtitles are invalid, overlap, exceed the configured line or reading-speed limits, or cannot be decoded;
- prohibited data or large media has accidentally entered the Git worktree.

Never publish, schedule, upload or bypass a platform restriction from this skill. A passing script does not replace G5 human approval.

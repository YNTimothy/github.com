#!/usr/bin/env python3
"""Deterministic helpers for signal validation and topic scoring."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, raw in enumerate(handle, start=1):
            text = raw.strip()
            if not text:
                continue
            try:
                value = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{line_number}: JSONL row must be an object")
            rows.append(value)
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def signal_fingerprint(row: dict[str, Any]) -> str:
    identity = "|".join(
        str(row.get(key, ""))
        for key in ("source_id", "source_url", "captured_at", "title")
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def validate_signals(args: argparse.Namespace) -> int:
    schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    rows = read_jsonl(Path(args.input))
    errors: list[str] = []
    unique_rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicates = 0

    for index, row in enumerate(rows, start=1):
        for issue in validator.iter_errors(row):
            location = ".".join(str(part) for part in issue.absolute_path) or "<root>"
            errors.append(f"row {index} at {location}: {issue.message}")
        fingerprint = signal_fingerprint(row)
        if fingerprint in seen:
            duplicates += 1
        else:
            seen.add(fingerprint)
            unique_rows.append(row)

    if errors:
        for item in errors:
            print(f"ERROR: {item}", file=sys.stderr)
        return 1

    if args.output:
        write_jsonl(Path(args.output), unique_rows)

    print(
        json.dumps(
            {
                "valid": len(rows),
                "unique": len(unique_rows),
                "duplicates_removed": duplicates,
                "output": args.output,
            },
            ensure_ascii=False,
        )
    )
    return 0


def parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def score_candidates(args: argparse.Namespace) -> int:
    config = yaml.safe_load(Path(args.scoring).read_text(encoding="utf-8"))
    dimensions = config.get("dimensions", [])
    dimension_names = [item["id"] for item in dimensions]
    weights = {item["id"]: float(item["weight"]) for item in dimensions}
    if abs(sum(weights.values()) - 100) > 1e-9:
        raise ValueError("Scoring weights must sum to 100")

    thresholds = config.get("decision_thresholds", {})
    produce_at = float(thresholds.get("produce", 75))
    watch_at = float(thresholds.get("watch", 60))
    hard_filter_ids = {
        item["id"] for item in config.get("hard_filters", []) if "id" in item
    }
    rows = read_jsonl(Path(args.input))
    output_rows: list[dict[str, Any]] = []

    for row in rows:
        scores = row.get("dimensions")
        if not isinstance(scores, dict):
            raise ValueError(f"{row.get('topic_id')}: dimensions must be an object")
        missing = [name for name in dimension_names if name not in scores]
        extra = [name for name in scores if name not in weights]
        if missing or extra:
            raise ValueError(
                f"{row.get('topic_id')}: dimension mismatch; "
                f"missing={missing}, extra={extra}"
            )

        weighted_total = 0.0
        normalized_scores: dict[str, float] = {}
        for item in dimensions:
            name = item["id"]
            raw = float(scores[name])
            if raw < 0 or raw > 5:
                raise ValueError(
                    f"{row.get('topic_id')}: {name} must be between 0 and 5"
                )
            normalized_scores[name] = round(raw, 2)
            weighted_total += raw / 5 * weights[name]

        confidence = float(row.get("confidence", 0))
        if confidence < 0 or confidence > 1:
            raise ValueError(f"{row.get('topic_id')}: confidence must be 0–1")

        risk = row.get("risk_review") or {}
        failures = list(risk.get("hard_filter_failures") or [])
        unknown_failures = [value for value in failures if value not in hard_filter_ids]
        if unknown_failures:
            raise ValueError(
                f"{row.get('topic_id')}: unknown hard filters: {unknown_failures}"
            )

        expiry = parse_timestamp(row.get("expiry_at"))
        deadline = parse_timestamp(row.get("deadline"))
        blockers: list[str] = []
        if deadline is None:
            blockers.append("invalid_or_missing_deadline")
        if row.get("expiry_at") is not None and expiry is None:
            blockers.append("invalid_expiry_at")
        if expiry is not None and deadline is not None and expiry <= deadline:
            blockers.append("expired_before_deadline")

        if failures:
            recommendation = "DROP"
        elif blockers:
            recommendation = "DROP"
        elif weighted_total >= produce_at:
            recommendation = "PRODUCE"
        elif weighted_total >= watch_at:
            recommendation = "WATCH"
        else:
            recommendation = "DROP"

        scored = dict(row)
        score_block = scored.setdefault("score", {})
        score_block.update(
            {
                "weighted_total": round(weighted_total, 2),
                "confidence": round(confidence, 2),
                "dimensions": normalized_scores,
                "recommendation": recommendation,
                "blockers": blockers,
            }
        )
        scored["decision"] = recommendation
        output_rows.append(scored)

    rank = {"PRODUCE": 0, "WATCH": 1, "DROP": 2}
    output_rows.sort(
        key=lambda item: (
            rank[item["decision"]],
            -float(item["score"]["weighted_total"]),
            str(item.get("topic_id", "")),
        )
    )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(output_dir / "topic_cards.jsonl", output_rows)

    csv_fields = [
        "topic_id",
        "decision",
        "weighted_total",
        "confidence",
        "lane",
        "deadline",
        "expiry_at",
        "owner",
        "blockers",
        "hard_filter_failures",
        "title",
    ]
    with (output_dir / "topic_candidates.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        for row in output_rows:
            writer.writerow(
                {
                    "topic_id": row.get("topic_id", ""),
                    "decision": row["decision"],
                    "weighted_total": row["score"]["weighted_total"],
                    "confidence": row["score"]["confidence"],
                    "lane": row.get("lane", ""),
                    "deadline": row.get("deadline", ""),
                    "expiry_at": row.get("expiry_at", ""),
                    "owner": row.get("owner", ""),
                    "blockers": "; ".join(row["score"]["blockers"]),
                    "hard_filter_failures": "; ".join(
                        row.get("risk_review", {}).get("hard_filter_failures", [])
                    ),
                    "title": row.get("title", ""),
                }
            )

    report_lines = [
        f"# 选题雷达报告 {datetime.now().astimezone().date().isoformat()}",
        "",
        "> 本报告给出评分与建议，不代替 G1 选题签发。",
        "",
        "| 排名 | 选题 | 建议 | 加权分 | 置信度 | 通道 | 阻塞项 |",
        "|---:|---|---|---:|---:|---|---|",
    ]
    for index, row in enumerate(output_rows, start=1):
        blockers = [
            *row["score"]["blockers"],
            *row.get("risk_review", {}).get("hard_filter_failures", []),
        ]
        report_lines.append(
            "| {index} | {topic_id} {title} | {decision} | {score:.2f} | "
            "{confidence:.2f} | {lane} | {blockers} |".format(
                index=index,
                topic_id=row.get("topic_id", ""),
                title=row.get("title", ""),
                decision=row["decision"],
                score=row["score"]["weighted_total"],
                confidence=row["score"]["confidence"],
                lane=row.get("lane", ""),
                blockers="；".join(blockers) or "无",
            )
        )

    report_lines.extend(
        [
            "",
            "## 人工复核",
            "",
            "- [ ] 已核对关键主张的一级证据",
            "- [ ] 已检查权利、隐私、平台规则和 AI 披露",
            "- [ ] 已确认事件时效能覆盖最低制作周期",
            "- [ ] 已核对账号定位、内容配比、WIP 和产能",
            "- [ ] 由主编记录 G1 决定",
            "",
        ]
    )
    (output_dir / "radar_report.md").write_text(
        "\n".join(report_lines), encoding="utf-8"
    )

    counts = {
        key: sum(1 for row in output_rows if row["decision"] == key)
        for key in ("PRODUCE", "WATCH", "DROP")
    }
    print(
        json.dumps(
            {
                "candidates": len(output_rows),
                "recommendations": counts,
                "output_dir": str(output_dir),
            },
            ensure_ascii=False,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate-signals", help="Validate and deduplicate signals")
    validate.add_argument("input")
    validate.add_argument("--schema", required=True)
    validate.add_argument("--output")
    validate.set_defaults(func=validate_signals)

    score = subparsers.add_parser("score-candidates", help="Score topic candidates")
    score.add_argument("input")
    score.add_argument("--scoring", required=True)
    score.add_argument("--output-dir", required=True)
    score.set_defaults(func=score_candidates)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001 - CLI should surface a concise failure
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

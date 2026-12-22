#!/usr/bin/env python3
"""Emit a JSON report when tracked platform rules need review."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/platform-rules.yaml"


def parse_date(value: object) -> date | None:
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def main() -> int:
    if not CONFIG.exists():
        print(json.dumps({"due": False, "reason": "No config/platform-rules.yaml"}, ensure_ascii=False))
        return 0

    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    today = date.today()
    due_items: list[dict[str, object]] = []

    for platform in data.get("platforms", []):
        next_review = parse_date(platform.get("next_review_at"))
        missing_baseline = not platform.get("official_rules") or not platform.get("verified_at")
        expired = next_review is None or next_review <= today
        if missing_baseline or expired:
            reasons: list[str] = []
            if not platform.get("official_rules"):
                reasons.append("缺少官方规则链接")
            if not platform.get("verified_at"):
                reasons.append("缺少核对日期")
            if next_review is None:
                reasons.append("缺少下次复核日期")
            elif expired:
                reasons.append(f"已于 {next_review.isoformat()} 到期")
            due_items.append(
                {
                    "platform_id": platform.get("platform_id"),
                    "name": platform.get("name"),
                    "reasons": reasons,
                    "owner": platform.get("verified_by"),
                }
            )

    body_lines = [
        "以下平台规则需要人工依据官方来源复核：",
        "",
        "| 平台 | 原因 | 当前负责人 |",
        "|---|---|---|",
    ]
    for item in due_items:
        reasons = "；".join(str(reason) for reason in item["reasons"])
        body_lines.append(
            f"| {item['name'] or item['platform_id']} | {reasons} | {item['owner'] or '待填写'} |"
        )
    body_lines.extend(
        [
            "",
            "复核后请更新 `config/platform-rules.yaml` 中的官方链接、核对日期、复核日期和负责人。",
            "不要在本 Issue 中粘贴密钥、Cookie 或受限数据。",
        ]
    )

    print(
        json.dumps(
            {
                "due": bool(due_items),
                "title": f"[Platform Review] 平台规则到期复核 {today.isoformat()}",
                "body": "\n".join(body_lines),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

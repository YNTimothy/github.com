from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
TOPIC_SCRIPT = ROOT / "skills/topic-radar/scripts/topic_radar.py"
RELEASE_SCRIPT = ROOT / "skills/release-gate/scripts/release_gate.py"


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def write_csv(path: Path, headers: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        csv.writer(handle).writerow(headers)


class TopicRadarTests(unittest.TestCase):
    def test_score_respects_hard_filter_and_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            candidates = [
                {
                    "topic_id": "T-HIGH",
                    "title": "高分候选",
                    "event_summary": "摘要",
                    "why_now": "窗口",
                    "audience": "受众",
                    "angle": "角度",
                    "evidence_refs": ["source:1"],
                    "risk_review": {"hard_filter_failures": [], "notes": ""},
                    "dimensions": {
                        "relevance": 5,
                        "momentum": 5,
                        "demand": 5,
                        "evidence": 5,
                        "content_gain": 5,
                        "feasibility": 5,
                        "commercial_potential": 5,
                    },
                    "confidence": 0.9,
                    "lane": "standard",
                    "expiry_at": "2026-12-23T12:00:00+08:00",
                    "deadline": "2026-12-22T22:00:00+08:00",
                    "owner": "主编",
                    "decision": "DROP",
                },
                {
                    "topic_id": "T-RISK",
                    "title": "风险候选",
                    "event_summary": "摘要",
                    "why_now": "窗口",
                    "audience": "受众",
                    "angle": "角度",
                    "evidence_refs": ["source:2"],
                    "risk_review": {
                        "hard_filter_failures": ["unverifiable_critical_fact"],
                        "notes": "",
                    },
                    "dimensions": {
                        "relevance": 5,
                        "momentum": 5,
                        "demand": 5,
                        "evidence": 5,
                        "content_gain": 5,
                        "feasibility": 5,
                        "commercial_potential": 5,
                    },
                    "confidence": 0.9,
                    "lane": "fast",
                    "expiry_at": "2026-12-23T12:00:00+08:00",
                    "deadline": "2026-12-22T22:00:00+08:00",
                    "owner": "主编",
                    "decision": "DROP",
                },
                {
                    "topic_id": "T-EXPIRED",
                    "title": "过期候选",
                    "event_summary": "摘要",
                    "why_now": "窗口",
                    "audience": "受众",
                    "angle": "角度",
                    "evidence_refs": ["source:3"],
                    "risk_review": {"hard_filter_failures": [], "notes": ""},
                    "dimensions": {
                        "relevance": 5,
                        "momentum": 5,
                        "demand": 5,
                        "evidence": 5,
                        "content_gain": 5,
                        "feasibility": 5,
                        "commercial_potential": 5,
                    },
                    "confidence": 0.9,
                    "lane": "standard",
                    "expiry_at": "2026-12-22T12:00:00+08:00",
                    "deadline": "2026-12-22T22:00:00+08:00",
                    "owner": "主编",
                    "decision": "DROP",
                },
            ]
            source = work / "candidates.jsonl"
            output = work / "report"
            write_jsonl(source, candidates)

            result = subprocess.run(
                [
                    sys.executable,
                    str(TOPIC_SCRIPT),
                    "score-candidates",
                    str(source),
                    "--scoring",
                    str(ROOT / "config/scoring.yaml"),
                    "--output-dir",
                    str(output),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [
                json.loads(line)
                for line in (output / "topic_cards.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]
            decisions = {row["topic_id"]: row["decision"] for row in rows}
            self.assertEqual(decisions["T-HIGH"], "PRODUCE")
            self.assertEqual(decisions["T-RISK"], "DROP")
            self.assertEqual(decisions["T-EXPIRED"], "DROP")
            expired = next(row for row in rows if row["topic_id"] == "T-EXPIRED")
            self.assertIn("expired_before_deadline", expired["score"]["blockers"])
            self.assertTrue((output / "radar_report.md").is_file())

    def test_signal_validation_deduplicates(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            signal = {
                "signal_id": "S-1",
                "captured_at": "2026-12-22T10:00:00+08:00",
                "source_id": "official-1",
                "source_url": "https://example.com/a",
                "title": "同一信号",
                "source_tier": "A",
                "metrics": {"views": {"value": 100, "unit": "count"}},
                "capture_context": {"method": "official_api", "logged_in": False},
            }
            source = work / "raw.jsonl"
            output = work / "clean.jsonl"
            write_jsonl(source, [signal, signal])

            result = subprocess.run(
                [
                    sys.executable,
                    str(TOPIC_SCRIPT),
                    "validate-signals",
                    str(source),
                    "--schema",
                    str(ROOT / "schemas/signal.schema.json"),
                    "--output",
                    str(output),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads(result.stdout)
            self.assertEqual(summary["valid"], 2)
            self.assertEqual(summary["unique"], 1)
            self.assertEqual(summary["duplicates_removed"], 1)


class ReleaseGateTests(unittest.TestCase):
    def test_missing_media_verification_stays_on_hold(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            campaign = Path(temp) / "campaign"
            output = campaign / "07_qc"
            campaign.mkdir()
            (campaign / "06_exports").mkdir()
            (campaign / "02_script").mkdir()

            campaign_data = {
                "campaign_id": "TEST_001",
                "name": "测试项目",
                "status": "RELEASE_READY",
                "lane": "standard",
                "account_id": "example-main",
                "objective": {"primary": "验证门禁", "kpi": "无错误发布", "target": None},
                "platforms": ["douyin"],
                "owner": "测试负责人",
                "created_at": "2026-12-22T10:00:00+08:00",
            }
            (campaign / "campaign.yaml").write_text(
                yaml.safe_dump(campaign_data, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            write_csv(
                campaign / "claims.csv",
                ["claim_id", "final_wording", "status", "reviewer"],
            )
            write_csv(campaign / "rights.csv", ["asset_id", "proof_ref", "status"])
            write_csv(
                campaign / "ai-manifest.csv",
                [
                    "record_id",
                    "asset_id",
                    "terms_reviewed",
                    "human_reviewed",
                    "disclosure_status",
                ],
            )
            for number in range(1, 5):
                gate = {
                    "record_id": f"G{number}-test",
                    "campaign_id": "TEST_001",
                    "gate": f"G{number}",
                    "status": "PASS",
                    "owner": "完成人",
                    "approver": "批准人",
                    "recorded_at": "2026-12-22T10:00:00+08:00",
                    "artifact_refs": ["artifact"],
                    "evidence": ["test evidence"],
                }
                (campaign / f"gate-g{number}.yaml").write_text(
                    yaml.safe_dump(gate, allow_unicode=True, sort_keys=False),
                    encoding="utf-8",
                )
            (campaign / "02_script/subtitles.srt").write_text(
                "1\n00:00:00,000 --> 00:00:02,000\n合规字幕\n",
                encoding="utf-8",
            )
            (campaign / "06_exports/master.mp4").write_bytes(b"not-a-real-video")
            spec = {
                "campaign_id": "TEST_001",
                "owner": "发布负责人",
                "release_date": "2026-12-22",
                "media": [
                    {
                        "ref": "06_exports/master.mp4",
                        "width": 1080,
                        "height": 1920,
                        "require_audio": True,
                        "min_duration_seconds": 1,
                    }
                ],
                "subtitles": [
                    {
                        "ref": "02_script/subtitles.srt",
                        "max_lines": 2,
                        "max_line_chars": 18,
                        "max_chars_per_second": 18,
                    }
                ],
            }
            spec_path = campaign / "release-spec.yaml"
            spec_path.write_text(
                yaml.safe_dump(spec, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )

            result = subprocess.run(
                [
                    sys.executable,
                    str(RELEASE_SCRIPT),
                    "--campaign-dir",
                    str(campaign),
                    "--spec",
                    str(spec_path),
                    "--output-dir",
                    str(output),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads(
                (output / "release_gate_result.json").read_text(encoding="utf-8")
            )
            self.assertEqual(report["recommendation"], "HOLD")
            self.assertGreater(report["counts"]["critical"], 0)
            finding_ids = {item["check_id"] for item in report["findings"]}
            self.assertTrue(
                "tool_missing" in finding_ids
                or any(item.startswith("media:") for item in finding_ids)
            )
            draft = yaml.safe_load(
                (output / "release_gate_record_HOLD.yaml").read_text(encoding="utf-8")
            )
            self.assertEqual(draft["status"], "HOLD")


if __name__ == "__main__":
    unittest.main()

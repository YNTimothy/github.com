#!/usr/bin/env python3
"""Audit local release artifacts for the G5 release gate."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker


@dataclass
class Finding:
    severity: str
    check_id: str
    message: str
    evidence: str


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def parse_bool(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def validate_instance(
    instance: dict[str, Any], schema_path: Path, label: str
) -> list[Finding]:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    findings: list[Finding] = []
    for issue in validator.iter_errors(instance):
        location = ".".join(str(part) for part in issue.absolute_path) or "<root>"
        findings.append(
            Finding(
                "CRITICAL",
                "schema",
                f"{label} does not match schema at {location}: {issue.message}",
                schema_path.name,
            )
        )
    return findings


def check_campaign(campaign_dir: Path, repo_root: Path) -> list[Finding]:
    campaign_path = campaign_dir / "campaign.yaml"
    if not campaign_path.is_file():
        return [
            Finding("CRITICAL", "required_file", "campaign.yaml is missing", str(campaign_path))
        ]
    try:
        campaign = yaml.safe_load(campaign_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [
            Finding("CRITICAL", "campaign_yaml", f"campaign.yaml cannot be parsed: {exc}", str(campaign_path))
        ]
    return validate_instance(
        campaign,
        repo_root / "schemas/campaign.schema.json",
        "campaign.yaml",
    )


def check_claims_and_rights(
    campaign_dir: Path, release_date: date
) -> list[Finding]:
    findings: list[Finding] = []
    required_headers = {
        "claims.csv": {"claim_id", "final_wording", "status", "reviewer"},
        "rights.csv": {"asset_id", "proof_ref", "status"},
        "ai-manifest.csv": {
            "record_id",
            "asset_id",
            "terms_reviewed",
            "human_reviewed",
            "disclosure_status",
        },
    }
    for filename, required in required_headers.items():
        path = campaign_dir / filename
        if not path.is_file():
            findings.append(
                Finding("CRITICAL", "required_file", f"{filename} is missing", str(path))
            )
            continue
        try:
            headers, rows = read_csv(path)
        except Exception as exc:  # noqa: BLE001
            findings.append(
                Finding("CRITICAL", "csv_read", f"{filename} cannot be read: {exc}", str(path))
            )
            continue
        missing = sorted(required - set(headers))
        if missing:
            findings.append(
                Finding(
                    "CRITICAL",
                    "csv_headers",
                    f"{filename} is missing columns: {', '.join(missing)}",
                    str(path),
                )
            )
            continue

        if filename == "claims.csv":
            for index, row in enumerate(rows, start=2):
                status = (row.get("status") or "").strip().upper()
                if status not in {"VERIFIED", "APPROVED", "PASS"}:
                    findings.append(
                        Finding(
                            "CRITICAL",
                            "claims_status",
                            f"claim row {index} is not verified: status={status or 'blank'}",
                            row.get("claim_id") or str(path),
                        )
                    )
        elif filename == "rights.csv":
            for index, row in enumerate(rows, start=2):
                status = (row.get("status") or "").strip().upper()
                if status != "VERIFIED":
                    findings.append(
                        Finding(
                            "CRITICAL",
                            "rights_status",
                            f"rights row {index} is not VERIFIED: status={status or 'blank'}",
                            row.get("asset_id") or str(path),
                        )
                    )
                end_date = (row.get("end_date") or "").strip()
                if end_date:
                    try:
                        if date.fromisoformat(end_date) < release_date:
                            findings.append(
                                Finding(
                                    "CRITICAL",
                                    "rights_expired",
                                    f"rights row {index} expired on {end_date}",
                                    row.get("asset_id") or str(path),
                                )
                            )
                    except ValueError:
                        findings.append(
                            Finding(
                                "CRITICAL",
                                "rights_date",
                                f"rights row {index} has invalid end_date={end_date}",
                                row.get("asset_id") or str(path),
                            )
                        )
        else:
            for index, row in enumerate(rows, start=2):
                if not parse_bool(row.get("terms_reviewed")):
                    findings.append(
                        Finding(
                            "CRITICAL",
                            "ai_terms",
                            f"AI row {index} has not had terms reviewed",
                            row.get("record_id") or str(path),
                        )
                    )
                if not parse_bool(row.get("human_reviewed")):
                    findings.append(
                        Finding(
                            "CRITICAL",
                            "ai_review",
                            f"AI row {index} has not been human reviewed",
                            row.get("record_id") or str(path),
                        )
                    )
                disclosure = (row.get("disclosure_status") or "").strip().upper()
                if disclosure not in {"REQUIRED", "NOT_REQUIRED"}:
                    findings.append(
                        Finding(
                            "CRITICAL",
                            "ai_disclosure",
                            f"AI row {index} disclosure is unresolved: {disclosure or 'blank'}",
                            row.get("record_id") or str(path),
                        )
                    )
    return findings


def check_gates(
    campaign_dir: Path, repo_root: Path, required_gates: list[str]
) -> list[Finding]:
    findings: list[Finding] = []
    found: dict[str, dict[str, Any]] = {}
    schema_path = repo_root / "schemas/gate-record.schema.json"
    for path in sorted(campaign_dir.rglob("*.yaml")):
        try:
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - unrelated YAML is skipped
            continue
        if not isinstance(value, dict) or "gate" not in value:
            continue
        schema_findings = validate_instance(
            value, schema_path, str(path.relative_to(campaign_dir))
        )
        findings.extend(schema_findings)
        if not schema_findings:
            found[str(value["gate"])] = {"path": str(path), **value}

    for gate in required_gates:
        record = found.get(gate)
        if not record:
            findings.append(
                Finding("CRITICAL", "prior_gate", f"{gate} record is missing", str(campaign_dir))
            )
            continue
        status = str(record.get("status", "")).upper()
        if status == "PASS":
            continue
        waiver = record.get("waiver")
        if status == "WAIVED" and gate not in {"G1", "G2"} and isinstance(waiver, dict):
            findings.append(
                Finding(
                    "MINOR",
                    "prior_gate_waived",
                    f"{gate} was waived: {waiver.get('reason', 'no reason')}",
                    record["path"],
                )
            )
            continue
        findings.append(
            Finding(
                "CRITICAL",
                "prior_gate",
                f"{gate} is not passed: status={status or 'blank'}",
                record["path"],
            )
        )
    return findings


TIME_LINE = re.compile(
    r"^(?P<start>\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*"
    r"(?P<end>\d{2}:\d{2}:\d{2}[,.]\d{3})"
)
TAG = re.compile(r"<[^>]+>|\{[^}]+\}")


def srt_seconds(value: str) -> float:
    hours, minutes, rest = value.replace(",", ".").split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(rest)


def campaign_relative_path(campaign_dir: Path, reference: str) -> Path:
    root = campaign_dir.resolve()
    path = (root / reference).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(
            f"release artifact path escapes campaign directory: {reference}"
        ) from exc
    return path


def check_subtitle(spec: dict[str, Any], campaign_dir: Path) -> list[Finding]:
    findings: list[Finding] = []
    check_id = f"subtitle:{spec['ref']}"
    try:
        path = campaign_relative_path(campaign_dir, spec["ref"])
    except ValueError as exc:
        return [Finding("CRITICAL", "release_spec_path", str(exc), str(campaign_dir))]
    if not path.is_file():
        return [Finding("CRITICAL", check_id, "subtitle file is missing", str(path))]
    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception as exc:  # noqa: BLE001
        return [Finding("CRITICAL", check_id, f"subtitle must be valid UTF-8: {exc}", str(path))]

    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip())
    previous_end = 0.0
    entry_count = 0
    for block_index, block in enumerate(blocks, start=1):
        lines = block.splitlines()
        time_index = next(
            (index for index, line in enumerate(lines) if "-->" in line), None
        )
        if time_index is None:
            findings.append(
                Finding("CRITICAL", check_id, f"subtitle block {block_index} has no time range", str(path))
            )
            continue
        match = TIME_LINE.match(lines[time_index].strip())
        if not match:
            findings.append(
                Finding("CRITICAL", check_id, f"subtitle block {block_index} has invalid time format", str(path))
            )
            continue
        start = srt_seconds(match.group("start"))
        end = srt_seconds(match.group("end"))
        if end <= start or start < previous_end:
            findings.append(
                Finding("CRITICAL", check_id, f"subtitle block {block_index} overlaps or has non-positive duration", str(path))
            )
        previous_end = end
        subtitle_lines = lines[time_index + 1 :]
        if len(subtitle_lines) > int(spec.get("max_lines", 2)):
            findings.append(
                Finding("CRITICAL", check_id, f"subtitle block {block_index} exceeds max_lines", str(path))
            )
        cleaned = "".join(TAG.sub("", line) for line in subtitle_lines)
        compact = re.sub(r"\s+", "", cleaned)
        if len(compact) > int(spec.get("max_line_chars", 18)) * int(spec.get("max_lines", 2)):
            findings.append(
                Finding("CRITICAL", check_id, f"subtitle block {block_index} exceeds character limit", str(path))
            )
        duration = max(end - start, 0.001)
        cps = len(compact) / duration
        if cps > float(spec.get("max_chars_per_second", 18)):
            findings.append(
                Finding(
                    "CRITICAL",
                    check_id,
                    f"subtitle block {block_index} reading speed {cps:.1f} CPS exceeds limit",
                    str(path),
                )
            )
        entry_count += 1

    if entry_count == 0:
        findings.append(Finding("CRITICAL", check_id, "subtitle file contains no valid entries", str(path)))
    return findings


def run_process(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def check_media(spec: dict[str, Any], campaign_dir: Path) -> list[Finding]:
    findings: list[Finding] = []
    check_id = f"media:{spec['ref']}"
    try:
        path = campaign_relative_path(campaign_dir, spec["ref"])
    except ValueError as exc:
        return [Finding("CRITICAL", "release_spec_path", str(exc), str(campaign_dir))]
    if not path.is_file() or path.stat().st_size == 0:
        return [Finding("CRITICAL", "media_file", "media file is missing or empty", str(path))]

    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return [
            Finding(
                "CRITICAL",
                "tool_missing",
                "ffprobe is unavailable; technical media verification cannot pass",
                "ffprobe",
            )
        ]

    result = run_process(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    if result.returncode != 0:
        return [
            Finding("CRITICAL", check_id, f"ffprobe failed: {result.stderr.strip()}", str(path))
        ]
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    audio = next((item for item in streams if item.get("codec_type") == "audio"), None)

    if not video:
        findings.append(Finding("CRITICAL", check_id, "no video stream found", str(path)))
    else:
        if spec.get("width") and int(video.get("width", 0)) != int(spec["width"]):
            findings.append(
                Finding("CRITICAL", check_id, f"width {video.get('width')} != {spec['width']}", str(path))
            )
        if spec.get("height") and int(video.get("height", 0)) != int(spec["height"]):
            findings.append(
                Finding("CRITICAL", check_id, f"height {video.get('height')} != {spec['height']}", str(path))
            )
        if spec.get("video_codec") and video.get("codec_name") != spec["video_codec"]:
            findings.append(
                Finding(
                    "CRITICAL",
                    check_id,
                    f"video codec {video.get('codec_name')} != {spec['video_codec']}",
                    str(path),
                )
            )
    if spec.get("require_audio", True) and not audio:
        findings.append(Finding("CRITICAL", check_id, "audio stream is required but missing", str(path)))

    duration_value = data.get("format", {}).get("duration")
    duration = float(duration_value) if duration_value is not None else 0.0
    if spec.get("min_duration_seconds") is not None and duration < float(spec["min_duration_seconds"]):
        findings.append(
            Finding("CRITICAL", check_id, f"duration {duration:.3f}s is below minimum", str(path))
        )
    if spec.get("max_duration_seconds") is not None and duration > float(spec["max_duration_seconds"]):
        findings.append(
            Finding("CRITICAL", check_id, f"duration {duration:.3f}s exceeds maximum", str(path))
        )

    target = spec.get("loudness_lufs_target")
    if target is not None:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            findings.append(
                Finding("CRITICAL", "tool_missing", "ffmpeg is unavailable for loudness verification", "ffmpeg")
            )
        else:
            loudness = run_process(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-nostats",
                    "-i",
                    str(path),
                    "-filter_complex",
                    "ebur128=peak=true",
                    "-f",
                    "null",
                    "-",
                ]
            )
            matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", loudness.stderr)
            if loudness.returncode != 0 or not matches:
                findings.append(
                    Finding("CRITICAL", check_id, "ffmpeg could not measure integrated loudness", str(path))
                )
            else:
                measured = float(matches[-1])
                tolerance = float(spec.get("loudness_tolerance_lu", 1.0))
                if abs(measured - float(target)) > tolerance:
                    findings.append(
                        Finding(
                            "CRITICAL",
                            check_id,
                            f"integrated loudness {measured:.1f} LUFS is outside {target} ± {tolerance}",
                            str(path),
                        )
                    )
    return findings


def write_report(
    output_dir: Path,
    spec: dict[str, Any],
    findings: list[Finding],
    artifacts: list[dict[str, Any]],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    critical = sum(1 for item in findings if item.severity == "CRITICAL")
    major = sum(1 for item in findings if item.severity == "MAJOR")
    minor = sum(1 for item in findings if item.severity == "MINOR")
    recommendation = "HOLD" if critical or major else "PASS_RECOMMENDED"
    result = {
        "campaign_id": spec.get("campaign_id"),
        "recommendation": recommendation,
        "counts": {"critical": critical, "major": major, "minor": minor},
        "findings": [asdict(item) for item in findings],
        "artifacts": artifacts,
        "generated_at": datetime.now().astimezone().isoformat(),
    }
    (output_dir / "release_gate_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        f"# Release Gate 报告：{spec.get('campaign_id', '未命名项目')}",
        "",
        f"- 建议：`{recommendation}`",
        f"- CRITICAL：{critical}",
        f"- MAJOR：{major}",
        f"- MINOR：{minor}",
        "",
        "> 脚本结果不代替事实、权利、品牌、平台规则和发布授权的人工终审。",
        "",
        "## 检查结果",
        "",
        "| 级别 | 检查 | 结论 | 证据 |",
        "|---|---|---|---|",
    ]
    if findings:
        for item in findings:
            lines.append(
                f"| {item.severity} | {item.check_id} | {item.message} | `{item.evidence}` |"
            )
    else:
        lines.append("| PASS | automated_checks | 自动检查未发现阻塞项 | release_gate_result.json |")
    lines.extend(
        [
            "",
            "## 文件指纹",
            "",
            "| 路径 | 大小 | SHA-256 |",
            "|---|---:|---|",
        ]
    )
    for artifact in artifacts:
        lines.append(
            f"| `{artifact['path']}` | {artifact['size_bytes']} | `{artifact['sha256']}` |"
        )
    lines.extend(
        [
            "",
            "## 人工终审",
            "",
            "- [ ] 关键事实、措辞和限制条件已确认",
            "- [ ] 权利、肖像、音乐、字体、AI 和披露已确认",
            "- [ ] 各平台版本和当时有效的官方规则已确认",
            "- [ ] 实际观感、声音、安全区和品牌意义已确认",
            "- [ ] 发布账号、时间和公开发布已获得明确授权",
            "- [ ] 发布批准人已将 G5 记录改为 PASS",
            "",
        ]
    )
    (output_dir / "release_gate_report.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )

    record = {
        "record_id": f"G5-{spec.get('campaign_id', 'UNKNOWN')}-HOLD",
        "campaign_id": spec.get("campaign_id"),
        "gate": "G5",
        "status": "HOLD",
        "owner": spec.get("owner", "待填写"),
        "approver": None,
        "recorded_at": datetime.now().astimezone().isoformat(),
        "artifact_refs": [item["path"] for item in artifacts] or ["release_gate_result.json"],
        "artifact_versions": {item["path"]: item["sha256"] for item in artifacts},
        "evidence": [
            f"CRITICAL={critical}, MAJOR={major}, MINOR={minor}",
            "release_gate_result.json",
            "release_gate_report.md",
        ],
        "open_items": [f"{item.severity}: {item.message}" for item in findings],
        "waiver": None,
        "next_action": "Resolve blockers and obtain named human approval before changing status to PASS.",
        "deadline": None,
    }
    (output_dir / "release_gate_record_HOLD.yaml").write_text(
        yaml.safe_dump(record, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign-dir", required=True)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--release-date", help="ISO date used for rights expiry checks")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[3]
    campaign_dir = Path(args.campaign_dir).resolve()
    spec_path = Path(args.spec).resolve()
    output_dir = Path(args.output_dir).resolve()
    findings: list[Finding] = []
    artifacts: list[dict[str, Any]] = []

    if not spec_path.is_file():
        print(f"ERROR: release spec not found: {spec_path}", file=sys.stderr)
        return 2
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8")) or {}
    if not spec.get("campaign_id"):
        findings.append(Finding("CRITICAL", "release_spec", "campaign_id is required", str(spec_path)))
    if not spec.get("media"):
        findings.append(Finding("CRITICAL", "release_spec", "at least one final media entry is required", str(spec_path)))

    release_date = (
        date.fromisoformat(args.release_date)
        if args.release_date
        else date.today()
    )
    findings.extend(check_campaign(campaign_dir, repo_root))
    findings.extend(check_claims_and_rights(campaign_dir, release_date))
    findings.extend(
        check_gates(
            campaign_dir,
            repo_root,
            list(spec.get("required_prior_gates", ["G1", "G2", "G3", "G4"])),
        )
    )

    for subtitle in spec.get("subtitles", []):
        findings.extend(check_subtitle(subtitle, campaign_dir))
        try:
            subtitle_path = campaign_relative_path(campaign_dir, subtitle["ref"])
        except ValueError:
            continue
        if subtitle_path.is_file():
            artifacts.append(
                {
                    "path": str(subtitle_path.relative_to(campaign_dir)),
                    "size_bytes": subtitle_path.stat().st_size,
                    "sha256": digest(subtitle_path),
                }
            )

    for media in spec.get("media", []):
        findings.extend(check_media(media, campaign_dir))
        try:
            media_path = campaign_relative_path(campaign_dir, media["ref"])
        except ValueError:
            continue
        if media_path.is_file():
            artifacts.append(
                {
                    "path": str(media_path.relative_to(campaign_dir)),
                    "size_bytes": media_path.stat().st_size,
                    "sha256": digest(media_path),
                }
            )

    write_report(output_dir, spec, findings, artifacts)
    critical_count = sum(1 for item in findings if item.severity == "CRITICAL")
    print(
        json.dumps(
            {
                "recommendation": "HOLD" if critical_count else "PASS_RECOMMENDED",
                "critical": critical_count,
                "output_dir": str(output_dir),
            },
            ensure_ascii=False,
        )
    )
    return 1 if critical_count else 0


if __name__ == "__main__":
    raise SystemExit(main())

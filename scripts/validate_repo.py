#!/usr/bin/env python3
"""Validate the short-video marketing SOP repository."""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

import yaml
from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
ERRORS: list[str] = []

REQUIRED_FILES = [
    "README.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "短视频宣发SOP_v2.0.md",
    "config/accounts.example.yaml",
    "config/editorial-mix.yaml",
    "config/scoring.yaml",
    "config/tooling.yaml",
    "config/data-governance.yaml",
    "config/platform-rules.example.yaml",
    "radar/sources.yaml",
    "radar/topic-ontology.yaml",
    "docs/incident-runbook.md",
    "templates/campaign.yaml",
    "templates/gate-record.yaml",
    "templates/storyboard.csv",
    "skills/topic-radar/SKILL.md",
    "skills/topic-radar/agents/openai.yaml",
    "skills/topic-radar/scripts/topic_radar.py",
    "skills/release-gate/SKILL.md",
    "skills/release-gate/agents/openai.yaml",
    "skills/release-gate/scripts/release_gate.py",
    "tests/test_skills.py",
    "scripts/check_platform_reviews.py",
    ".github/workflows/validate.yml",
    ".github/workflows/platform-review.yml",
]

MEDIA_SUFFIXES = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".mp3",
    ".wav",
    ".m4a",
    ".flac",
    ".aac",
    ".psd",
    ".aep",
    ".prproj",
    ".drp",
}


def error(message: str) -> None:
    ERRORS.append(message)


def load_yaml(path: Path):
    try:
        with path.open("r", encoding="utf-8") as handle:
            return yaml.safe_load(handle)
    except Exception as exc:  # noqa: BLE001 - report any parser failure
        error(f"{path.relative_to(ROOT)}: YAML parse error: {exc}")
        return None


def validate_required_files() -> None:
    for relative in REQUIRED_FILES:
        path = ROOT / relative
        if not path.is_file():
            error(f"Required file missing: {relative}")


def validate_schemas() -> None:
    schema_dir = ROOT / "schemas"
    schema_files = sorted(schema_dir.glob("*.json"))
    if not schema_files:
        error("No JSON schemas found")
        return

    for path in schema_files:
        try:
            schema = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            error(f"{path.relative_to(ROOT)}: JSON parse error: {exc}")
            continue
        try:
            Draft202012Validator.check_schema(schema)
        except Exception as exc:  # noqa: BLE001
            error(f"{path.relative_to(ROOT)}: invalid JSON Schema: {exc}")

    template_pairs = [
        ("templates/campaign.yaml", "schemas/campaign.schema.json"),
        ("templates/gate-record.yaml", "schemas/gate-record.schema.json"),
    ]
    for instance_ref, schema_ref in template_pairs:
        instance = load_yaml(ROOT / instance_ref)
        if instance is None:
            continue
        schema = json.loads((ROOT / schema_ref).read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        for issue in validator.iter_errors(instance):
            location = ".".join(str(part) for part in issue.absolute_path) or "<root>"
            error(
                f"{instance_ref}: schema mismatch at {location}: "
                f"{issue.message}"
            )


def validate_yaml_files() -> None:
    for directory in [
        ROOT / "config",
        ROOT / "radar",
        ROOT / "templates",
        ROOT / ".github",
    ]:
        for path in sorted(directory.rglob("*.yml")) + sorted(
            directory.rglob("*.yaml")
        ):
            data = load_yaml(path)
            if data is not None and not isinstance(data, (dict, list)):
                error(f"{path.relative_to(ROOT)}: YAML root must be a mapping or list")


def validate_config_rules() -> None:
    scoring_path = ROOT / "config/scoring.yaml"
    scoring = load_yaml(scoring_path)
    if isinstance(scoring, dict):
        dimensions = scoring.get("dimensions", [])
        weights = [item.get("weight") for item in dimensions if isinstance(item, dict)]
        if not dimensions or not all(isinstance(weight, (int, float)) for weight in weights):
            error("config/scoring.yaml: every scoring dimension needs numeric weight")
        elif abs(sum(weights) - 100) > 1e-9:
            error(
                "config/scoring.yaml: scoring dimension weights must sum to 100; "
                f"found {sum(weights)}"
            )

    mix_path = ROOT / "config/editorial-mix.yaml"
    mix = load_yaml(mix_path)
    if isinstance(mix, dict):
        allocation = mix.get("defaults", {}).get("allocation_percent", {})
        if not allocation or not all(
            isinstance(value, (int, float)) for value in allocation.values()
        ):
            error("config/editorial-mix.yaml: allocation_percent needs numeric values")
        elif abs(sum(allocation.values()) - 100) > 1e-9:
            error(
                "config/editorial-mix.yaml: allocation percentages must sum to 100; "
                f"found {sum(allocation.values())}"
            )

    sources_path = ROOT / "radar/sources.yaml"
    sources = load_yaml(sources_path)
    if isinstance(sources, dict) and not isinstance(sources.get("sources"), list):
        error("radar/sources.yaml: sources must be a list")


def validate_csv_templates() -> None:
    for path in sorted((ROOT / "templates").glob("*.csv")):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        if not rows or not rows[0]:
            error(f"{path.relative_to(ROOT)}: CSV needs a header row")
            continue
        width = len(rows[0])
        if len(set(rows[0])) != width:
            error(f"{path.relative_to(ROOT)}: duplicate or empty CSV headers")
        for line_number, row in enumerate(rows[1:], start=2):
            if any(cell.strip() for cell in row) and len(row) != width:
                error(
                    f"{path.relative_to(ROOT)}:{line_number}: "
                    f"expected {width} columns, found {len(row)}"
                )


def validate_markdown_links() -> None:
    link_pattern = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
    for path in sorted(ROOT.rglob("*.md")):
        if ".git" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        in_fence = False
        for line_number, line in enumerate(text.splitlines(), start=1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for match in link_pattern.finditer(line):
                raw_target = match.group(1).strip().strip("<>")
                target = raw_target.split(maxsplit=1)[0]
                if not target or target.startswith("#"):
                    continue
                parsed = urlparse(target)
                if parsed.scheme or target.startswith("mailto:"):
                    continue
                file_target = unquote(target.split("#", 1)[0])
                resolved = (path.parent / file_target).resolve()
                try:
                    resolved.relative_to(ROOT.resolve())
                except ValueError:
                    error(
                        f"{path.relative_to(ROOT)}:{line_number}: "
                        f"local link escapes repository: {target}"
                    )
                    continue
                if not resolved.exists():
                    error(
                        f"{path.relative_to(ROOT)}:{line_number}: "
                        f"local link target does not exist: {target}"
                    )


def validate_repository_hygiene() -> None:
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        relative = path.relative_to(ROOT)
        if path.suffix.lower() in MEDIA_SUFFIXES:
            error(f"Large media file must not be stored in Git: {relative}")
        if path.name in {".env", "cookies.txt", "credentials.json"}:
            error(f"Sensitive file must not be stored in Git: {relative}")

    sop_path = ROOT / "短视频宣发SOP_v2.0.md"
    changelog_path = ROOT / "CHANGELOG.md"
    unversioned_sop = ROOT / "短视频宣发SOP.md"
    if unversioned_sop.exists():
        error(
            "Unversioned SOP copy is forbidden: use "
            "短视频宣发SOP_v<major.minor>.md instead"
        )
    if sop_path.is_file() and changelog_path.is_file():
        sop_text = sop_path.read_text(encoding="utf-8")
        changelog_text = changelog_path.read_text(encoding="utf-8")
        match = re.search(r"^\|\s*文档版本\s*\|\s*v([^（| ]+)", sop_text, re.MULTILINE)
        if not match:
            error("短视频宣发SOP_v2.0.md: unable to read document version")
        elif f"## v{match.group(1)}" not in changelog_text:
            error(
                "CHANGELOG.md: missing heading for current SOP version "
                f"v{match.group(1)}"
            )


def main() -> int:
    validate_required_files()
    validate_schemas()
    validate_yaml_files()
    validate_config_rules()
    validate_csv_templates()
    validate_markdown_links()
    validate_repository_hygiene()

    if ERRORS:
        print(f"Validation failed with {len(ERRORS)} error(s):", file=sys.stderr)
        for item in ERRORS:
            print(f" - {item}", file=sys.stderr)
        return 1

    print("Validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

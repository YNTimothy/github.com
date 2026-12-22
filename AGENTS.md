# Repository instructions for Codex

## Objective

Maintain this repository as the single source of truth for the short-video marketing workflow.

## Required workflow

1. Read [短视频宣发SOP_v2.0.md](./短视频宣发SOP_v2.0.md) and [CONTRIBUTING.md](./CONTRIBUTING.md) before structural changes.
2. Keep long-lived rules in the SOP, reusable information in `config/`, executable forms in `templates/` and `schemas/`, and acceptance checks in `checklists/`.
3. Do not split the role and tool responsibility into separate duplicate tables. The main matrix is in SOP section 2; machine-readable role boundaries remain in `config/tooling.yaml`.
4. Do not commit media files, Jianying project files, passwords, cookies, tokens, private keys, customer secrets, or unrestricted personal data.
5. Preserve the existing v1.1 baseline tag and released history. Use focused commits and PR-compatible changes.
6. Run `python scripts/validate_repo.py` after changes. Fix validation failures before considering work complete.
7. Use relative links for files inside this repository and keep all local Markdown link targets valid.
8. When changing scoring, editorial mix, roles, gates, or data-governance rules, state the reason, expected impact, and verification method.
9. Do not claim that GUI automation, GitHub, or a Skill can bypass source verification, rights checks, or explicit publication authority.
10. Name the active SOP with its version, such as `短视频宣发SOP_v2.0.md`. Do not keep an unversioned copy in the repository or workspace root.

## Change boundaries

- Documentation and configuration changes may be prepared directly in the workspace.
- Do not create a GitHub release or tag without an explicit user request.
- Do not enable public publishing, alter repository visibility, or change account permissions automatically.
- Treat `GitHub配置.txt`, `.venv/`, secrets, and local operational data as non-versioned local files.

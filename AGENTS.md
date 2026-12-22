# Repository Agent Instructions

This repository distributes a portable, vendor-neutral Agent Skill (`skills/multi-model-debate/`) for structured, anti-false-consensus cross-vendor multi-model debates.

## Structure

- `skills/multi-model-debate/SKILL.md`: Main skill specification (keep concise; place deep guidance in `references/`).
- `skills/multi-model-debate/references/`: Governance rubric, cross-vendor orchestration & troubleshooting guide, sanitized self-audit case study, and living evolution template.
- `skills/multi-model-debate/resources/`: Reusable turn templates, half-page decision brief templates, reviewer `AGENTS.md` snippet, and example MCP configuration.
- `skills/multi-model-debate/scripts/debate_guard.py`: Zero-dependency Python 3.10+ preflight and sealed-thread validator.
- `scripts/privacy_audit.py`: Privacy, secret, and repository-hygiene scanner.
- `tests/test_scripts.py`: Automated verification suite.
- `install.ps1` / `install.sh`: Cross-platform skill installers.

## Contributor Hygiene

1. **Privacy first**: Never commit personal paths, usernames, email addresses, private project titles, API keys, raw private debate transcripts, or unreleased/internal model codenames. Run `python scripts/privacy_audit.py` before every commit.
2. **Verify scripts before committing**: Run `python -m unittest discover -s tests -v` (and static checks such as `ruff` / `ty` if available) after editing any script.
3. **Vendor-neutral conventions**: Keep instructions vendor-neutral using standard `AGENTS.md`, `SKILL.md`, and standard MCP configurations.
4. **Licensing**: This project is licensed under **MITNC-1.0** (`LICENSE`), not standard OSI MIT. Preserve `LICENSE` notices and never add bare `"MIT"` SPDX fields in package manifests.

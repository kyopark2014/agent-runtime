#!/usr/bin/env python3
"""Refresh vendored ``engine/`` from last30days skill scripts.

Usage:
  cd runtime_mcp/iam_auth/last30days && python sync_engine.py
  python sync_engine.py /path/to/skills/last30days/scripts
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ENGINE_DIR = PACKAGE_DIR / "engine"

# …/agent-runtime/runtime_mcp/iam_auth/last30days → …/src (parents[3])
SRC_ROOT = PACKAGE_DIR.parents[3]
# Prefer agent-skills (canonical); fall back to agentic-work copy.
_CANDIDATES = (
    SRC_ROOT / "agent-skills" / "application" / "skills" / "last30days" / "scripts",
    SRC_ROOT
    / "agentic-work"
    / "runtime_agent"
    / "langgraph"
    / "skills"
    / "last30days"
    / "scripts",
)


def _default_src() -> Path:
    for candidate in _CANDIDATES:
        if (candidate / "last30days.py").is_file():
            return candidate
    return _CANDIDATES[0]


def main() -> int:
    src = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else _default_src()
    if not (src / "last30days.py").is_file():
        print(f"Error: last30days.py not found under {src}", file=sys.stderr)
        return 1

    marker = ENGINE_DIR / ".deploy_marker"
    marker_text = marker.read_text(encoding="utf-8") if marker.is_file() else None
    if ENGINE_DIR.exists():
        shutil.rmtree(ENGINE_DIR)
    ENGINE_DIR.mkdir(parents=True)

    def _ignore(directory: str, names: list[str]) -> set[str]:
        ignored = set()
        for name in names:
            if name == "__pycache__" or name.endswith(".pyc") or name == ".DS_Store":
                ignored.add(name)
        return ignored

    shutil.copytree(src, ENGINE_DIR, dirs_exist_ok=True, ignore=_ignore)
    # Engine badge reads SKILL.md from an ancestor of engine/lib/render.py.
    # scripts/ does not include it, so copy the skill manifest beside the engine.
    skill_md = src.parent / "SKILL.md"
    if skill_md.is_file():
        shutil.copy2(skill_md, ENGINE_DIR / "SKILL.md")
        print(f"✓ Copied {skill_md} → {ENGINE_DIR / 'SKILL.md'}")
    else:
        print(f"Warning: SKILL.md not found at {skill_md}", file=sys.stderr)
    if marker_text is not None:
        (ENGINE_DIR / ".deploy_marker").write_text(marker_text, encoding="utf-8")
    print(f"✓ Synced engine from {src} → {ENGINE_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

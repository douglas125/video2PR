#!/usr/bin/env python3
"""Render skill/SKILL.md (canonical template) into the three per-platform copies.

Usage:
  python scripts/sync_skill.py            # write the three copies
  python scripts/sync_skill.py --check    # exit 1 if any copy is out of sync
"""

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = REPO_ROOT / "skill" / "SKILL.md"

SHARED_DESCRIPTION = (
    "description: >-\n"
    "  Use when asked to process a meeting recording for the current repository.\n"
    "  Takes a meeting video path and produces a timestamped transcript, meeting\n"
    "  summary, and repository-grounded implementation plan."
)

CLAUDE_FRONTMATTER = f"""---
name: video2pr
{SHARED_DESCRIPTION}
argument-hint: '[video-path]'
---"""


def _generic_frontmatter(argument_hint: str = "") -> str:
    return f"""---
name: video2pr
{SHARED_DESCRIPTION}
license: MIT
compatibility: "Requires conda, ffmpeg, and a Python version compatible with the installed inference packages. Install with: conda env create -f environment.yml"
metadata:
  author: douglas125
  version: "1.0"
{argument_hint}---"""


CLAUDE_CODE_APPROVAL = (
    "For explicitly selected code work, use native review when available and "
    "permitted. Use `EnterPlanMode` if needed, then `ExitPlanMode` to present the "
    "selected implementation for approval. Wait for native approval before editing. "
    "An approval here applies only to the selected code."
)
GENERIC_CODE_APPROVAL = "Follow the host's active mode and approval requirements before editing."


class Platform(NamedTuple):
    out_path: Path
    tokens: dict


PLATFORMS: dict[str, Platform] = {
    "claude": Platform(
        out_path=REPO_ROOT / ".claude" / "skills" / "video2pr" / "SKILL.md",
        tokens={"CODE_APPROVAL": CLAUDE_CODE_APPROVAL, "FRONTMATTER": CLAUDE_FRONTMATTER},
    ),
    "codex": Platform(
        out_path=REPO_ROOT / ".agents" / "skills" / "video2pr" / "SKILL.md",
        tokens={
            "CODE_APPROVAL": GENERIC_CODE_APPROVAL,
            "FRONTMATTER": _generic_frontmatter(),
        },
    ),
    "copilot": Platform(
        out_path=REPO_ROOT / ".github" / "skills" / "video2pr" / "SKILL.md",
        tokens={
            "CODE_APPROVAL": GENERIC_CODE_APPROVAL,
            "FRONTMATTER": _generic_frontmatter("argument-hint: '[video-path]'\n"),
        },
    ),
}


def render(template: str, tokens: dict) -> str:
    """Substitute {{TOKEN}} placeholders in the template."""
    out = template
    for key, value in tokens.items():
        out = out.replace("{{" + key + "}}", value)
    if "{{" in out:
        unresolved = [line for line in out.splitlines() if "{{" in line][:3]
        raise ValueError(f"Unresolved placeholders after rendering: {unresolved}")
    return out


def render_all() -> dict[str, str]:
    """Render the template for every platform. Returns name → rendered text."""
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    return {name: render(template, plat.tokens) for name, plat in PLATFORMS.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit 1 if generated files differ from on-disk copies",
    )
    args = parser.parse_args()

    rendered = render_all()
    drift = []

    for name, plat in PLATFORMS.items():
        new_text = rendered[name]

        if args.check:
            current = plat.out_path.read_text(encoding="utf-8") if plat.out_path.exists() else ""
            if current != new_text:
                drift.append(plat.out_path.relative_to(REPO_ROOT))
        else:
            plat.out_path.parent.mkdir(parents=True, exist_ok=True)
            plat.out_path.write_text(new_text, encoding="utf-8")
            print(f"  wrote {plat.out_path.relative_to(REPO_ROOT)}")

    if args.check:
        if drift:
            print("Out of sync (run `python scripts/sync_skill.py`):", file=sys.stderr)
            for p in drift:
                print(f"  {p}", file=sys.stderr)
            sys.exit(1)
        print("All SKILL.md copies are in sync with skill/SKILL.md.")


if __name__ == "__main__":
    main()

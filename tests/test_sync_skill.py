"""Tests for scripts/sync_skill.py."""

import sys

import pytest
from conftest import import_script

sync_skill = import_script("sync_skill.py")


@pytest.fixture(scope="module")
def rendered():
    return sync_skill.render_all()


def test_render_substitutes_all_tokens():
    template = "{{FRONTMATTER}}\n\n{{CODE_APPROVAL}}"
    out = sync_skill.render(
        template,
        {"FRONTMATTER": "---\nname: x\n---", "CODE_APPROVAL": "Review selected code."},
    )
    assert out == "---\nname: x\n---\n\nReview selected code."


def test_render_raises_on_unresolved_token():
    with pytest.raises(ValueError, match="Unresolved placeholders"):
        sync_skill.render("{{MISSING}}", {})


def test_native_approval_is_claude_code_only(rendered):
    for platform, content in rendered.items():
        local, optional = content.split("## Optional code track", 1)
        code, issues = optional.split("## Optional GitHub Issues track", 1)
        for tool in ("EnterPlanMode", "ExitPlanMode"):
            assert tool not in local + issues
            assert (tool in code) == (platform == "claude")


def test_check_mode_passes_when_in_sync(monkeypatch, capsys):
    """The committed copies should match the rendered template."""
    monkeypatch.setattr(sys, "argv", ["sync_skill.py", "--check"])
    sync_skill.main()
    assert "in sync" in capsys.readouterr().out


def test_frontmatter_identifies_inputs_without_granting_tools(rendered):
    for platform, content in rendered.items():
        frontmatter = content.split("---\n", 2)[1]
        assert "name: video2pr" in frontmatter
        assert "meeting video path" in frontmatter
        assert "allowed-tools:" not in frontmatter
        assert ("argument-hint:" in frontmatter) == (platform != "codex")


def test_workflow_preserves_provenance_and_tracking(rendered):
    for content in rendered.values():
        local, optional = content.split("## Optional code track", 1)
        _, issues = optional.split("## Optional GitHub Issues track", 1)
        assert "summary.md" in local and "issues_plan.md" not in local
        assert not any(command in local for command in ("gh issue ", "gh api ", "gh auth "))
        assert "source.json" in local and "external_transcript.json" in local
        assert local.index("### Run Whisper when needed") < local.index("scripts/check_gpu.py")
        assert issues.index("issues_plan.md") < issues.index("gh issue create")
        assert "--paginate --slurp" in issues and "--body-file" in issues
        assert "v2-<recording-digest>" in issues and "**Issue** column" in issues


def test_environment_does_not_pin_versions():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    for line in (root / "environment.yml").read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("-"):
            assert not any(operator in line for operator in ("=", ">", "<", "~"))

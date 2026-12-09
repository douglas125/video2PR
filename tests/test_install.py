"""Tests for install_video2pr.py."""

import json
import re
import sys

import pytest
from conftest import import_script

install = import_script("./install_video2pr.py")


# ── Pure functions ──────────────────────────────────────────────────


def test_rewrite_paths_scripts():
    result = install.rewrite_paths("python scripts/check_deps.py", ".claude/skills/video2pr")
    assert result == "python .claude/skills/video2pr/scripts/check_deps.py"


def test_rewrite_paths_environment():
    result = install.rewrite_paths("conda env create -f environment.yml", ".claude/skills/video2pr")
    assert result == "conda env create -f .claude/skills/video2pr/environment.yml"


def test_rewrite_paths_no_match():
    text = "nothing to rewrite here"
    assert install.rewrite_paths(text, ".claude/skills/video2pr") == text


def test_rewrite_paths_codex():
    result = install.rewrite_paths(
        "python scripts/check_deps.py\nconda env create -f environment.yml",
        ".agents/skills/video2pr",
    )
    assert "python .agents/skills/video2pr/scripts/check_deps.py" in result
    assert "conda env create -f .agents/skills/video2pr/environment.yml" in result


def test_rewrite_paths_copilot():
    result = install.rewrite_paths(
        "python scripts/check_deps.py\nconda env create -f environment.yml",
        ".github/skills/video2pr",
    )
    assert "python .github/skills/video2pr/scripts/check_deps.py" in result
    assert "conda env create -f .github/skills/video2pr/environment.yml" in result


# ── Source validation ───────────────────────────────────────────────


def test_check_source_files_all_present(fake_repo, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    assert install.check_source_files() == []


def test_check_source_files_missing_script(tmp_path, monkeypatch):
    # Use an isolated repo to avoid mutating the session-scoped fake_repo
    from conftest import SCRIPT_NAMES, SKILL_MD_CONTENT

    root = tmp_path / "repo"
    scripts_dir = root / "scripts"
    scripts_dir.mkdir(parents=True)
    for name in SCRIPT_NAMES:
        if name != "check_deps.py":
            (scripts_dir / name).write_text("# stub\n")
    (root / "environment.yml").write_text("name: video2pr\n")
    for skill_path in [
        ".claude/skills/video2pr",
        ".agents/skills/video2pr",
        ".github/skills/video2pr",
    ]:
        d = root / skill_path
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(SKILL_MD_CONTENT)

    monkeypatch.setattr(install, "REPO_ROOT", root)
    errors = install.check_source_files()
    assert any("check_deps.py" in e for e in errors)


# ── Conflict detection ──────────────────────────────────────────────


def test_get_conflicts_empty_target(target_dir):
    assert install.get_conflicts(target_dir, ["claude-code"]) == []


def test_get_conflicts_existing_dir(target_dir):
    (target_dir / ".claude" / "skills" / "video2pr").mkdir(parents=True)
    conflicts = install.get_conflicts(target_dir, ["claude-code"])
    assert len(conflicts) == 1
    assert "video2pr" in conflicts[0]


# ── Single assistant install ────────────────────────────────────────


def test_install_claude_code(fake_repo, target_dir, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    installed = install.install_assistant(target_dir, "claude-code", dry_run=False)

    skill_dir = target_dir / ".claude" / "skills" / "video2pr"
    # 9 scripts + env + SKILL.md + config
    assert len(installed) == len(install.SCRIPT_NAMES) + 3
    assert (skill_dir / "scripts" / "transcribe.py").exists()
    assert (skill_dir / "environment.yml").exists()

    # SKILL.md should be rewritten
    skill_md = (skill_dir / "SKILL.md").read_text()
    assert ".claude/skills/video2pr/scripts/" in skill_md
    assert ".claude/skills/video2pr/environment.yml" in skill_md

    # Config JSON
    config_path = skill_dir / ".video2pr_install.json"
    assert config_path.exists()
    config = json.loads(config_path.read_text())
    assert config["repo"] == "douglas125/video2PR"
    assert config["skill_dir"] == ".claude/skills/video2pr"


def test_install_codex_has_openai_yaml(fake_repo, target_dir, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    install.install_assistant(target_dir, "codex", dry_run=False)
    skill_dir = target_dir / ".agents" / "skills" / "video2pr"
    assert (skill_dir / "agents" / "openai.yaml").exists()
    skill_md = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert ".agents/skills/video2pr/scripts/" in skill_md
    assert ".agents/skills/video2pr/environment.yml" in skill_md


def test_install_copilot_has_agent_md(fake_repo, target_dir, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    install.install_assistant(target_dir, "copilot", dry_run=False)
    skill_dir = target_dir / ".github" / "skills" / "video2pr"
    assert (target_dir / ".github" / "agents" / "video2pr.agent.md").exists()
    skill_md = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert ".github/skills/video2pr/scripts/" in skill_md
    assert ".github/skills/video2pr/environment.yml" in skill_md


def test_install_preserves_utf8_skill_text(fake_repo, target_dir, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    skill_src = fake_repo / ".agents" / "skills" / "video2pr" / "SKILL.md"
    skill_src.write_text(
        "---\nname: video2pr\n---\n\nPortuguês: negócio e migração.\n",
        encoding="utf-8",
    )

    install.install_assistant(target_dir, "codex", dry_run=False)

    installed = (target_dir / ".agents" / "skills" / "video2pr" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "Português: negócio e migração." in installed


# ── Dry run ─────────────────────────────────────────────────────────


def test_dry_run_creates_no_files(fake_repo, target_dir, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    install.install_assistant(target_dir, "claude-code", dry_run=True)
    # target_dir should still be empty (no child dirs)
    assert list(target_dir.iterdir()) == []


# ── CLI integration ─────────────────────────────────────────────────


def test_main_nonexistent_target(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["install_video2pr.py", "/no/such/path"])
    with pytest.raises(SystemExit, match="1"):
        install.main()


def test_main_conflict_without_force(fake_repo, target_dir, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    (target_dir / ".claude" / "skills" / "video2pr").mkdir(parents=True)
    monkeypatch.setattr(sys, "argv", ["install_video2pr.py", str(target_dir)])
    with pytest.raises(SystemExit, match="1"):
        install.main()


def test_main_force_overwrites(fake_repo, target_dir, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    # Pre-create a stale file
    skill_dir = target_dir / ".claude" / "skills" / "video2pr"
    skill_dir.mkdir(parents=True)
    (skill_dir / "stale.txt").write_text("old")

    monkeypatch.setattr(
        sys,
        "argv",
        ["install_video2pr.py", str(target_dir), "--force"],
    )
    install.main()

    # Stale file should be gone, fresh install present
    assert not (skill_dir / "stale.txt").exists()
    assert (skill_dir / "SKILL.md").exists()


def test_main_all_three_assistants(fake_repo, target_dir, monkeypatch, capsys):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    monkeypatch.setattr(
        sys,
        "argv",
        ["install_video2pr.py", str(target_dir)],
    )
    install.main()

    assert (target_dir / ".claude" / "skills" / "video2pr" / "SKILL.md").exists()
    assert (target_dir / ".agents" / "skills" / "video2pr" / "SKILL.md").exists()
    assert (target_dir / ".github" / "skills" / "video2pr" / "SKILL.md").exists()
    assert (target_dir / ".github" / "agents" / "video2pr.agent.md").exists()
    output = capsys.readouterr().out
    assert "Claude Code: /video2pr " in output
    assert "Codex CLI: $video2pr " in output
    assert "GitHub Copilot CLI: Use /video2pr " in output


def test_root_agent_conflict(target_dir):
    agent = target_dir / ".github/agents/video2pr.agent.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("custom")
    assert install.get_conflicts(target_dir, ["copilot"]) == [str(agent)]


def test_self_install_rejected(fake_repo, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    before = (fake_repo / ".agents/skills/video2pr/SKILL.md").read_bytes()
    with pytest.raises(ValueError, match="overlap"):
        install.install_all(fake_repo, ["codex"], False)
    assert (fake_repo / ".agents/skills/video2pr/SKILL.md").read_bytes() == before


def test_staging_failure_preserves_existing(fake_repo, target_dir, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", fake_repo)
    skill = target_dir / ".agents/skills/video2pr"
    skill.mkdir(parents=True)
    (skill / "old.txt").write_text("keep")
    monkeypatch.setattr(
        install.shutil, "copy2", lambda *args: (_ for _ in ()).throw(OSError("copy failed"))
    )
    with pytest.raises(OSError, match="copy failed"):
        install.install_all(target_dir, ["codex"], False)
    assert (skill / "old.txt").read_text() == "keep"


def test_selected_sources_include_extras(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", tmp_path)
    errors = install.check_source_files(["codex"])
    assert any("openai.yaml" in e for e in errors)
    assert not any(".claude" in e for e in errors)


def test_legacy_updater_payload_has_all_runtime_dependencies(tmp_path):
    import shutil
    import subprocess

    from conftest import REPO_ROOT

    legacy_names = [
        "check_deps.py",
        "check_gpu.py",
        "check_update.py",
        "convert_transcript.py",
        "diagnostics.py",
        "extract_audio.py",
        "extract_frame.py",
        "get_duration.py",
        "transcribe.py",
    ]
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in legacy_names:
        shutil.copy2(REPO_ROOT / "scripts" / name, scripts / name)
    script = "import transcribe,convert_transcript,extract_audio,extract_frame,check_gpu"
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=scripts, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("assistant", "platform"),
    [("claude-code", "claude"), ("codex", "codex"), ("copilot", "copilot")],
)
def test_real_install_is_self_contained(tmp_path, monkeypatch, assistant, platform):
    import subprocess

    from conftest import REPO_ROOT

    monkeypatch.setattr(install, "REPO_ROOT", REPO_ROOT)
    target = tmp_path / "nested project"
    target.mkdir()
    install.install_all(target, [assistant], False)
    cfg = install.ASSISTANTS[assistant]
    skill_dir = cfg["skill_dir"]
    installed = (target / skill_dir / "SKILL.md").read_text(encoding="utf-8")
    rendered = import_script("sync_skill.py").render_all()[platform]
    assert installed == install.rewrite_paths(rendered, skill_dir)

    helper_paths = set(re.findall(r"\bscripts/[\w]+\.py\b", rendered))
    assert helper_paths
    for path in helper_paths | {"environment.yml"}:
        assert f"{skill_dir}/{path}" in installed
        assert (target / skill_dir / path).is_file()
    for src, dst in cfg["extra_files"]:
        assert (target / skill_dir / dst).read_bytes() == (REPO_ROOT / src).read_bytes()
    for src, dst in cfg["root_files"]:
        assert (target / dst).read_bytes() == (REPO_ROOT / src).read_bytes()

    scripts = target / skill_dir / "scripts"
    for name in ["transcribe.py", "convert_transcript.py", "extract_audio.py", "extract_frame.py"]:
        result = subprocess.run(
            [sys.executable, str(scripts / name), "--help"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr

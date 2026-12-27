from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_claude_code_finds_every_skill():
    """Codex reads .agents/skills and Claude Code reads .claude/skills."""
    skills = sorted((ROOT / ".agents/skills").iterdir())
    links = sorted((ROOT / ".claude/skills").iterdir())
    assert skills
    assert [link.name for link in links] == [skill.name for skill in skills]
    for link, skill in zip(links, skills, strict=True):
        assert link.is_symlink()
        assert not link.readlink().is_absolute()
        assert link.resolve() == skill
        assert (link / "SKILL.md").is_file()

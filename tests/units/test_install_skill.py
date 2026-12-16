"""
Skill installation preserves existing files unless an update is requested.
"""

from pathlib import Path
import shutil

import pytest

from ifigure import install_skill


@pytest.fixture
def bundled_skill(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[2] / 'skills' / 'piscope-plotting'
    resources = tmp_path / 'resources'
    bundle = resources / 'skills' / 'piscope-plotting'
    shutil.copytree(source, bundle)
    monkeypatch.setattr(install_skill, 'files', lambda package: resources)
    return bundle


def test_new_and_repeated_install(bundled_skill, tmp_path, capsys):
    target = tmp_path / 'agent-skills'
    install_skill.main(['--target', str(target)])
    destination = target / 'piscope-plotting'
    expected = ('SKILL.md', 'scripts/launch.py', 'scripts/send.py')
    for name in expected:
        assert (destination / name).read_bytes() == (bundled_skill / name).read_bytes()
    assert '3 file(s) updated' in capsys.readouterr().out
    before = {name: (destination / name).stat().st_mtime_ns for name in expected}
    install_skill.main(['--target', str(target)])
    assert '0 file(s) updated, 3 unchanged' in capsys.readouterr().out
    assert before == {name: (destination / name).stat().st_mtime_ns for name in expected}


def test_conflict_prevents_partial_install(bundled_skill, tmp_path, capsys):
    target = tmp_path / 'agent-skills'
    destination = target / 'piscope-plotting'
    (destination / 'scripts').mkdir(parents=True)
    # A conflict in the last file must also prevent installing earlier files.
    custom = destination / 'scripts/send.py'
    custom.write_text('custom sender\n')
    with pytest.raises(SystemExit) as error:
        install_skill.main(['--target', str(target)])
    assert error.value.code == 1
    message = capsys.readouterr().err
    assert '--force' in message and str(custom) in message
    assert custom.read_text() == 'custom sender\n'
    assert not (destination / 'SKILL.md').exists()
    assert not (destination / 'scripts/launch.py').exists()


def test_force_preserves_unrelated_and_identical_files(bundled_skill, tmp_path):
    target = tmp_path / 'agent-skills'
    destination, _ = install_skill.install_skill(target)
    custom = destination / 'SKILL.md'
    custom.write_text('local edits\n')
    unrelated = destination / 'scripts/local.py'
    unrelated.write_text('local helper\n')
    unchanged = destination / 'scripts/launch.py'
    before = unchanged.stat().st_mtime_ns
    install_skill.main(['--target', str(target), '--force'])
    assert custom.read_bytes() == (bundled_skill / 'SKILL.md').read_bytes()
    assert unrelated.read_text() == 'local helper\n'
    assert unchanged.stat().st_mtime_ns == before


def test_default_destination(bundled_skill, tmp_path, monkeypatch, capsys):
    # Redirect expansion without modifying the user's HOME environment.
    def expanduser(path):
        assert str(path) == '~/.agents/skills'
        return tmp_path / 'user' / '.agents' / 'skills'
    monkeypatch.setattr(Path, 'expanduser', expanduser)
    install_skill.main([])
    destination = tmp_path / 'user/.agents/skills/piscope-plotting'
    assert (destination / 'SKILL.md').read_bytes() == (bundled_skill / 'SKILL.md').read_bytes()
    assert str(destination) in capsys.readouterr().out


def test_invalid_destination_reports_error(bundled_skill, tmp_path, capsys):
    target = tmp_path / 'not-a-directory'
    target.write_text('keep this file\n')
    with pytest.raises(SystemExit) as error:
        install_skill.main(['--target', str(target)])
    assert error.value.code == 1
    assert str(target) in capsys.readouterr().err
    assert target.read_text() == 'keep this file\n'

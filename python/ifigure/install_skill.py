"""
Install the bundled plotting skill into an agent's skills directory.
"""

import argparse
from importlib.resources import files
from pathlib import Path


SKILL_NAME = 'piscope-plotting'
SKILL_FILES = ('SKILL.md', 'scripts/launch.py', 'scripts/send.py')


def install_skill(target):
    """
    Install or update bundled files under target, preserving unrelated files.
    """
    destination = Path(target).expanduser().absolute() / SKILL_NAME
    source = files('ifigure.resources').joinpath('skills', SKILL_NAME)
    changes = []
    for name in SKILL_FILES:
        content = source.joinpath(*name.split('/')).read_bytes()
        path = destination / name
        if path.exists():
            if path.read_bytes() == content:
                continue
        changes.append((path, content))

    for path, content in changes:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return destination, len(changes)


def main(argv=None):
    """
    Install the plotting skill from the command line.
    """
    parser = argparse.ArgumentParser(
        description='Install or update the bundled piScope plotting skill. '
                    'Replace differing bundled files; preserve unrelated files.')
    parser.add_argument(
        '--target', metavar='DIRECTORY',
        help='install only into this parent skills directory '
             '(default: ~/.agents/skills, plus ~/.claude/skills and '
             '~/.copilot/skills when their agent directories exist)')
    args = parser.parse_args(argv)
    if args.target:
        targets = [args.target]
    else:
        targets = ['~/.agents/skills']
        for directory in ('~/.claude', '~/.copilot'):
            if Path(directory).expanduser().is_dir():
                targets.append(directory + '/skills')
            else:
                print(f'{directory}/skills: skipped ({directory} directory not found).')
    for target in targets:
        try:
            destination, count = install_skill(target)
        except OSError as error:
            parser.exit(1, f'{parser.prog}: {error}\n')
        print(f'{destination}: {count} file(s) updated, '
              f'{len(SKILL_FILES) - count} unchanged.')


if __name__ == '__main__':
    main()

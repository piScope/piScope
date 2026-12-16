"""
Install the bundled plotting skill into an agent's skills directory.
"""

import argparse
from importlib.resources import files
from pathlib import Path


SKILL_NAME = 'piscope-plotting'
SKILL_FILES = ('SKILL.md', 'scripts/launch.py', 'scripts/send.py')


def install_skill(target, force=False):
    """
    Install under target, preserving differing files unless force is set.
    """
    destination = Path(target).expanduser().absolute() / SKILL_NAME
    source = files('ifigure.resources').joinpath('skills', SKILL_NAME)
    changes = []
    conflicts = []
    for name in SKILL_FILES:
        content = source.joinpath(*name.split('/')).read_bytes()
        path = destination / name
        if path.exists():
            if path.read_bytes() == content:
                continue
            if not force:
                conflicts.append(str(path))
        changes.append((path, content))

    if conflicts:
        raise FileExistsError(
            'Existing files differ; use --force to overwrite:\n' +
            '\n'.join(conflicts))

    for path, content in changes:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return destination, len(changes)


def main(argv=None):
    """
    Install the plotting skill from the command line.
    """
    parser = argparse.ArgumentParser(
        description='Install the bundled piScope plotting skill.')
    parser.add_argument(
        '--target', default='~/.agents/skills', metavar='DIRECTORY',
        help='parent skills directory (default: ~/.agents/skills)')
    parser.add_argument(
        '--force', action='store_true',
        help='overwrite differing skill files; preserve unrelated files')
    args = parser.parse_args(argv)
    try:
        destination, count = install_skill(args.target, force=args.force)
    except OSError as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
    print(f'{destination}: {count} file(s) updated, '
          f'{len(SKILL_FILES) - count} unchanged.')


if __name__ == '__main__':
    main()

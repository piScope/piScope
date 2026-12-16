import glob
import os
import sys
import shutil
import subprocess

from setuptools import setup
from setuptools.command.build_py import build_py as _build_py
from setuptools.command.install import install as _install

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "_build_system"))  # nopep8

from build_utils import write_desktop_file


def long_description():
    rootdir = os.path.abspath(os.path.dirname(__file__))
    with open(os.path.join(rootdir, 'README.md'), encoding='utf-8') as f:
        return f.read()


class BuildPy(_build_py):
    def _get_data_files(self):
        data_files = super()._get_data_files()
        skill_files = (glob.glob('skills/*/SKILL.md') +
                       glob.glob('skills/*/scripts/*.py'))
        data_files.append((
            'ifigure.resources', 'skills',
            os.path.join(self.build_lib, 'ifigure', 'resources', 'skills'),
            [os.path.relpath(path, 'skills') for path in skill_files]))
        return data_files


class Install(_install):
    def run(self):
        if sys.platform in ("linux", "linux2"):
            write_desktop_file()
        else:
            pass
        _install.run(self)


if __name__ == '__main__':
    cmdclass = {'install': Install, 'build_py': BuildPy}
    setup(
        cmdclass=cmdclass,
        long_description=long_description(),
        long_description_content_type="text/markdown",)

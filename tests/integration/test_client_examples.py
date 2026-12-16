"""
Run the published client examples and persistent plotting helpers.
"""

import os
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


def test_plotting_scripts(run_isolated_python):
    run_isolated_python(f'''
import subprocess
import sys
import re
from pathlib import Path
import numpy as np
from PyPDF2 import PdfReader
from PIL import Image
from ifigure import interactive as p
examples = Path({str(ROOT / 'example/plot_client')!r})
def run(name, *args):
    result = subprocess.run([sys.executable, str(examples/name), *args],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout
run('plot_and_save.py')
assert len(PdfReader('sine.pdf').pages) == 1
run('animated_gif.py')
with Image.open('animation.gif') as image:
    assert image.n_frames == 2
output = run('start_persistent.py')
port = int(re.search(r'Port: (\\d+)', output).group(1))
s = p.connect(port, targeting='fixed')
try:
    v = s.get_figure(1)
    axes = v.get_page().get_axes(0)
    assert len(axes.get_childnames()) == 1
    run('add_to_existing.py', str(port))
    assert len(axes.get_childnames()) == 2
    run('buffered_update.py', str(port))
    names = axes.get_childnames()
    assert len(names) == 2
    x = np.linspace(0, 2*np.pi, 101)
    np.testing.assert_allclose(axes.get_child(name=names[0]).getvar('y'), np.sin(2*x))
    np.testing.assert_allclose(axes.get_child(name=names[1]).getvar('y'), np.cos(2*x))
    run('export_current_page.py', str(port))
    assert len(PdfReader('first_page.pdf').pages) == 1
    assert len(PdfReader('whole_book.pdf').pages) == 1
finally:
    s.kill()
''')


def test_plotting_skill_helpers(run_isolated_python):
    run_isolated_python(f'''
import subprocess
import sys
from pathlib import Path
from ifigure import interactive as p
helpers = Path({str(ROOT / 'skills/piscope-plotting/scripts')!r})
def run(name, *args):
    return subprocess.run([sys.executable, str(helpers/name), *args],
                          capture_output=True, text=True, timeout=15)
result = run('launch.py')
assert result.returncode == 0, result.stdout + result.stderr
port, pid = map(int, result.stdout.strip().split())
s = p.connect(port, targeting='fixed')
try:
    assert s.pid == pid and not s.owned
    result = run('send.py', '--port', str(port), 'figure(1); plot([1, 2]); helper_value = 42')
    assert result.returncode == 0, result.stdout + result.stderr
    result = run('send.py', '--port', str(port), 'assert helper_value == 42; figure(1); showpage(0); isec(0); oplot([3, 4])')
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(s.get_figure(1).get_page().get_axes(0).get_childnames()) == 2
    result = run('send.py', '--port', str(port), "raise ValueError('helper-error')")
    assert result.returncode != 0 and 'helper-error' in result.stderr
    assert s.is_alive()
finally:
    s.kill()
''')


def test_notebook_example(tmp_path):
    nbformat = pytest.importorskip('nbformat')
    nbclient = pytest.importorskip('nbclient')
    notebook = nbformat.read(ROOT / 'example/plot_client/notebook_fixed.ipynb', as_version=4)
    env = dict(os.environ, PYTHONPATH=str(ROOT/'python'),
               PISCOPERC=str(tmp_path/'rc'), TMPDIR=str(tmp_path), PYTHONSTARTUP='')
    client = nbclient.NotebookClient(notebook, timeout=30, kernel_name='python3')
    client.execute(cwd=str(tmp_path), env=env)
    assert all(cell.execution_count is not None for cell in notebook.cells
               if cell.cell_type == 'code')

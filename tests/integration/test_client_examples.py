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


@pytest.mark.parametrize('main_plot_open', [True, False])
def test_plotting_skill_helpers(run_isolated_python, main_plot_open):
    run_isolated_python(f'''
import os
import pickle
import signal
import subprocess
import sys
import time
from pathlib import Path
from ifigure import interactive as p
helpers = Path({str(ROOT / 'skills/piscope-plotting/scripts')!r})
# Exercise both layouts: a fresh profile retains the main book by default;
# a saved layout with its plotting panel closed removes it during startup.
if not {main_plot_open!r}:
    rc = Path(os.environ['PISCOPERC'])
    rc.mkdir(parents=True, exist_ok=True)
    with (rc / 'gui_geom').open('wb') as stream:
        pickle.dump(dict(sh=[True, False, False, False, True],
                         size=[800, 500], pos=[200, 248, 300]), stream)
def run(name, *args):
    return subprocess.run([sys.executable, str(helpers/name), *args],
                          capture_output=True, text=True, timeout=15)
# Simulate an agent tool that cleans up its process group after launch.py exits.
source = """
import subprocess
import sys
result = subprocess.run([sys.executable, sys.argv[1]], capture_output=True,
                        text=True, timeout=15, check=True)
print(result.stdout.strip(), flush=True)
input()
"""
runner = subprocess.Popen([sys.executable, '-c', source, str(helpers/'launch.py')],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, start_new_session=True)
s = None
try:
    port, pid = map(int, runner.stdout.readline().strip().split())
    s = p.connect(port, targeting='fixed')
    assert s.pid == pid and not s.owned
    os.killpg(runner.pid, signal.SIGKILL)
    runner.wait(timeout=5)
    assert s.status()['pid'] == pid
    assert s.figures() == ()
    assert s._request(('h', 'wx.GetApp().TopWindow.book is None'))
    # Window-manager minimization may complete after execute() returns.
    deadline = time.monotonic() + 5
    while not s._request(('h', 'wx.GetApp().TopWindow.IsIconized()')):
        assert time.monotonic() < deadline, 'main window did not minimize'
        time.sleep(0.05)
    result = run('send.py', '--port', str(port), 'figure(1); plot([1, 2]); helper_value = 42')
    assert result.returncode == 0, result.stdout + result.stderr
    result = run('send.py', '--port', str(port), 'assert helper_value == 42; figure(1); showpage(0); isec(0); oplot([3, 4])')
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(s.get_figure(1).get_page().get_axes(0).get_childnames()) == 2
    assert s._request(('h', 'wx.GetApp().TopWindow.book is None'))
    assert s._request(('h', 'wx.GetApp().TopWindow.aviewer is not wx.GetApp().TopWindow'))
    assert s._request(('h', 'wx.GetApp().TopWindow.IsIconized()'))
    result = run('send.py', '--port', str(port), "raise ValueError('helper-error')")
    assert result.returncode != 0 and 'helper-error' in result.stderr
    assert s.is_alive()
finally:
    if runner.poll() is None:
        os.killpg(runner.pid, signal.SIGKILL)
    runner.communicate(timeout=5)
    if s is not None:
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

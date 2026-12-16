"""
External API imports must stay in client mode without starting an application.
"""

import pytest


@pytest.mark.parametrize('entry_point', ['ifigure.interactive', 'ifigure.client'])
def test_external_import(run_isolated_python, entry_point):
    run_isolated_python(f"""
import importlib
import sys
from unittest.mock import patch

with patch('subprocess.Popen', side_effect=AssertionError('import launched a process')):
    api = importlib.import_module({entry_point!r})

import ifigure
import wx
from ifigure._private import interactive_noapp

assert ifigure._noapp is True
assert wx.GetApp() is None
assert api.figure is interactive_noapp.figure
assert interactive_noapp._selected_session is None
assert 'readline' not in sys.modules
""")


@pytest.mark.parametrize('context', ['cpython', 'ipython'])
def test_interactive_import_has_no_startup_side_effects(run_isolated_python, context):
    run_isolated_python(f"""
import signal
import sys
from unittest.mock import patch
if {context!r} == 'ipython':
    from IPython.terminal.interactiveshell import TerminalInteractiveShell
    shell = TerminalInteractiveShell.instance()
else:
    sys.ps1 = 'custom> '
    sys.ps2 = 'more> '
previous = signal.getsignal(signal.SIGUSR1)
prompts = (getattr(sys, 'ps1', None), getattr(sys, 'ps2', None))
with patch('subprocess.Popen', side_effect=AssertionError('import launched piScope')):
    from ifigure import interactive
from ifigure._private import interactive_noapp as client
assert client._selected_session is None
assert signal.getsignal(signal.SIGUSR1) == previous
assert prompts == (getattr(sys, 'ps1', None), getattr(sys, 'ps2', None))
""")

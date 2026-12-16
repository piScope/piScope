"""
Client 3D rendering must not depend on a main-window paint event.
"""


def test_3d_without_initial_paint(run_isolated_python):
    run_isolated_python(r'''
import subprocess
import sys
import time
from unittest.mock import patch

import numpy as np
from PIL import Image
from ifigure import interactive as api

# Suppress only the shared GL canvas's paint binding during application startup.
# This reproduces the missed initial paint regardless of window-manager timing.
bootstrap = """
import runpy
import wx
original_bind = wx.EvtHandler.Bind
def bind(self, event, *args, **kwargs):
    if event == wx.EVT_PAINT and type(self).__name__ == 'MyGLCanvas':
        return
    return original_bind(self, event, *args, **kwargs)
wx.EvtHandler.Bind = bind
runpy.run_module('ifigure', run_name='__main__')
"""
popen = subprocess.Popen
def launch_without_paint(command, **kwargs):
    assert command[1:3] == ['-m', 'ifigure'], command
    return popen([sys.executable, '-c', bootstrap] + command[3:], **kwargs)

with patch('subprocess.Popen', side_effect=launch_without_paint):
    session = api.launch(targeting='fixed')
try:
    session.execute("""
import wx
from ifigure.matplotlib_mod.art3d_gl import get_glcanvas
_gl_test = get_glcanvas()
assert not _gl_test.init
_gl_init_calls = 0
_gl_original_init = _gl_test.InitGL
def _count_gl_init():
    global _gl_init_calls
    _gl_init_calls += 1
    _gl_original_init()
_gl_test.InitGL = _count_gl_init
""")
    viewer = api.figure(size=(500, 400))
    # Settle window creation before asking the window manager to minimize the
    # main frame. Iconize() returns before the native state change completes.
    session.execute('wx.GetApp().TopWindow.Iconize(True)')
    deadline = time.monotonic() + 5
    while not session._request(('h', 'wx.GetApp().TopWindow.IsIconized()')):
        assert time.monotonic() < deadline, 'main window did not minimize'
        time.sleep(0.05)
    viewer.threed('on')
    assert viewer.threed() is True
    viewer.savefig('axes.png')
    x, y = np.meshgrid(np.linspace(-1, 1, 48), np.linspace(-1, 1, 40))
    viewer.surf(x, y, np.sin(np.pi*x) * np.cos(np.pi*y))
    viewer.savefig('surface.png')
    viewer.threed('on')
    state = session._request(('h',
        '(_gl_test.init, _gl_init_calls, wx.GetApp().TopWindow.IsIconized())'))
    assert state == (True, 1, True), state
    # Compare RGB pixels spatially; an opaque alpha channel must not make a
    # uniform gray image pass the nonblank check.
    axes = np.asarray(Image.open('axes.png').convert('RGB'))
    surface = np.asarray(Image.open('surface.png').convert('RGB'))
    for pixels in (axes, surface):
        assert np.max(np.std(pixels, axis=(0, 1))) > 1
    assert np.mean(np.abs(axes.astype(float) - surface)) > 1
finally:
    session.kill()
''')

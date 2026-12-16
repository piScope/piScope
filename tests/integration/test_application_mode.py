"""
Verify backend selection with real wx applications and piScope startup.
"""

import json

import pytest


def test_unrelated_wx_app_uses_client(run_isolated_python):
    run_isolated_python("""
import wx
app = wx.App(False)
try:
    import ifigure.interactive as api
    from ifigure._private import interactive_noapp
    assert api.figure is interactive_noapp.figure
    assert interactive_noapp._selected_session is None
    assert interactive_noapp._keep_session is None
finally:
    app.Destroy()
""")


@pytest.mark.parametrize('use_gl', [False, True])
def test_piscope_shell_uses_internal_backend(run_isolated_python, tmp_path, use_gl):
    result_path = tmp_path / 'startup.json'
    command = f"""
import inspect
import json
import sys
import wx
import ifigure
import ifigure.interactive as api
from ifigure._private import interactive_wxapp
result = {{
    'noapp': ifigure._noapp,
    'backend': api._ACTIVE_BACKEND.__name__,
    'shell_binding': inspect.unwrap(figure) is inspect.unwrap(interactive_wxapp.figure),
    'api_binding': inspect.unwrap(api.figure) is inspect.unwrap(interactive_wxapp.figure),
    'client_loaded': 'ifigure._private.interactive_noapp' in sys.modules,
}}
with open({str(result_path)!r}, 'w') as stream:
    json.dump(result, stream)
wx.CallAfter(wx.GetApp().TopWindow.Close)
"""
    args = ['piscope', '-q', '-d'] + ([] if use_gl else ['-g'])
    args += ['-r', 'exec(' + repr(command) + ')']
    output = run_isolated_python(f"""
import sys
sys.argv = {args!r}
from ifigure import piscope
piscope()
""")
    assert result_path.exists(), output
    assert json.loads(result_path.read_text()) == {
        'noapp': False,
        'backend': 'ifigure._private.interactive_wxapp',
        'shell_binding': True,
        'api_binding': True,
        'client_loaded': False,
    }

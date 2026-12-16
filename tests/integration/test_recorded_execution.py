"""
Recorded execution uses the real wx shell and checks actual model destinations.
"""


def test_script_namespace_errors_and_shell_cleanup(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
def get(name):
    return s._command('get_shellvar', (name,), {})
def inspect(text):
    return s._request(('h', text))
try:
    api.figure(1)
    assert api.execute("value = 7\\ndef answer():\\n    return value + 2\\ntext = '\'\'one\\n  two\\nthree'\'\'\\n") == 'ok'
    assert get('text') == 'one\\n  two\\nthree'
    api.execute('result = answer()')
    assert get('result') == 9
    for source, kind in [('if :', 'SyntaxError'),
                         ('raise ValueError("bad")', 'ValueError'),
                         ('raise SystemExit(3)', 'SystemExit'),
                         ('raise KeyboardInterrupt()', 'KeyboardInterrupt'),
                         ('input("answer")', 'RuntimeError'),
                         ('import sys; sys.stdin.readlines()', 'RuntimeError')]:
        try:
            api.execute(source + '\\nnever_reached = True')
        except RemoteError as error:
            assert error.details['type'] == kind, error.details
            assert error.details['command'] == 'execute'
            assert error.details['traceback']
        else:
            raise AssertionError('script failure was hidden: ' + source)
        assert not inspect("'never_reached' in wx.GetApp().TopWindow.shell.lvar")
        assert not inspect("any(k.startswith('_piscope_execute_') for k in wx.GetApp().TopWindow.shell.lvar)")
        api.execute('after_error = answer()')
    assert get('after_error') == 9
    # Preserve unfinished typed text; reject actual multiline interpreter input.
    inspect("wx.GetApp().TopWindow.shell.write('unfinished + ')")
    api.execute('value = 10')
    assert inspect('wx.GetApp().TopWindow.shell.GetTextRange(wx.GetApp().TopWindow.shell.promptPosEnd, wx.GetApp().TopWindow.shell.GetTextLength())') == 'unfinished + '
    inspect("wx.GetApp().TopWindow.shell.execute_text('if True:')")
    try:
        api.execute('value = 20')
    except RemoteError as error:
        assert 'incomplete' in str(error)
    else:
        raise AssertionError('incomplete shell input was overwritten')
finally:
    s.kill()
''')


def test_recorded_shell_streams_busy_guard_and_missing_record(run_isolated_python):
    run_isolated_python(r'''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
def run(text):
    return s._request(('h', 'exec(' + repr(text) + ', globals())'))
def read(text):
    return s._request(('h', text))
try:
    run('app = wx.GetApp().TopWindow; shell = app.shell; streams = (sys.stdin, sys.stdout, sys.stderr); interp_streams = (shell.interp.stdin, shell.interp.stdout, shell.interp.stderr)')
    api.execute('import sys, io\nsys.stdout = io.StringIO()\nsys.stderr = io.StringIO()\nsys.stdin = io.StringIO()')
    assert read('(sys.stdin, sys.stdout, sys.stderr) == streams')
    assert read('(shell.interp.stdin, shell.interp.stdout, shell.interp.stderr) == interp_streams')
    for flag in ('waiting', 'more'):
        run('setattr(shell, ' + repr(flag) + ', True)')
        try:
            api.execute('should_not_run = True')
        except RemoteError as error:
            assert 'busy or has an incomplete' in str(error)
        else:
            raise AssertionError('busy shell accepted a script')
        finally:
            run('setattr(shell, ' + repr(flag) + ', False)')
    run('original_execute = shell.Execute; shell.Execute = lambda text: None')
    try:
        api.execute('should_not_run = True')
    except RemoteError as error:
        assert 'did not complete' in str(error)
    else:
        raise AssertionError('missing record was treated as success')
    finally:
        run('shell.Execute = original_execute')
    assert not read("'should_not_run' in shell.lvar")
    assert not read("any(k.startswith('_piscope_execute_') for k in shell.lvar)")
    assert api.execute('recovered = True') == 'ok'
finally:
    s.kill()
''')


def test_script_nested_gui_events_and_gui_mode(run_isolated_python):
    run_isolated_python(r'''
from ifigure import interactive as api
s = api.launch(targeting='fixed')
try:
    a = api.figure(1)
    api.subplot(1, 2)
    api.isec(1)
    target = api.plot([1, 2]).get_parent()._reference['id']
    b = api.figure(2)
    api.aviewer(a)
    source = """
from ifigure.interactive import *
from ifigure.widgets.book_viewer_interactive import BookViewerInteractive
import wx
app = wx.GetApp().TopWindow
original = BookViewerInteractive._plot
def interrupted(self, *args, **kwargs):
    obj = original(self, *args, **kwargs)
    wx.CallAfter(setattr, app, 'aviewer', app.find_bookviewer(app.proj.book2))
    wx.GetApp().Yield()
    return obj
BookViewerInteractive._plot = interrupted
try:
    result = plot([3, 4])
    result_axis = result.get_parent().id
finally:
    BookViewerInteractive._plot = original
"""
    api.execute(source)
    assert s._command('get_shellvar', ('result_axis',), {}) == target
    api.connect(s.port, targeting='gui')
    api.figure(1)
    api.isec(0)
    api.execute('hold(False)\nfirst = plot([5, 6])\nsecond = plot([7, 8])\nfirst_axis = first.get_parent().id\nsecond_axis = second.get_parent().id')
    assert s._command('get_shellvar', ('first_axis',), {}) != s._command('get_shellvar', ('second_axis',), {})
    assert api.isec() == 1
finally:
    s.kill()
''')


def test_script_fixed_target_and_human_context_restoration(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
def get(name):
    return s._command('get_shellvar', (name,), {})
try:
    a = api.figure(1)
    api.subplot(1, 2)
    api.isec(0)
    left = api.plot([1, 2]).get_parent()._reference['id']
    api.isec(1)
    right = api.plot([3, 4]).get_parent()._reference['id']
    b = api.figure(2)
    api.aviewer(a)
    s._request(('h', 'setattr(wx.GetApp().TopWindow, "aviewer", wx.GetApp().TopWindow.find_bookviewer(wx.GetApp().TopWindow.proj.book2))'))
    api.execute("from ifigure.interactive import *\\nscript_plot = plot([5, 6])")
    assert get('script_plot').get_parent()._reference['id'] == right
    api.execute("isec(0)\\nscript_plot = plot([7, 8])")
    assert get('script_plot').get_parent()._reference['id'] == left
    assert api.isec() == 0
    # Raw viewer methods returned in the shell must also respect fixed targets.
    api.execute("v = figure(1)\\nv.isec(1)\\nimport wx\\nwx.GetApp().TopWindow.aviewer = figure(2)\\nv.plot([9, 10])\\nexplicit_axis = v.get_axes().id")
    assert get('explicit_axis') == right
    assert api.aviewer()._reference['id'] == b._reference['id']
    try:
        api.execute('figure(1)\\nisec(0)\\nraise ValueError("stop")\\nisec(1)')
    except RemoteError:
        pass
    assert api.aviewer()._reference['id'] == a._reference['id']
    assert api.isec() == 0
    assert s._request(('h', "__import__('ifigure._private.client_execution', fromlist=['script_context']).script_context.get()")) is None
    # Ordinary human shell execution still follows GUI selection.
    s._request(('h', "exec(\\"app=wx.GetApp().TopWindow; app.aviewer=app.find_bookviewer(app.proj.book2); app.shell.execute_text('human_plot = plot([11, 12])')\\", globals())"))
    assert get('human_plot').get_figbook()._reference['id'] == b._reference['id']
finally:
    s.kill()
''')

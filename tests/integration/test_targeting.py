"""
Fixed targets are checked against actual model identities and plotted data.
"""


def test_fixed_selection_hold_and_explicit_viewer(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
try:
    # A new application may already have its startup book selected.
    a = api.figure(1)
    api.subplot(1, 2)
    api.isec(0)
    first = api.plot([1, 2])
    axis0 = first.get_parent()._reference['id']
    second = api.plot([3, 4], autonext=True)
    assert second.get_parent()._reference['id'] == axis0
    try:
        first.get_full_path()
    except RemoteError:
        pass
    else:
        raise AssertionError('standalone plot did not replace')
    third = api.oplot([5, 6])
    assert second.get_full_path() != third.get_full_path()
    assert api.isec() == 0
    api.hold(True)
    fourth = api.plot([7, 8])
    assert third.get_full_path()
    assert api.hold() is True
    api.hold(False)
    a.showpage(0)
    p1 = a.addpage()
    a.subplot(1, 2)
    a.isec(1)
    direct1 = a.plot([10, 20])
    direct2 = a.plot([30, 40])
    assert direct1.get_full_path() and direct2.get_full_path()
    assert direct2.get_figpage()._reference['id'] == p1._reference['id']
    axis1 = direct2.get_parent()._reference['id']
    b = api.figure(2)
    assert api.aviewer()._reference['id'] == b._reference['id']
    a.plot([50, 60])
    assert api.aviewer()._reference['id'] == b._reference['id']
    api.aviewer(a)
    # Simulate human selection and hold/update changes between requests.
    s._request(('h', "exec(\\"app=wx.GetApp().TopWindow; v=app.find_bookviewer(app.proj.book1); v.show_page(0); v.isec(0); v.hold(False); v.canvas.hold_once(True); app.aviewer=app.find_bookviewer(app.proj.book2)\\", globals())"))
    fixed = api.plot([70, 80])
    assert fixed.get_parent()._reference['id'] == axis1
    assert list(fixed.getvar('y')) == [70, 80]
    assert a.hold() is True
    assert api.connect(s.port) is s
    assert api.connect(s.port, targeting='fixed') is s
    assert api.isec() == 1
    assert s._request(('h', 'wx.GetApp().TopWindow.proj.book1.num_page()')) == 2
finally:
    s.kill()
''')


def test_gui_mode_and_mode_changes(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
s = api.launch(targeting='gui')
try:
    a = api.figure(1)
    api.subplot(1, 2)
    api.isec(0)
    first = api.plot([1, 2])
    second = api.plot([3, 4])
    first_axis = first.get_parent()._reference['id']
    second_axis = second.get_parent()._reference['id']
    assert first_axis != second_axis
    assert api.isec() == 1
    assert api.connect(s.port, targeting='fixed') is s
    third = api.plot([5, 6])
    target = third.get_parent()._reference['id']
    assert target == second_axis
    s._request(('h', 'wx.GetApp().TopWindow.aviewer.isec(0)'))
    assert api.connect(s.port).targeting == 'fixed'
    assert api.plot([7, 8]).get_parent()._reference['id'] == target
    assert api.connect(s.port, targeting='gui') is s
    s._request(('h', 'wx.GetApp().TopWindow.aviewer.isec(0)'))
    api.hold(True)
    assert api.plot([9, 10]).get_parent()._reference['id'] == first.get_parent()._reference['id']
    assert api.connect(s.port).targeting == 'gui'
finally:
    s.kill()
''')


def test_two_fixed_clients_and_gui_selection(run_isolated_python):
    run_isolated_python('''
import json
import subprocess
import sys
from ifigure import interactive as api
s = api.launch(targeting='fixed')
child = None
try:
    a = api.figure(1)
    api.subplot(1, 2)
    api.isec(0)
    left = api.plot([1, 2]).get_parent()._reference['id']
    source = """
import json, sys
from ifigure import interactive as api
s = api.connect(int(sys.argv[1]), targeting='fixed')
api.figure(1)
api.isec(1)
for line in sys.stdin:
    value = json.loads(line)
    if value is None:
        break
    obj = api.plot(value)
    print(json.dumps([obj.get_parent()._reference['id'], list(obj.getvar('y'))]), flush=True)
s.disconnect()
"""
    child = subprocess.Popen([sys.executable, '-c', source, str(s.port)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
    def remote(values):
        child.stdin.write(json.dumps(values) + '\\n')
        child.stdin.flush()
        line = child.stdout.readline()
        assert line, child.stderr.read()
        return json.loads(line)
    right, data = remote([10, 20])
    assert right != left and data == [10, 20]
    api.figure(2)  # GUI now displays another book.
    api.aviewer(a)
    for k in range(3):
        assert api.plot([k, k + 1]).get_parent()._reference['id'] == left
        assert remote([k + 10, k + 11]) == [right, [k + 10, k + 11]]
    child.stdin.write('null\\n')
    child.stdin.flush()
    child.wait(timeout=5)
    assert child.returncode == 0, child.stderr.read()
finally:
    if child is not None and child.poll() is None:
        child.kill()
        child.wait()
    s.kill()
''')


def test_numbered_discovery_rename_reorder_and_deleted_identity(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
try:
    initial = s.figures()
    a = api.figure(9)
    api.figure(2)
    assert s.figures() == tuple(sorted(set(initial) | {2, 9}))
    selected = api.aviewer()._reference['id']
    assert s.get_figure(9)._reference['id'] == a._reference['id']
    assert api.aviewer()._reference['id'] == selected
    try:
        s.get_figure(7)
    except RemoteError:
        pass
    else:
        raise AssertionError('get_figure created an absent book')
    a.set_keep_data_in_tree(True)
    a.close()
    assert s.figures() == tuple(sorted(set(initial) | {2, 9}))
    a = s.get_figure(9)
    obj = a.plot([2, 4])
    s._request(('h', "wx.GetApp().TopWindow.proj.book9.rename('renamed')"))
    assert s.figures() == tuple(sorted((set(initial) | {2}) - {9}))
    assert a.plot([3, 6]).get_figbook()._reference['id'] == a._reference['id']
    page = a.get_page()
    old_axes = obj.get_parent()
    a.subplot(1, 2)
    a.isec(0)
    target = a.plot([4, 8]).get_parent()._reference['id']
    s._request(('h', "exec(\\"p=wx.GetApp().TopWindow.proj.renamed.get_page(0); p.move_child(0,1)\\", globals())"))
    assert a.plot([5, 10]).get_parent()._reference['id'] == target
    s._request(('h', "exec(\\"app=wx.GetApp().TopWindow; app.find_bookviewer(app.proj.renamed).close(); app.proj.renamed.destroy()\\", globals())"))
    replacement = api.figure(9)
    assert replacement._reference['id'] != a._reference['id']
    for handle in (a, obj, page, old_axes):
        try:
            handle.get_full_path()
        except RemoteError:
            pass
        else:
            raise AssertionError('deleted handle resolved to a replacement')
finally:
    s.kill()
''')


def test_update_state_and_nested_gui_selection(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
def run(source):
    return s._request(('h', 'exec(' + repr(source) + ', globals())'))
try:
    a = api.figure(1)
    axis = api.plot([1, 2]).get_parent()._reference['id']
    b = api.figure(2)
    api.aviewer(a)
    a.update(False)
    deferred = a.plot([3, 4])
    assert deferred.isempty()
    # Viewer update suppression belongs to this fixed session, not the GUI.
    assert s._request(('h', 'wx.GetApp().TopWindow._interactive_update')) is True
    a.update(True)
    assert not deferred.isempty()
    api.update(False)
    assert api.update() is False
    assert not api.oplot([5, 6]).isempty()
    api.update(True)
    run("from ifigure.widgets.book_viewer_interactive import BookViewerInteractive; original_plot=BookViewerInteractive._plot; app=wx.GetApp().TopWindow")
    run("def interrupted_plot(self, *args, **kwargs):\\n    obj = original_plot(self, *args, **kwargs)\\n    wx.CallAfter(setattr, app, 'aviewer', app.find_bookviewer(app.proj.book2))\\n    wx.GetApp().Yield()\\n    return obj\\nBookViewerInteractive._plot = interrupted_plot")
    plotted = api.plot([7, 8])
    assert plotted.get_parent()._reference['id'] == axis
    run('BookViewerInteractive._plot = original_plot')
    run('app.canvas.hold_once(True); app.hold(False)')
    try:
        a.isec(99)
    except RemoteError:
        pass
    else:
        raise AssertionError('invalid axes selection accepted')
    assert s._request(('h', 'app.canvas.hold_once()')) is True
    assert s._request(('h', 'app.hold()')) is False
    assert a.hold() is True
    assert a.plot([9, 10]).get_parent()._reference['id'] == axis
finally:
    s.kill()
''')


def test_page_reordering_and_export_preserve_fixed_target(run_isolated_python):
    run_isolated_python('''
from pathlib import Path
from ifigure import interactive as api
s = api.launch(targeting='fixed')
try:
    a = api.figure(1)
    api.plot([1, 2])
    selected_page = a.addpage()
    selected_axes = a.plot([3, 4]).get_parent()._reference['id']
    s._request(('h', 'wx.GetApp().TopWindow.proj.book1.move_child(1, 0)'))
    assert api.plot([5, 6]).get_parent()._reference['id'] == selected_axes
    assert s._request(('h', 'wx.GetApp().TopWindow.ipage')) == 0
    a.savefig(str(Path('multipage.pdf').resolve()))
    assert Path('multipage.pdf').is_file()
    assert api.plot([7, 8]).get_parent()._reference['id'] == selected_axes
    assert a.get_page()._reference['id'] == selected_page._reference['id']
finally:
    s.kill()
''')

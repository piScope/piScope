"""
Identity boundaries through copying, undo, and project replacement.
"""


def test_copy_undo_and_replaced_axes(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
def run(source):
    return s._request(('h', 'exec(' + repr(source) + ', globals())'))
def stale(operation):
    try:
        operation()
    except RemoteError:
        pass
    else:
        raise AssertionError('stale object was accepted')
try:
    a = api.figure(1)
    obj = api.plot([1, 2, 3])
    old_id = obj._reference['id']
    axes = obj.get_parent()
    obj.duplicate(axes, 'copy')
    copied = axes.get_child(name='copy')
    assert copied._reference['id'] != old_id
    assert list(copied.getvar('y')) == [1, 2, 3]
    run("from ifigure.widgets.undo_redo_history import UndoRedoAddRemoveArtists; import weakref; app=wx.GetApp().TopWindow; original=app.proj.find_by_id(%d); action=UndoRedoAddRemoveArtists([weakref.ref(original._artists[0])], mode=1); action.do()" % old_id)
    stale(obj.get_full_path)
    run('action.undo()')
    restored = axes.get_child(name='plot1')
    assert restored._reference['id'] != old_id
    assert list(restored.getvar('y')) == [1, 2, 3]
    stale(obj.get_full_path)
    run('action.redo()')
    stale(restored.get_full_path)
    run('action.undo()')
    assert copied.get_full_path()
    # Reuse the same axes name and index. The old fixed target must not redirect.
    run("p=app.proj.book1.get_page(0); p.get_axes(0).destroy(); p.add_axes(name='axes1'); p.realize()")
    stale(lambda: api.plot([4, 5]))
    stale(axes.get_full_path)
    api.isec(0)  # Explicit selection can recover from a deleted target.
    assert api.plot([4, 5]).get_parent()._reference['id'] != axes._reference['id']
finally:
    s.kill()
''')


def test_project_open_rejection_noop_failure_and_replacement(run_isolated_python):
    run_isolated_python('''
import shutil
import time
from pathlib import Path
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
def run(source):
    return s._request(('h', 'exec(' + repr(source) + ', globals())'))
def stale(operation):
    try:
        operation()
    except RemoteError:
        pass
    else:
        raise AssertionError('operation should have failed')
try:
    a = api.figure(1)
    original = api.plot([2, 4, 6])
    a.set_keep_data_in_tree(True)
    path = str(Path('original.pfz').resolve())
    other = str(Path('copy.pfz').resolve())
    run("from ifigure.utils.mp_tarzip import local_lc, MPTarzip; app=wx.GetApp().TopWindow; app.save_gui_setting(); local_lc.acquire(); assert app.proj.SaveToFile(%r)" % path)
    deadline = time.monotonic() + 8
    while s._request(('h', 'MPTarzip.worker is not None')):
        assert time.monotonic() < deadline
        time.sleep(.05)
    shutil.copyfile(path, other)
    run('app.set_proj_saved(False)')
    stale(lambda: s.open(other))
    assert original.get_full_path()
    run('app.set_proj_saved(True)')
    before = a._reference['generation']
    s.open(path)  # GUI-compatible same-filename no-op.
    assert original.get_full_path()
    assert api.aviewer()._reference['generation'] == before
    Path('bad.pfz').write_bytes(b'not a project')
    stale(lambda: s.open('bad.pfz'))
    assert original.get_full_path()
    s.open(other)
    assert api.aviewer() is None
    stale(original.get_full_path)
    stale(a.get_full_path)
    loaded = s.get_figure(1)
    assert loaded._reference['generation'] != before
    restored = loaded.get_page().get_axes(0).get_child(name='plot1')
    assert list(restored.getvar('y')) == [2, 4, 6]
    api.aviewer(loaded)
    run('app.set_proj_saved(True)')
    run('app.onOpen(path=%r)' % path)
    stale(lambda: api.plot([10, 20]))
    stale(loaded.get_full_path)
    api.figure(1)
    assert api.plot([10, 20]).get_full_path()
finally:
    s.kill()
''')

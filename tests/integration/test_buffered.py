"""
Buffered edits run once, preserve identities, and report the successful prefix.
"""


def test_buffered_targets_arguments_discard_and_partial_failure(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
try:
    a = api.figure(1)
    api.subplot(1, 2)
    api.isec(0)
    axes0 = a.get_axes()
    api.isec(1)
    axes1 = a.get_axes()
    api.isec(0)
    values = [1, 2]
    def count():
        return s._request(('h', "len(__import__('ifigure.server', fromlist=['Server']).Server.records)"))
    before = count()
    with s.buffered():
        assert api.plot(values) is None
        values[1] = 8
        api.isec(1)
        api.plot([3, 4])
        api.title('buffered')
        try:
            api.isec()
        except ValueError:
            pass
        else:
            raise AssertionError('getter collected')
    assert count() - before == 2  # batch plus this inspection request
    assert list(axes0.get_child(name='plot1').getvar('y')) == [1, 8]
    assert list(axes1.get_child(name='plot1').getvar('y')) == [3, 4]
    assert api.isec() == 1
    before = count()
    try:
        with s.buffered():
            api.isec(0)
            api.plot([90, 99])
            raise ValueError('discard')
    except ValueError:
        pass
    assert count() - before == 1
    assert api.isec() == 1
    try:
        with s.buffered():
            api.isec(0)
            api.plot([10, 20])
            api.plot([1, 2], [1, 2, 3])
            api.isec(1)
            api.plot([99, 99])
    except RemoteError as error:
        assert error.details['index'] == 2, error.details
        assert error.details['command'] == 'plot'
    else:
        raise AssertionError('invalid plot succeeded')
    assert api.isec() == 0
    assert list(axes1.get_child(name='plot1').getvar('y')) == [3, 4]
    assert api.plot([8, 9]) is not None
finally:
    s.kill()
''')


def test_buffer_rejections_explicit_targets_and_captured_layout(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.interactive_noapp import FigureProxy
s = api.launch(targeting='gui')
try:
    try:
        s.buffered()
    except RuntimeError:
        pass
    else:
        raise AssertionError('GUI buffering allowed')
    api.connect(s.port, targeting='fixed')
    a = api.figure(1)
    a.subplot(1, 2)
    p0 = a.get_page()
    axes0 = a.get_axes(iaxes=0)
    p1 = a.addpage()
    axes1 = a.get_axes()
    b = api.figure(2)
    api.aviewer(a)
    stale = FigureProxy(dict(a._reference, generation=-1), s)
    with s.buffered():
        for call in (lambda: s.buffered(), lambda: api.figure(3),
                     lambda: a.addpage(), lambda: a.delpage(),
                     lambda: api.subplot(1, 2), lambda: api.isec(),
                     lambda: api.isec(99), lambda: api.aviewer(),
                     lambda: api.xlim(), lambda: a.get_page(),
                     lambda: api.xlim(None), lambda: api.xlabel(),
                     lambda: api.ylabel(color='red'), lambda: api.lighting(),
                     lambda: s.figures(), lambda: s.get_figure(1),
                     lambda: api.execute('pass'), lambda: a.savefig('no.pdf'),
                     lambda: s.disconnect(), lambda: api.connect(s.port),
                     lambda: api.launch(), lambda: api.aviewer(stale)):
            try:
                call()
            except (ValueError, RuntimeError):
                pass
            else:
                raise AssertionError('unsupported operation collected')
        a.showpage(0)
        a.isec(0)
        a.plot([10, 20])
        api.aviewer(b)
        api.plot([30, 40])
        a.showpage(1)
        a.plot([50, 60])
    assert api.aviewer()._reference['id'] == b._reference['id']
    assert list(axes0.get_child(name='plot1').getvar('y')) == [10, 20]
    assert list(axes1.get_child(name='plot1').getvar('y')) == [50, 60]
    # Another client/GUI may reorder layout after collection. Intercept only
    # the send in this test to change it between collection and execution.
    original = s._request
    def send(command):
        if command[0] == 'batch':
            original(('h', 'wx.GetApp().TopWindow.proj.book1.move_child(0, 1)'))
        return original(command)
    s._request = send
    with s.buffered():
        a.showpage(0)
        a.plot([70, 80])
    s._request = original
    assert a.get_page()._reference['id'] == p0._reference['id']
    assert list(axes0.get_child(name='plot2').getvar('y')) == [70, 80]
finally:
    s.kill()
''')

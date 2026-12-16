"""
Remote model completion and failures include deferred realization and ranges.
"""

import pytest


@pytest.mark.parametrize('mode', ['direct', 'buffered', 'execute'])
def test_lower_level_plot_errors_stop_execution(run_isolated_python, mode):
    run_isolated_python('mode = ' + repr(mode) + '\n' + r'''
import numpy as np
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
cases = [
    ('contour', 'np.array([[1, 2], [3, 4]]), [2, 1]', 'increasing'),
    ('contourf', 'np.array([[1, 2], [3, 4]]), [2, 1]', 'increasing'),
    ('quiver', '[0, 1], [0, 1], [1, 1], [1, 1], nonsense_property=3', 'nonsense_property'),
    ('quiver3d', "[0, 1], [0, 1], [0, 1], [1, 1], [1, 1], [1, 1], length='invalid'", 'multiply'),
    ('fill', '[0, 1, 2], [0, 1, 0], nonsense_property=3', 'nonsense_property'),
    ('fill_between', '[0, 1, 2], [0, 1, 0], nonsense_property=3', 'nonsense_property'),
    ('spec', 'list(range(512)), noverlap=256', 'noverlap'),
]
try:
    for name, args, message in cases:
        viewer = api.figure()
        if name == 'quiver3d':
            viewer.threed('on')
        api.hold(True)
        source = name + '(' + args + ')'
        try:
            if mode == 'direct':
                eval('api.' + source)
            elif mode == 'buffered':
                with s.buffered():
                    api.plot([1, 2])
                    eval('api.' + source)
                    api.plot([90, 99])
            else:
                api.execute('from ifigure.interactive import *\nimport numpy as np\n'
                            'plot([1, 2])\n' + source + '\nplot([90, 99])')
        except RemoteError as error:
            assert message in error.details['message'], error.details
            assert error.details['traceback']
            assert error.details['command'] == ('execute' if mode == 'execute' else name)
            if mode == 'buffered':
                assert error.details['index'] == 1, error.details
        else:
            raise AssertionError(name + ' failure was swallowed in ' + mode)
        axes = viewer.get_axes()
        children = axes.get_childnames()
        if mode == 'direct':
            assert children == [], children
        else:
            assert children == ['plot1'], children
            assert list(axes.get_child(name='plot1').getvar('y')) == [1, 2]
        assert api.plot([3, 4]) is not None
finally:
    s.kill()
''')


def test_plot_errors_deferred_flush_and_histogram_completion(run_isolated_python):
    run_isolated_python('''
from ifigure import interactive as api
from ifigure._private.client_protocol import RemoteError
s = api.launch(targeting='fixed')
def evaluate(text):
    return s._request(('h', text))
try:
    a = api.figure(1)
    for call in (lambda: api.plot(),
                 lambda: api.plot([1, 2], [1, 2, 3]),
                 lambda: api.plot([1, 2], nonsense_property=3),
                 lambda: api.hist([1, 2], bins=-1)):
        try:
            call()
        except RemoteError:
            pass
        else:
            raise AssertionError('plot failure was swallowed')
        assert api.plot([1, 2]) is not None
    a.update(False)
    bad = a.plot([1, 2], nonsense_property=3)
    good = a.plot([3, 4])
    assert bad.isempty() and good.isempty()
    try:
        a.update(True)
    except RemoteError:
        pass
    else:
        raise AssertionError('deferred realization failure was swallowed')
    a.update(True)
    assert not good.isempty()
    # Clear deferred plots before flushing: destroyed entries must not strand
    # subsequent commands with invalid pending references.
    a.update(False)
    a.plot([5, 6])
    a.clf()
    last = a.plot([7, 8])
    a.update(True)
    assert not last.isempty()
    # Capture range values inside the script, before the GUI can service any
    # queued range callback. A real histogram needs a nonzero count range.
    api.execute("from ifigure.interactive import *\\nh = hist([1] * 40 + [2] * 20, bins=2)\\ncount_range = ylim()")
    counts = s._command('get_shellvar', ('count_range',), {})
    assert counts[1] >= 40, counts
    assert evaluate("__import__('ifigure._private.client_execution', fromlist=['remote_errors']).remote_errors.get()") is True
finally:
    s.kill()
''')

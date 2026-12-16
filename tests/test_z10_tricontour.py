"""
Triangular contours distinguish connectivity arrays from coordinates and levels.
"""

import numpy as np
import pytest

import ifigure.interactive as interactive
from tests.test_utils import piscope_session


pytestmark = [pytest.mark.full]


@pytest.mark.parametrize('command', ['tricontour', 'tricontourf'])
@pytest.mark.parametrize('threed', [False, True])
@pytest.mark.parametrize('tri_kind', ['auto', 'array', 'list'])
@pytest.mark.parametrize('level_kind', ['default', 'count', 'levels'])
def test_tricontour_arguments(piscope_session, command, threed, tri_kind, level_kind):
    x = np.array([0., 2., 2., 0., 1.])
    y = np.array([0., 0., 2., 2., 1.])
    z = np.array([0., 1., 2., 1., 0.5])
    # Omit one quadrant so using automatic triangulation cannot pass unnoticed.
    tri = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4]])
    levels = np.array([-0.25, 0.5, 1.25, 2.25])
    args = [x, y, z]
    if tri_kind != 'auto':
        args.insert(0, tri if tri_kind == 'array' else tri.tolist())
    if level_kind == 'count':
        args.append(5)
    elif level_kind == 'levels':
        args.append(levels)

    viewer = interactive.figure()
    viewer.threed(threed)
    obj = getattr(viewer, command)(*args)
    assert obj is not None
    assert not obj.isempty()
    for name, values in [('x', x), ('y', y), ('z', z)]:
        np.testing.assert_array_equal(obj.getvar(name), values)
    if tri_kind == 'auto':
        assert obj.get_tri().shape == (4, 3)
    else:
        np.testing.assert_array_equal(obj.get_tri(), tri)
    if level_kind == 'levels':
        np.testing.assert_array_equal(obj.getvar('v'), levels)
    else:
        assert obj.getvar('n') == (5 if level_kind == 'count' else 7)
        assert obj.getvar('v') is None

"""
Trisurf retains explicit connectivity when rendering and calculating ranges.
"""

import numpy as np
import pytest

import ifigure.interactive as interactive
from tests.test_utils import piscope_session


pytestmark = [pytest.mark.full]


def _data(layout):
    if layout == 'xyz':
        x = np.array([0., 2., 2., 0., 1.])
        y = np.array([0., 0., 2., 2., 1.])
        z = np.array([0., 1., 2., 1., 0.5])
        tri = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4]])
        args = (x, y, z)
    else:
        x, y = np.meshgrid(np.arange(3), np.arange(2))
        z = np.array([[0., 1., 0.], [1., 2., 1.]])
        tri = np.array([[0, 1, 3], [1, 4, 3], [1, 2, 5]])
        args = (z,)
    return x, y, z, tri, args


@pytest.mark.parametrize('layout', ['xyz', 'grid'])
@pytest.mark.parametrize('as_list', [False, True])
@pytest.mark.parametrize('shade', ['flat', 'linear'])
def test_trisurf_explicit_connectivity(piscope_session, layout, as_list, shade):
    x, y, z, tri, args = _data(layout)
    viewer = interactive.figure()
    viewer.threed('on')
    obj = viewer.trisurf(tri.tolist() if as_list else tri, *args, shade=shade)
    assert not obj.isempty()
    np.testing.assert_array_equal(obj.getvar('tri'), tri)
    assert obj.get_xrange([None, None]) == [np.min(x), np.max(x)]
    assert obj.get_yrange([None, None]) == [np.min(y), np.max(y)]
    assert obj.get_zrange([None, None]) == [np.min(z), np.max(z)]

    # Verify the geometry sent to GL, not only the stored connectivity. Each
    # explicit mesh omits a triangle that automatic triangulation would add.
    expected = np.column_stack((x.ravel(), y.ravel(), z.ravel()))[tri]
    for regenerate in (False, True):
        if regenerate:
            obj.del_artist(delall=True)
            obj.generate_artist()
        path = obj.session._request(
            ('h', obj.object_path + '._artists[0]._gl_3dpath'))
        vertices = np.column_stack(path[:3])
        np.testing.assert_allclose(vertices[np.asarray(path[4])], expected)


@pytest.mark.parametrize('layout', ['xyz', 'grid'])
def test_trisurf_automatic_connectivity(piscope_session, layout):
    x, y, z, _, args = _data(layout)
    viewer = interactive.figure()
    viewer.threed('on')
    obj = viewer.trisurf(*args)
    assert not obj.isempty()
    path = obj.session._request(
        ('h', obj.object_path + '._artists[0]._gl_3dpath'))
    assert np.shape(path[4]) == (4, 3)
    assert obj.get_xrange([None, None]) == [np.min(x), np.max(x)]
    assert obj.get_yrange([None, None]) == [np.min(y), np.max(y)]

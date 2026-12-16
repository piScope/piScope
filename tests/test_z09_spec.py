"""
Spectrum time-bin requirements and FFT window selection.
"""

import numpy as np
import pytest

import ifigure.interactive as interactive
from ifigure._private.client_protocol import RemoteError
from tests.test_utils import piscope_session


pytestmark = [pytest.mark.full]


@pytest.mark.parametrize('sample_count', [32, 383])
def test_spec_requires_multiple_time_bins(piscope_session, sample_count):
    viewer = interactive.figure()
    signal = np.sin(2 * np.pi * 50 * np.arange(sample_count) / 1000.)
    with pytest.raises(RemoteError, match='spec requires at least two time bins') as error:
        viewer.spec(signal)
    assert error.value.details['type'] == 'ValueError'


@pytest.mark.parametrize('sample_count,options,shape', [
    (384, {}, (129, 2)),
    (32, {'NFFT': 16, 'noverlap': 8}, (9, 3)),
])
def test_spec_valid_time_bins(piscope_session, sample_count, options, shape):
    viewer = interactive.figure()
    signal = np.sin(2 * np.pi * 50 * np.arange(sample_count) / 1000.)
    obj = viewer.spec(signal, **options)
    assert obj is not None
    assert not obj.isempty()
    assert obj.getp('z').shape == shape
    assert (obj.getp('y').size, obj.getp('x').size) == shape


def test_spec_fft_options(piscope_session):
    viewer = interactive.figure()
    sample_rate = 64.
    times = np.arange(32) / sample_rate
    signal = 3. + np.sin(2 * np.pi * 8 * times)
    obj = viewer.spec(times, signal, NFFT=16, noverlap=8, sides='twosided',
                      window='none', detrend='mean', pad_to=32)
    assert not obj.isempty()

    segments = np.array([signal[start:start + 16] for start in (0, 8, 16)]).T
    segments -= segments.mean(axis=0)
    power = np.abs(np.fft.fft(segments, n=32, axis=0))**2 / (sample_rate * 16)
    expected = np.fft.fftshift(power, axes=0)
    np.testing.assert_allclose(obj.getp('z'), expected, atol=1e-14)
    np.testing.assert_allclose(obj.getp('x'), [0.125, 0.25, 0.375])
    np.testing.assert_allclose(obj.getp('y'),
                               np.fft.fftshift(np.fft.fftfreq(32, 1/sample_rate)))

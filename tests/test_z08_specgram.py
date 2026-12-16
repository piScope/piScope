"""
Spectrogram time-bin requirements and FFT window selection.
"""

import numpy as np
import pytest

import ifigure.interactive as interactive
from ifigure._private.client_protocol import RemoteError
from tests.test_utils import piscope_session


pytestmark = [pytest.mark.full]


@pytest.mark.parametrize('sample_count', [32, 383])
def test_specgram_requires_multiple_time_bins(piscope_session, sample_count):
    viewer = interactive.figure()
    signal = np.sin(2 * np.pi * 50 * np.arange(sample_count) / 1000.)
    with pytest.raises(RemoteError, match='specgram requires at least two time bins') as error:
        viewer.specgram(signal, Fs=1000.)
    assert error.value.details['type'] == 'ValueError'


@pytest.mark.parametrize('sample_count,options,shape', [
    (384, {}, (129, 2)),
    (32, {'NFFT': 16, 'noverlap': 8}, (9, 3)),
])
def test_specgram_valid_time_bins(piscope_session, sample_count, options, shape):
    viewer = interactive.figure()
    signal = np.sin(2 * np.pi * 50 * np.arange(sample_count) / 1000.)
    power, freqs, bins, obj = viewer.specgram(signal, Fs=1000., **options)
    assert power.shape == shape
    assert (freqs.size, bins.size) == shape
    assert obj is not None
    assert not obj.isempty()

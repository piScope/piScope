"""
Local process control using PID and start-time identity.
"""

import os
import signal
import subprocess
import sys
import time
from unittest.mock import Mock

import pytest

from ifigure._private import client_process


pytestmark = pytest.mark.skipif(not sys.platform.startswith('linux'),
                                reason='Linux /proc lifecycle checks')


def test_can_signal_and_detect_exit():
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    process = None
    try:
        process = client_process.LocalProcess(
            child.pid, client_process.process_identity(child.pid))
        assert process.is_alive()
        process.send_signal(signal.SIGTERM)
        # Check before wait()/poll(): the child remains an unreaped zombie.
        deadline = time.monotonic() + 5
        while process.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert not process.is_alive()
        child.wait(timeout=5)
        assert not process.is_alive()  # /proc entry is now gone.
        with pytest.raises(ProcessLookupError):
            process.send_signal(signal.SIGTERM)
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        if process is not None:
            process.close()


def test_changed_identity_cannot_be_signalled(monkeypatch):
    identity = client_process.process_identity(os.getpid())
    process = client_process.LocalProcess(os.getpid(), identity)
    kill = Mock()
    monkeypatch.setattr(os, 'kill', kill)
    monkeypatch.setattr(client_process, 'process_identity',
                        Mock(return_value='reused-pid'))
    try:
        with pytest.raises(ProcessLookupError):
            process.send_signal(signal.SIGTERM)
        kill.assert_not_called()
    finally:
        process.close()

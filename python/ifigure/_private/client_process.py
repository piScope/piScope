"""
Retain local process identity independently of the GUI and command connection.
"""

import ctypes
import os
import select
import signal
import sys


def process_identity(pid):
    """
    Read the kernel's process birth identifier, not just a reusable PID.
    """
    if sys.platform.startswith('linux'):
        with open('/proc/{}/stat'.format(pid)) as stream:
            fields = stream.read().rsplit(')', 1)[1].split()
        return fields[19]  # starttime (field 22), after pid and comm
    if sys.platform == 'darwin':
        class BSDInfo(ctypes.Structure):
            _fields_ = [('ids', ctypes.c_uint32 * 12),
                        ('comm', ctypes.c_char * 16),
                        ('name', ctypes.c_char * 32),
                        ('status', ctypes.c_uint32 * 5),
                        ('nice', ctypes.c_int32),
                        ('start_sec', ctypes.c_uint64),
                        ('start_usec', ctypes.c_uint64)]
        info = BSDInfo()
        libproc = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
        libproc.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64,
                                       ctypes.c_void_p, ctypes.c_int]
        libproc.proc_pidinfo.restype = ctypes.c_int
        size = libproc.proc_pidinfo(pid, 3, 0, ctypes.byref(info), ctypes.sizeof(info))
        if size != ctypes.sizeof(info):
            raise ProcessLookupError(pid)
        if info.ids[1] == 5:  # SZOMB: exited, awaiting parent reaping
            raise ProcessLookupError(pid)
        return (info.start_sec, info.start_usec)
    raise NotImplementedError('Local process control supports Linux and macOS')


class LocalProcess:
    def __init__(self, pid, identity):
        self.pid = pid
        self.identity = identity
        self.fd = None
        try:
            if sys.platform.startswith('linux'):
                self.fd = os.pidfd_open(pid)
            if process_identity(pid) != identity:
                raise ProcessLookupError('piScope process identity changed')
        except BaseException:
            self.close()
            raise

    def is_alive(self):
        if self.fd is not None:
            return not select.select([self.fd], [], [], 0)[0]
        try:
            return process_identity(self.pid) == self.identity
        except ProcessLookupError:
            return False

    def send_signal(self, signum):
        if not self.is_alive():
            raise ProcessLookupError('The original piScope process has exited')
        if self.fd is not None:
            signal.pidfd_send_signal(self.fd, signum)
        else:
            # macOS has no pidfd; revalidate the kernel birth time before kill.
            if process_identity(self.pid) != self.identity:
                raise ProcessLookupError('piScope process identity changed')
            os.kill(self.pid, signum)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

"""
External piScope sessions, plotting proxies, and interpreter lifetime policy.
"""

import atexit
import os
import signal as signals
import subprocess
import sys
import tempfile
import threading
import time

from ifigure._private.interactive_common import COMMON_API
from ifigure._private import client_protocol as protocol
from ifigure._private.client_process import LocalProcess
from ifigure._private.client_receiver import Receiver, is_interactive


_PROXY_MARKER = '__ifigure_proxy__'
_selected_session = None
_ever_selected = False
_keep_session = None


def _unwrap_proxy(value, session):
    if isinstance(value, dict):
        if _PROXY_MARKER in value and len(value) == 1:
            return FigureProxy(value[_PROXY_MARKER], session)
        return {key: _unwrap_proxy(item, session) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(_unwrap_proxy(item, session) for item in value)
    if isinstance(value, list):
        return [_unwrap_proxy(item, session) for item in value]
    return value


def _wire_value(value, session):
    if isinstance(value, FigureProxy):
        value.session._check_selected()
        if value.session is not session:
            raise RuntimeError('The plotting handle belongs to another session')
        if session._buffer is not None:
            ref = value._reference
            if (ref['application_id'] != session.application_id or
                    ref['generation'] != session._target_state['generation']):
                raise ValueError('Buffered handle belongs to a replaced project')
        return {_PROXY_MARKER: value._reference}
    if isinstance(value, dict):
        return {key: _wire_value(item, session) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(_wire_value(item, session) for item in value)
    if isinstance(value, list):
        return [_wire_value(item, session) for item in value]
    return value


class FigureProxy:
    def __init__(self, reference, session):
        self._reference = reference
        self.object_path = reference['path']
        self.session = session

    def __repr__(self):
        return 'FigureProxy(%s)' % self.object_path

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)

        def method(*args, **kargs):
            return self.session._command(name, args, kargs, reference=self._reference)
        return method

    def ax_getaxes(self, ipage=None, iaxes=None):
        return self.get_axes(ipage=ipage, iaxes=iaxes)

    def ax_getpage(self, ipage=None):
        return self.get_page(ipage=ipage)


class TargetCapture:
    """
    Receive the GUI target without holding up connection or process control.
    """
    def __init__(self, session):
        self.pending = protocol.PendingRequest()
        self.done = threading.Event()
        self.result = None
        self.error = None
        self.thread = threading.Thread(
            target=self._receive,
            args=(session.host, session.port, session.application_id), daemon=True)
        self.thread.start()

    def _receive(self, host, port, application_id):
        try:
            self.result = protocol.exchange(host, port, ('capture',),
                                            application_id=application_id,
                                            pending=self.pending)
        except Exception as error:
            self.error = error
        finally:
            self.done.set()


class Session:
    def __init__(self, host, port, info, process=None):
        self.host = host
        self.port = port
        self.pid = info['pid']
        self.application_id = info['application_id']
        self.owned = process is not None
        self._process = process
        self._identity = LocalProcess(self.pid, info['process_identity'])
        self._valid = True
        self._receiver = None
        self.execution_timeout = None
        self._targeting = None
        self._target_state = None
        self._capture = None
        self._buffer = None

    @property
    def targeting(self):
        return self._targeting

    def _set_targeting(self, targeting):
        if targeting is None or targeting == self._targeting:
            return
        _validate_targeting(targeting)
        if self._capture is not None:
            self._capture.pending.cancel()
        self._capture = None
        self._target_state = None
        self._targeting = targeting
        if targeting == 'fixed':
            self._capture = TargetCapture(self)

    def _finish_capture(self):
        capture = self._capture
        if capture is not None:
            if not capture.done.wait(self.execution_timeout):
                raise TimeoutError('Waiting for initial piScope target capture')
            self._check_selected()
            if capture.error is not None:
                raise capture.error
            self._target_state = capture.result
            self._capture = None

    def _check_selected(self):
        if not self._valid or _selected_session is not self:
            raise RuntimeError('This piScope session is no longer selected; connect or launch explicitly')

    def _request(self, command):
        self._check_selected()
        self._check_not_buffering()
        try:
            return protocol.exchange(self.host, self.port, command,
                                     application_id=self.application_id,
                                     timeout=self.execution_timeout)
        except protocol.RemoteError as error:
            if 'state' in error.details:
                self._target_state = error.details['state']
            raise

    def _check_not_buffering(self):
        if self._buffer is not None:
            raise RuntimeError('Operation is unavailable inside buffered()')

    def buffered(self):
        """
        Submit supported fixed-target edits together on successful block exit.
        """
        from ifigure._private.client_buffer import Buffer
        self._check_not_buffering()
        if self.targeting != 'fixed':
            raise RuntimeError('buffered() requires fixed targeting')
        return Buffer(self)

    def execute(self, source):
        """
        Run one script in the shared shell, raising on its first unhandled error.
        """
        self._check_not_buffering()
        if not isinstance(source, str):
            raise TypeError('source must be a string')
        self._finish_capture()
        result = self._request(('t', source, self.targeting, self._target_state))
        self._target_state = result['state']
        return result['value']

    def _command(self, name, args, kargs, reference=None):
        self._check_selected()
        if self._buffer is not None:
            return self._buffer.collect(name, args, kargs, reference)
        self._finish_capture()
        kargs = _wire_value(dict(kargs), self)
        args = _wire_value(args, self)
        kargs['_return_proxy'] = True
        kargs['_targeting'] = self.targeting
        kargs['_target_state'] = self._target_state
        if reference is not None:
            kargs['_object_reference'] = reference
        result = self._request(('g', name, args, kargs))
        self._target_state = result['state']
        return _unwrap_proxy(result['value'], self)

    def figures(self):
        """
        Return existing project-root book numbers, including closed books.
        """
        return self._command('figures', (), {})

    def get_figure(self, number):
        """
        Open an existing numbered book without creating one or selecting a default.
        """
        return self._command('get_figure', (number,), {})

    def open(self, filename):
        """
        Replace an unmodified project and invalidate its old plotting handles.
        """
        filename = os.path.abspath(os.path.expanduser(os.fspath(filename)))
        self._finish_capture()
        state = self._request(('open', filename))
        if state is not None:
            self._target_state = state

    def is_alive(self):
        """
        Probe this application's socket identity without waiting for GUI work.
        """
        if not self._valid:
            return False
        try:
            info = _probe(self.host, self.port)
            return info['application_id'] == self.application_id and info['ready']
        except (OSError, protocol.ProtocolError, protocol.RemoteError):
            return False

    def status(self):
        """
        Read application and project information on the GUI thread.
        """
        return self._request(('s',))

    def disconnect(self):
        """
        Relinquish ownership and invalidate handles, leaving piScope running.
        """
        global _selected_session
        self._check_not_buffering()
        if not self._valid:
            return
        if self._capture is not None:
            self._capture.pending.cancel()
            self._capture = None
        if self._receiver is not None:
            try:
                protocol.exchange(self.host, self.port, ('u', self._receiver.token),
                                  application_id=self.application_id,
                                  timeout=protocol.CONNECT_TIMEOUT)
            except (OSError, protocol.ProtocolError, protocol.RemoteError):
                pass
            finally:
                self._receiver.close()
                self._receiver = None
        self._valid = False
        self.owned = False
        self._identity.close()
        if self._process is not None:
            # Reap our child if it exits later, without retaining shutdown ownership.
            threading.Thread(target=self._process.wait, daemon=True).start()
            self._process = None
        if _selected_session is self:
            _selected_session = None

    def quit(self, force=False):
        """
        Close through piScope's shutdown path; force permits discarding unsaved work.
        """
        self._check_selected()
        if not self.owned and not force:
            raise RuntimeError('Attached application: use quit(force=True) to close it')
        self._request(('q', bool(force)))
        # The reply acknowledges acceptance; wait for actual process termination.
        while self._identity.is_alive():
            time.sleep(0.05)
        if self._process is not None:
            self._process.wait()
        self.disconnect()

    def kill(self, signal=None):
        """
        Signal the retained local process identity without contacting the GUI.
        """
        self._check_selected()
        self._check_not_buffering()
        signum = signals.SIGKILL if signal is None else signal
        try:
            self._identity.send_signal(signum)
        except ProcessLookupError:
            self.disconnect()
            return
        if signum == signals.SIGKILL:
            while self._identity.is_alive():
                time.sleep(0.01)
        if not self._identity.is_alive():
            if self._process is not None:
                self._process.wait()
            self.disconnect()


def _probe(host, port):
    return protocol.exchange(host, port, ('c',), timeout=protocol.CONNECT_TIMEOUT)


def _validate_targeting(targeting):
    if targeting not in (None, 'gui', 'fixed'):
        raise ValueError("targeting must be 'gui' or 'fixed'")


def _select(host, port, info, process=None, targeting=None):
    global _selected_session, _ever_selected, _keep_session
    if not info['ready']:
        raise RuntimeError('piScope has not finished starting')
    previous = _selected_session
    if previous is not None and previous.application_id == info['application_id']:
        previous._set_targeting(targeting)
        return previous
    session = Session(host, port, info, process=process)
    try:
        if is_interactive():
            receiver = Receiver()
            session._receiver = receiver
            ip, receiver_port = receiver.server_address
            protocol.exchange(host, port, ('r', ip, receiver_port, receiver.token),
                              application_id=session.application_id,
                              timeout=protocol.CONNECT_TIMEOUT)
    except BaseException:
        session.disconnect()
        raise
    if previous is not None:
        previous.disconnect()
    _selected_session = session
    _ever_selected = True
    if session._receiver is not None:
        session._receiver.activate()
    if _keep_session is None:
        _keep_session = not is_interactive()
    session._set_targeting(targeting or ('gui' if is_interactive() else 'fixed'))
    return session


def launch(filename=None, *, exe=None, targeting=None):
    """
    Start a local piScope application and select an owned session.
    """
    if _selected_session is not None:
        _selected_session._check_not_buffering()
    _validate_targeting(targeting)
    command = [sys.executable if exe is None else exe, '-m', 'ifigure', '-s', '-q', '-n']
    if filename is not None:
        filename = os.path.abspath(os.path.expanduser(os.fspath(filename)))
        if not os.path.isfile(filename):
            raise FileNotFoundError(filename)
        command.append(filename)
    with tempfile.NamedTemporaryFile() as log:
        with open(log.name) as reader:
            # Keep command-runner process-group cleanup separate from ownership.
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=subprocess.STDOUT,
                                       start_new_session=True)
            deadline = time.monotonic() + 30
            port = None
            try:
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise RuntimeError('piScope exited during startup: ' + reader.read())
                    if port is None:
                        line = reader.readline()
                        if line.startswith('starting server:'):
                            _, host, port, pid = line.strip().split(':')
                            port = int(port)
                    else:
                        info = _probe(host, port)
                        if info['ready']:
                            if info['pid'] != process.pid:
                                raise protocol.ProtocolError('Unexpected launch process identity')
                            return _select(host, port, info, process=process,
                                           targeting=targeting)
                    time.sleep(0.05)
                raise TimeoutError('piScope did not become ready within 30 seconds')
            except BaseException:
                process.kill()
                process.wait()
                raise


def connect(port, host='localhost', *, targeting=None):
    """
    Select an existing local piScope application without taking ownership.
    """
    if _selected_session is not None:
        _selected_session._check_not_buffering()
    _validate_targeting(targeting)
    if host not in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('Client sessions currently support local piScope applications only')
    return _select(host, port, _probe(host, port), targeting=targeting)


def _ensure_connection():
    if _selected_session is None:
        if _ever_selected:
            raise RuntimeError('No selected piScope session; connect or launch explicitly')
        return launch()
    return _selected_session


def execute(source):
    """
    Execute one recorded script in piScope's shared shell namespace.
    """
    return _ensure_connection().execute(source)


def _send_message(command, *args, **kargs):
    return _ensure_connection()._command(command, args, kargs)


for name in COMMON_API:
    def command(*args, _name=name, **kargs):
        return _send_message(_name, *args, **kargs)
    globals()[name] = command


def figure(*args, **kargs):
    global _keep_session
    if 'keep_session' in kargs:
        _keep_session = bool(kargs.pop('keep_session'))
    return _send_message('figure', *args, **kargs)


def aviewer(*args):
    return _send_message('aviewer', *args)


def quit(force=False):
    return _ensure_connection().quit(force=force)


def shutdown():
    """
    Legacy cleanup entry point: kill an owned application, otherwise disconnect.
    """
    if _selected_session is not None:
        if _selected_session.owned:
            _selected_session.kill()
        else:
            _selected_session.disconnect()


def detach():
    if _selected_session is not None:
        _selected_session.disconnect()


def get(*args, **kargs):
    return _send_message('get_shellvar', *args, **kargs)


def put(*args, **kargs):
    return _send_message('put_shellvar', *args, **kargs)


def check_connection():
    return _selected_session is not None and _selected_session.is_alive()


def _cleanup():
    if _selected_session is None:
        return
    if _selected_session.owned and not _keep_session:
        _selected_session.kill()
    else:
        _selected_session.disconnect()


atexit.register(_cleanup)

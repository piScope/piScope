"""
Wire messages shared by the external client and piScope's socket server.
"""

import binascii
import pickle
import socket
import threading
import traceback


PROTOCOL = 'piscope'
VERSION = 3
CONNECT_TIMEOUT = 2.0


class ProtocolError(RuntimeError):
    pass


class RemoteError(RuntimeError):
    def __init__(self, details):
        self.details = details
        super().__init__('{type} in {command}: {message}'.format(**details))


class OutcomeUnknown(ConnectionError):
    """
    A submitted request lost its reply and must not be retried automatically.
    """


class ExecutionFailure(Exception):
    """
    Carry serializable error details and the last confirmed target state.
    """
    def __init__(self, details, state):
        self.details = dict(details, state=state)
        super().__init__(details['message'])


def error_details(error, command, index=None):
    details = dict(type=type(error).__name__, message=str(error),
                   command=command, traceback=traceback.format_exc())
    if index is not None:
        details['index'] = index
    return details


def command_name(command):
    if not isinstance(command, (tuple, list)) or not command:
        return None
    if command and command[0] in ('f', 'g') and len(command) > 1:
        return command[1]
    return command[0] if command else None


def reply(application_id, result=None, error=None, command=None):
    details = None
    if error is not None:
        details = (error.details if isinstance(error, ExecutionFailure) else
                   error_details(error, command_name(command)))
    return dict(protocol=PROTOCOL, version=VERSION,
                application_id=application_id, ok=error is None,
                result=result, error=details)


def encode(value):
    return binascii.b2a_hex(pickle.dumps(value)) + b'\n'


def decode(data):
    return pickle.loads(binascii.a2b_hex(data.strip()))


def validate(message):
    if not isinstance(message, dict) or message.get('protocol') != PROTOCOL:
        raise ProtocolError('The endpoint does not speak the piScope protocol')
    if message.get('version') != VERSION:
        raise ProtocolError('Unsupported piScope protocol version')


def encode_reply(response, command):
    try:
        return encode(response)
    except Exception as error:
        return encode(reply(response['application_id'], error=error,
                            command=command))


class PendingRequest:
    """
    Allow local cancellation of a background request's socket wait.
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._socket = None
        self._cancelled = False

    def attach(self, sock):
        with self._lock:
            if self._cancelled:
                raise ConnectionAbortedError('Request cancelled')
            self._socket = sock

    def detach(self):
        with self._lock:
            self._socket = None

    def cancel(self):
        with self._lock:
            self._cancelled = True
            if self._socket is not None:
                try:
                    self._socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


def exchange(host, port, command, application_id=None, timeout=None, pending=None):
    """
    Send once, closing both socket references even when waiting is interrupted.
    """
    request = dict(protocol=PROTOCOL, version=VERSION,
                   application_id=application_id, command=command)
    data = encode(request)
    with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT) as sock:
        sock.settimeout(timeout)
        try:
            if pending is not None:
                pending.attach(sock)
            sock.sendall(data)
            with sock.makefile('rb') as stream:
                response_data = stream.readline()
            if not response_data:
                raise EOFError('piScope closed the connection without a reply')
        except (OSError, EOFError) as error:
            raise OutcomeUnknown(
                'The request may have executed; its reply was lost. '
                'No retry was submitted.') from error
        finally:
            if pending is not None:
                pending.detach()
    try:
        response = decode(response_data)
    except Exception as error:
        raise ProtocolError('Invalid piScope reply') from error
    validate(response)
    if not {'application_id', 'ok', 'result', 'error'}.issubset(response):
        raise ProtocolError('Incomplete piScope reply')
    if application_id is not None and response['application_id'] != application_id:
        raise ProtocolError('The endpoint belongs to a different piScope application')
    if not response['ok']:
        raise RemoteError(response['error'])
    return response['result']

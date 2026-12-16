"""
Wire messages shared by the external client and piScope's socket server.
"""

import binascii
import pickle
import socket
import traceback


PROTOCOL = 'piscope'
VERSION = 1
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


def command_name(command):
    if not isinstance(command, (tuple, list)) or not command:
        return None
    if command and command[0] in ('f', 'g') and len(command) > 1:
        return command[1]
    return command[0] if command else None


def reply(application_id, result=None, error=None, command=None):
    details = None
    if error is not None:
        details = dict(type=type(error).__name__, message=str(error),
                       command=command_name(command),
                       traceback=traceback.format_exc())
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


def exchange(host, port, command, application_id=None, timeout=None):
    """
    Send once, closing both socket references even when waiting is interrupted.
    """
    request = dict(protocol=PROTOCOL, version=VERSION,
                   application_id=application_id, command=command)
    data = encode(request)
    with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT) as sock:
        sock.settimeout(timeout)
        try:
            sock.sendall(data)
            with sock.makefile('rb') as stream:
                response_data = stream.readline()
            if not response_data:
                raise EOFError('piScope closed the connection without a reply')
        except (OSError, EOFError) as error:
            raise OutcomeUnknown(
                'The request may have executed; its reply was lost. '
                'No retry was submitted.') from error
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

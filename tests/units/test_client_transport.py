"""
Exercise transport failure boundaries without constructing a GUI application.
"""

import queue
import socket
import threading
from types import SimpleNamespace

import pytest

import ifigure.events
from ifigure import server
from ifigure._private import client_protocol as protocol


@pytest.fixture
def endpoint(monkeypatch):
    def post(proj, command, responses):
        responses.put(protocol.reply(server._APPLICATION_ID, result=command[1]))

    monkeypatch.setattr(ifigure.events, 'SendRemoteCommandEvent', post)
    instance = server.ThreadedTCPServer(('127.0.0.1', 0), server.ThreadedTCPRequestHandler)
    instance.app = SimpleNamespace(proj=object())
    instance.ready.set()
    thread = threading.Thread(target=instance.serve_forever)
    thread.start()
    try:
        yield instance
    finally:
        instance.stopping.set()
        instance.shutdown()
        instance.server_close()
        thread.join()


def call(endpoint, command, application_id=server._APPLICATION_ID):
    return protocol.exchange(*endpoint.server_address, command,
                             application_id=application_id, timeout=2)


def test_probe_bypasses_readiness_and_execution_lock(endpoint):
    endpoint.ready.clear()
    with endpoint.command_lock:
        info = call(endpoint, ('c',), application_id=None)
    assert info['ready'] is False
    assert info['application_id'] == server._APPLICATION_ID


def test_wrong_version_and_stale_identity_do_not_dispatch(endpoint, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('Invalid request reached GUI dispatch')

    monkeypatch.setattr(ifigure.events, 'SendRemoteCommandEvent', unexpected)
    with socket.create_connection(endpoint.server_address, timeout=2) as sock:
        request = dict(protocol=protocol.PROTOCOL, version=protocol.VERSION + 1,
                       application_id=server._APPLICATION_ID, command=('x',))
        sock.sendall(protocol.encode(request))
        with sock.makefile('rb') as stream:
            result = protocol.decode(stream.readline())
    assert result['ok'] is False
    assert result['error']['type'] == 'ProtocolError'
    with pytest.raises(protocol.ProtocolError, match='different piScope'):
        call(endpoint, ('x',), application_id='an-old-application')


def test_event_post_failure_releases_lock(endpoint, monkeypatch):
    original = ifigure.events.SendRemoteCommandEvent
    def fail_post(*args, **kwargs):
        raise RuntimeError('event posting failed')

    monkeypatch.setattr(ifigure.events, 'SendRemoteCommandEvent', fail_post)
    with pytest.raises(protocol.RemoteError, match='event posting failed'):
        call(endpoint, ('x', 1))
    monkeypatch.setattr(ifigure.events, 'SendRemoteCommandEvent', original)
    assert call(endpoint, ('x', 2)) == 2


def test_unserializable_reply_is_error_then_next_request_works(endpoint, monkeypatch):
    original = ifigure.events.SendRemoteCommandEvent
    def unpicklable(proj, command, responses):
        responses.put(protocol.reply(server._APPLICATION_ID, result=lambda: None))

    monkeypatch.setattr(ifigure.events, 'SendRemoteCommandEvent', unpicklable)
    with pytest.raises(protocol.RemoteError) as failure:
        call(endpoint, ('x', 1))
    assert failure.value.details['command'] == 'x'
    monkeypatch.setattr(ifigure.events, 'SendRemoteCommandEvent', original)
    assert call(endpoint, ('x', None)) is None


def test_abandoned_request_keeps_lock_and_cannot_supply_next_reply(endpoint, monkeypatch):
    posted = queue.Queue()
    def post(proj, command, responses):
        posted.put((command, responses))

    monkeypatch.setattr(ifigure.events, 'SendRemoteCommandEvent', post)
    with socket.create_connection(endpoint.server_address, timeout=2) as sock:
        sock.sendall(protocol.encode(dict(
            protocol=protocol.PROTOCOL, version=protocol.VERSION,
            application_id=server._APPLICATION_ID, command=('x', 'abandoned'))))
        first_command, first_responses = posted.get(timeout=2)
    assert first_command == ('x', 'abandoned')
    assert endpoint.command_lock.locked()

    received = queue.Queue()
    thread = threading.Thread(target=lambda: received.put(call(endpoint, ('x', 'second'))))
    thread.start()
    try:
        with pytest.raises(queue.Empty):
            posted.get(timeout=0.1)
        first_responses.put(protocol.reply(server._APPLICATION_ID, result='first result'))
        second_command, second_responses = posted.get(timeout=2)
        assert second_command == ('x', 'second')
        second_responses.put(protocol.reply(server._APPLICATION_ID, result='second result'))
        assert received.get(timeout=2) == 'second result'
    finally:
        thread.join(timeout=3)


def test_interrupt_closes_socket_even_with_retained_traceback(run_isolated_python):
    run_isolated_python("""
import os
import signal
import socket
import threading
from ifigure._private import client_protocol as protocol

listener = socket.socket()
listener.bind(('127.0.0.1', 0))
listener.listen()
peer_eof = []
def peer():
    conn, _ = listener.accept()
    with conn:
        conn.settimeout(2)
        conn.recv(4096)
        os.kill(os.getpid(), signal.SIGINT)
        peer_eof.append(conn.recv(4096) == b'')
thread = threading.Thread(target=peer)
thread.start()
try:
    protocol.exchange(*listener.getsockname(), ('c',))
except KeyboardInterrupt as error:
    retained_traceback = error.__traceback__
else:
    raise AssertionError('interrupt did not return control')
thread.join(3)
listener.close()
assert peer_eof == [True]
""")


@pytest.mark.parametrize('response_kind', ['wrong_service', 'dropped', 'timeout'])
def test_wrong_service_or_lost_reply_is_not_retried(response_kind):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen()
    listener.settimeout(2)
    release = threading.Event()
    requests = []

    def peer():
        conn, _ = listener.accept()
        with conn:
            with conn.makefile('rb') as stream:
                requests.append(protocol.decode(stream.readline()))
            if response_kind == 'wrong_service':
                conn.sendall(protocol.encode({'service': 'another application'}))
            elif response_kind == 'timeout':
                release.wait(2)

    thread = threading.Thread(target=peer)
    thread.start()
    expected = protocol.ProtocolError if response_kind == 'wrong_service' else protocol.OutcomeUnknown
    try:
        with pytest.raises(expected):
            protocol.exchange(*listener.getsockname(), ('x',), timeout=0.1)
    finally:
        release.set()
        thread.join(3)
        listener.close()
    assert len(requests) == 1


def test_shutdown_releases_waiting_handler(endpoint, monkeypatch):
    posted = threading.Event()
    def post(*args, **kwargs):
        posted.set()

    monkeypatch.setattr(ifigure.events, 'SendRemoteCommandEvent', post)
    errors = queue.Queue()
    def request():
        try:
            call(endpoint, ('x',))
        except protocol.RemoteError as error:
            errors.put(error)

    thread = threading.Thread(target=request)
    thread.start()
    assert posted.wait(2)
    endpoint.stopping.set()
    assert 'closed before completing' in str(errors.get(timeout=2))
    thread.join(2)
    assert not thread.is_alive()
    assert not endpoint.command_lock.locked()
    with pytest.raises(protocol.RemoteError, match='not ready'):
        call(endpoint, ('x',))


def test_receiver_tokens_and_registration_bypass_gui_lock(endpoint):
    with endpoint.command_lock:
        call(endpoint, ('r', '127.0.0.1', 1234, 'old'))
        call(endpoint, ('r', '127.0.0.1', 5678, 'new'))
        call(endpoint, ('u', 'old'))
        assert endpoint.receiver == ('127.0.0.1', 5678, 'new')
        call(endpoint, ('u', 'new'))
        assert endpoint.receiver is None


def test_mismatched_process_identity_cannot_be_signalled():
    import os
    from ifigure._private.client_process import LocalProcess

    with pytest.raises(ProcessLookupError):
        LocalProcess(os.getpid(), 'not-this-process')

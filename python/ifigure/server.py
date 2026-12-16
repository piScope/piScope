
'''
    server thread for ifigure.
    accept connection from remote host and
    receive plotting command

    message for communication between clients

    the first charactor determines the command

     'c' : check connection
     't' : execute command in string
           ex.  'tplot(range(10))' : execute plot(range(10))
     'f' : execute command with args and kargs written in file
           ex.  'fplot:xxxxxxxx'  : read (args, kargs) using pickle
                 from xxxxxxxx and execute plot(*args, **kargs)

    history
       2012.12.01  v 0.1

'''


import logging
import os
import queue
import socket
import socketserver
import sys
import threading
import uuid

import wx
import ifigure.events
from ifigure._private import client_protocol as protocol
from ifigure._private.client_process import process_identity
from ifigure.utils.cbook import pick_unused_port


_APPLICATION_ID = uuid.uuid4().hex


class ThreadedTCPRequestHandler(socketserver.BaseRequestHandler):
    def handle(self):
        command = None
        try:
            with self.request.makefile('rb') as stream:
                data = protocol.decode(stream.readline())
            protocol.validate(data)
            command = data['command']
            if command[0] == 'c':
                result = dict(application_id=_APPLICATION_ID, pid=os.getpid(),
                              process_identity=process_identity(os.getpid()),
                              ready=self.server.ready.is_set() and
                              not self.server.stopping.is_set())
                response = protocol.reply(_APPLICATION_ID, result=result)
            else:
                if data['application_id'] != _APPLICATION_ID:
                    raise protocol.ProtocolError('Stale piScope application identity')
                if command[0] in ('r', 'u'):
                    with self.server.receiver_lock:
                        if command[0] == 'r':
                            self.server.receiver = (command[1], command[2], command[3])
                        elif (self.server.receiver is not None and
                              self.server.receiver[2] == command[1]):
                            self.server.receiver = None
                    response = protocol.reply(_APPLICATION_ID)
                else:
                    response = self.dispatch(command)
        except Exception as error:
            response = protocol.reply(_APPLICATION_ID, error=error, command=command)
        try:
            self.request.sendall(protocol.encode_reply(response, command))
        except OSError:
            # The caller may have interrupted waiting; never replay the command.
            pass
        finally:
            if command and command[0] == 'q' and response['ok']:
                # Reply before closing wx; a lost reply does not cancel accepted quit.
                self.server.stopping.set()
                wx.CallAfter(self.server.app.close_from_client)

    def dispatch(self, command):
        with self.server.command_lock:
            if not self.server.ready.is_set() or self.server.stopping.is_set():
                raise RuntimeError('piScope is not ready for commands')
            responses = queue.Queue()
            ifigure.events.SendRemoteCommandEvent(
                self.server.app, command=command, responses=responses)
            # Client disconnect does not end GUI execution or release the lock.
            while True:
                try:
                    response = responses.get(timeout=0.1)
                    if command[0] == 'q' and response['ok']:
                        self.server.stopping.set()
                    return response
                except queue.Empty:
                    if self.server.stopping.is_set():
                        raise RuntimeError('piScope closed before completing the request')


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True

    def __init__(self, *args, **kwargs):
        self.command_lock = threading.Lock()
        self.ready = threading.Event()
        self.stopping = threading.Event()
        self.app = None
        self.receiver_lock = threading.Lock()
        self.receiver = None
        super().__init__(*args, **kwargs)


class Server(object):
    HOST = ''
    PORT = None
    server = None

    records = []

    def start(self, host=None):
        on, server, HOST, PORT = self.info()
        if server is not None:
            print(('server has already started', HOST, PORT, server))
            return

        if host is None:
            HOST = 'localhost'
        else:
            HOST = host
        PORT = pick_unused_port()

        server = ThreadedTCPServer((HOST, PORT), ThreadedTCPRequestHandler)
        server.request_queue_size = 1
        ip, port = server.server_address

        print(''.join(('starting server:', HOST, ':', str(PORT), ':', str(os.getpid()))))
        sys.stdout.flush()

        # Start a thread with the server -- that thread will then start one
        # more thread for each request
        server_thread = threading.Thread(target=server.serve_forever)
        # Exit the server thread when the main thread terminates
        server_thread.daemon = True
        server_thread.start()

        Server.server = server
        Server.HOST = HOST
        Server.PORT = PORT

    def stop(self):
        on, server, HOST, PORT = self.info()
        server = Server.server
        if server is not None:
            print('shutting donw server')
            server.stopping.set()
            server.shutdown()
            server.server_close()
            server = None
        else:
            print('no server is running')

        Server.server = None

    def info(self):
        server = Server.server
        HOST = Server.HOST
        PORT = Server.PORT
        return server is not None, server, HOST, PORT

    def process(self, command):
        from ifigure._private.client_execution import remote_execution
        with remote_execution():
            return self._process(command)

    def _process(self, command):
        from copy import deepcopy
        import ifigure.interactive
        from ifigure._private.client_target import (
            Targets, dispatch, dispatch_batch, reconcile_pending)
        from ifigure._private.client_execution import ScriptContext

        Server.records.append(command)

        logging.basicConfig(level=logging.DEBUG)
        ctype = command[0]
        shell = wx.GetApp().TopWindow.shell
        targets = Targets(wx.GetApp().TopWindow, _APPLICATION_ID)

        if ctype == 's':
            app = wx.GetApp().TopWindow
            ret = dict(application_id=_APPLICATION_ID, pid=os.getpid(),
                       project=app.proj.get_full_path(),
                       filename=app.proj.getvar('filename'),
                       modified=not app.proj.get_saved())

        elif ctype == 'q':
            app = wx.GetApp().TopWindow
            if not command[1] and not app.proj.get_saved():
                raise RuntimeError('Project has unsaved changes; use quit(force=True)')
            ret = None

        elif ctype == 't':  # execute text
            mode, state = command[2:] if len(command) > 2 else ('gui', None)
            with ScriptContext(targets, mode, state) as context:
                record = shell.execute_text_recorded(command[1])
            if record['error'] is not None:
                raise protocol.ExecutionFailure(record['error'], context.state)
            ret = dict(value='ok', state=targets.layout(context.state))
            if len(command) == 2:
                ret = 'ok'

        elif ctype == 'batch':
            ret = dispatch_batch(targets, command[1], command[2])

        elif ctype == 'capture':
            ret = targets.capture()

        elif ctype == 'open':
            ret = targets.open(command[1])

        elif ctype in ('f', 'g'):
            kwargs = dict(command[3])
            session_call = '_targeting' in kwargs
            mode = kwargs.pop('_targeting', 'gui')
            state = kwargs.pop('_target_state', None)
            reference = kwargs.pop('_object_reference', None)
            return_proxy = kwargs.pop('_return_proxy', False)
            candidate = deepcopy(state)
            try:
                value, candidate = dispatch(targets, command[1], command[2], kwargs,
                                            mode, candidate, reference)
            except Exception as error:
                if state is not None:
                    reconcile_pending(state, candidate)
                    raise protocol.ExecutionFailure(
                        protocol.error_details(error, command[1]), state) from error
                raise
            state = candidate
            ret = targets.encode(value) if return_proxy else value
            if ctype == 'f':
                ret = None
            if session_call:
                ret = dict(value=ret, state=targets.layout(state))

        elif ctype == 'h':
            ret = eval(command[1], globals(), shell.lvar)

        else:
            raise ValueError('Unknown remote command: ' + str(ctype))
        return ret

    def export_data(self, data, data_type='data'):
        server = Server.server
        if server is None:
            return
        with server.receiver_lock:
            receiver = server.receiver
        if receiver is None:
            return
        host, port, token = receiver
        try:
            message = protocol.encode(dict(type=data_type, data=data, token=token))
            with socket.create_connection((host, port), timeout=2) as sock:
                sock.sendall(message)
        except Exception:
            # Export into the internal shell must survive a dead external receiver.
            with server.receiver_lock:
                if server.receiver == receiver:
                    server.receiver = None
            logging.exception('piScope external receiver delivery failed')

    def export_message(self, data):
        self.export_data(data, data_type='msg')

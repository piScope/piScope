"""
Optional interactive notifications; scripts never register a receiver.
"""

import builtins
import os
import queue
import signal
import socketserver
import sys
import threading
import uuid

from ifigure._private import client_protocol as protocol


def interactive_shell():
    getter = getattr(builtins, 'get_ipython', None)
    return getter() if getter is not None else None


def is_interactive():
    return (interactive_shell() is not None or hasattr(sys, 'ps1') or
            hasattr(sys, 'ps2') or bool(sys.flags.interactive))


class ReceiverHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(2)
        try:
            with self.request.makefile('rb') as stream:
                message = protocol.decode(stream.readline())
            if message['token'] != self.server.token:
                return
            self.server.enqueue(message)
        except (OSError, EOFError):
            return


class Receiver(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(('127.0.0.1', 0), ReceiverHandler)
        self.token = uuid.uuid4().hex
        self.messages = queue.Queue()
        self.closed = False
        self.active = False
        self.shell = interactive_shell()
        self.kernel = getattr(self.shell, 'kernel', None)
        self.previous_signal = None
        self.notification_lock = threading.Lock()
        if self.kernel is None:
            if threading.current_thread() is not threading.main_thread():
                self.server_close()
                raise RuntimeError('Connect an interactive receiver from the main thread')
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()

    def activate(self):
        if self.kernel is None:
            self.previous_signal = signal.signal(signal.SIGUSR1, self.drain)
        self.active = True
        self.drain()

    def enqueue(self, message):
        with self.notification_lock:
            if self.closed:
                return
            self.messages.put(message)
            if not self.active:
                return
            if self.kernel is not None:
                self.kernel.io_loop.add_callback(self.drain)
            else:
                os.kill(os.getpid(), signal.SIGUSR1)

    def drain(self, *unused):
        if self.closed:
            return
        namespace = self.shell.user_ns if self.shell is not None else vars(sys.modules['__main__'])
        while True:
            try:
                message = self.messages.get_nowait()
            except queue.Empty:
                return
            if message['type'] == 'data':
                values = message['data'][0]
                namespace.update(values)
                text = ', '.join(values) + ' received from piScope'
            else:
                text = str(message['data'])
            if self.kernel is not None:
                print(text, flush=True)
            elif self.shell is not None:
                from prompt_toolkit import print_formatted_text
                print_formatted_text(text)
            else:
                self.print_at_prompt(text)

    def print_at_prompt(self, text):
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            print(text, flush=True)
            return
        # Prompt support is imported only for a connected ordinary CPython REPL.
        import readline
        buffer = readline.get_line_buffer()
        pyrepl = sys.modules.get('_pyrepl.readline')
        if pyrepl is not None and pyrepl._wrapper.reader is not None:
            buffer = pyrepl._wrapper.reader.get_unicode()
        sys.stdout.write('\r\033[2K' + text + '\n' + str(getattr(sys, 'ps1', '>>> ')) + buffer)
        sys.stdout.flush()

    def close(self):
        with self.notification_lock:
            self.closed = True
        self.shutdown()
        self.server_close()
        self.thread.join()
        if self.previous_signal is not None:
            signal.signal(signal.SIGUSR1, self.previous_signal)

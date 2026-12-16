"""
Scope synchronous remote execution without changing ordinary GUI commands.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps


remote_errors = ContextVar('piscope_remote_errors', default=False)
script_context = ContextVar('piscope_script_context', default=None)


@contextmanager
def remote_execution():
    token = remote_errors.set(True)
    try:
        yield
    finally:
        remote_errors.reset(token)


def script_command(method):
    @wraps(method)
    def call(*args, **kwargs):
        context = script_context.get()
        if context is not None:
            return context.call(method.__name__, args, kwargs)
        return method(*args, **kwargs)
    return call


def script_viewer_command(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        context = script_context.get()
        if context is not None:
            return context.call(method.__name__, args, kwargs, viewer=self)
        return method(self, *args, **kwargs)
    return call


class ScriptContext:
    def __init__(self, targets, mode, state):
        self.targets = targets
        self.mode = mode
        self.state = state if state is not None else targets.empty_state()

    def call(self, name, args, kwargs, viewer=None):
        from ifigure._private.client_target import dispatch, reconcile_pending
        # Disable routing during dispatch, including viewer selection helpers.
        token = script_context.set(None)
        candidate = deepcopy(self.state)
        try:
            reference = None if viewer is None else self.targets.reference(viewer.book, 'viewer')
            value, self.state = dispatch(self.targets, name,
                                        self.targets.encode(args),
                                        self.targets.encode(kwargs),
                                        self.mode, candidate, reference)
            return value
        except Exception:
            reconcile_pending(self.state, candidate)
            raise
        finally:
            script_context.reset(token)

    def __enter__(self):
        self.token = script_context.set(self)
        return self

    def __exit__(self, *exc):
        script_context.reset(self.token)

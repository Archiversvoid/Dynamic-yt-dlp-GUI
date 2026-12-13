"""Tiny messages from deep inside the yt-dlp calls up to the screen ("deno is solving a JS puzzle", "Cookies are in use").

The code that runs a fetch on a worker thread registers a callback for THAT thread (set_callback); the layers below call emit(kind)
without knowing who listens. A thread that registered nothing is simply ignored.
"""
import threading

_local = threading.local()


def set_callback(fn):
    _local.cb = fn


def current():
    return getattr(_local, "cb", None)


def active():
    return current() is not None


def emit(kind, cb=None):
    cb = cb or current()
    if cb is None:
        return
    try:
        cb(kind)
    except Exception:
        pass


class _Logger:
    """A logger for yt-dlp's Python API (the pip package, i.e. runs from source) that only listens for the JS-challenge message."""
    def __init__(self, cb):
        self.cb = cb

    def _look(self, msg):
        if "solving js challenge" in str(msg).lower():
            emit("deno", self.cb)

    debug = info = _look

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


def logger():
    """A yt-dlp logger bound to the CURRENT thread's callback (None if there is none)."""
    cb = current()
    return _Logger(cb) if cb is not None else None

"""Offline replay guard.

run.py --offline puts this folder first on PYTHONPATH, so every Python process the replay starts
(the stages, the build and the publish check) loads it before anything else. tests/build_seed.py uses
SENTINEL_REPLAY_NOW alone to pin the clock:

  SENTINEL_OFFLINE=1        every outbound network call fails at once with an OSError, and the attempt is
                            appended to the file named by SENTINEL_OFFLINE_LOG, so run.py can report it.
                            Connections to this machine are not blocked. time.sleep returns at once, so the
                            retry back-offs of the blocked calls cost nothing.
  SENTINEL_REPLAY_NOW=<iso> datetime.now() / utcnow() / today() answer that moment, so a replay of a stored
                            sweep gives the same ages and the same week whatever day it runs on.

It changes no engine code. Without those two variables it does nothing.
"""
import os

if os.environ.get("SENTINEL_OFFLINE") == "1":
    import socket as _socket

    _LOG = os.environ.get("SENTINEL_OFFLINE_LOG")
    _LOCAL = {"127.0.0.1", "::1", "localhost"}

    def _note(what):
        if _LOG:
            try:
                with open(_LOG, "a", encoding="utf-8") as fh:
                    fh.write(what + "\n")
            except OSError:
                pass

    def _host(addr):
        return addr[0] if isinstance(addr, tuple) and addr else str(addr)

    _real_connect, _real_connect_ex = _socket.socket.connect, _socket.socket.connect_ex

    def _connect(self, addr):
        if self.family != getattr(_socket, "AF_UNIX", -1) and _host(addr) not in _LOCAL:
            _note(f"connect {_host(addr)}")
            raise OSError("sentinel offline replay: network access is blocked")
        return _real_connect(self, addr)

    def _connect_ex(self, addr):
        if self.family != getattr(_socket, "AF_UNIX", -1) and _host(addr) not in _LOCAL:
            _note(f"connect {_host(addr)}")
            return 101   # ENETUNREACH
        return _real_connect_ex(self, addr)

    _real_gai = _socket.getaddrinfo

    def _getaddrinfo(host, *a, **k):
        if host not in _LOCAL and host not in (None, ""):
            _note(f"resolve {host}")
            raise _socket.gaierror("sentinel offline replay: network access is blocked")
        return _real_gai(host, *a, **k)

    _socket.socket.connect, _socket.socket.connect_ex, _socket.getaddrinfo = _connect, _connect_ex, _getaddrinfo

    # a blocked call is retried with a back-off (seconds to a minute in all); there is nothing to wait for
    import time as _time
    _time.sleep = lambda *_a, **_k: None

_now = os.environ.get("SENTINEL_REPLAY_NOW")
if _now:
    import datetime as _dt

    _fixed = _dt.datetime.fromisoformat(_now)
    if _fixed.tzinfo is None:
        _fixed = _fixed.replace(tzinfo=_dt.timezone.utc)
    _Real = _dt.datetime

    def _as(cls, moment):
        return cls(moment.year, moment.month, moment.day, moment.hour, moment.minute,
                   moment.second, moment.microsecond, moment.tzinfo)

    class _Frozen(_Real):
        @classmethod
        def now(cls, tz=None):
            return _as(cls, _fixed.astimezone(tz) if tz else _fixed.astimezone().replace(tzinfo=None))

        @classmethod
        def utcnow(cls):
            return _as(cls, _fixed.astimezone(_dt.timezone.utc).replace(tzinfo=None))

        @classmethod
        def today(cls):
            return cls.now()

    _dt.datetime = _Frozen

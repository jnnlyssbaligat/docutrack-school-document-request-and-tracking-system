"""
Storage for the front end: one JSON file (data/store.json) plus uploaded files in media/.

BACKEND: this module and portal/seed.py are replaced by Django models. Nothing outside
portal/services.py talks to the store, so only services.py needs to be rewritten.
"""
import json
import os
import threading
from contextlib import contextmanager

from django.conf import settings

_lock = threading.RLock()
_cache = {"data": None, "mtime": None}


def _path():
    return settings.DATA_DIR / "store.json"


def _load():
    p = _path()
    if not p.exists():
        from . import seed
        seed.build()
    mtime = p.stat().st_mtime_ns
    if _cache["data"] is None or _cache["mtime"] != mtime:
        with open(p, encoding="utf-8") as fh:
            _cache["data"] = json.load(fh)
        _cache["mtime"] = mtime
    return _cache["data"]


def db():
    """Read-only access. Do not modify what this returns."""
    with _lock:
        return _load()


@contextmanager
def tx():
    """Use for any change: `with store.tx() as d: d["requests"][ref]["status"] = ...`"""
    with _lock:
        data = _load()
        yield data
        write(data)


def write(data):
    p = _path()
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, p)
    _cache["data"] = data
    _cache["mtime"] = p.stat().st_mtime_ns

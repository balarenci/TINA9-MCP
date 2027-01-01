"""Windows local data only. No GUI, command dispatch, scripts or network.

The controller owns a private existing directory on a fixed drive. Treat it as
a trust boundary: the session ID prevents stale work, it is not a password.
Only live.json is replaceable. The atomic pending -> claimed rename is the
one-shot boundary. A crash after that transition leaves a claim for review,
never another pending action. Do not remove receipts while the session is live.
"""
import ctypes
from contextlib import contextmanager
import hashlib
import json
import math
import msvcrt
import os
from pathlib import Path
import re
import stat
import time
import uuid


class QueueError(RuntimeError):
    pass


TTL = 60
_NS = TTL * 1_000_000_000
_MAX = 1024 * 1024
_HEX = re.compile("[0-9a-f]{32}")
_PENDING = re.compile("pending_([0-9a-f]{32})[.]json")
_SCHEMA = "tina9.local.1"
_TOOLS = ("interpreter", "netlist_editor", "filter_design", "flowchart_editor", "design_tool")


def _check(ok, message):
    if not ok:
        raise QueueError(message)


def _id(value):
    _check(type(value) is str and _HEX.fullmatch(value), "Expected 32 lower-case hex digits")
    return value


def _task(action, params):
    _check(type(action) is str and type(params) is dict, "Expected named task and object")
    if action in ("inspect", "ac_a", "ac_b", "stop"):
        valid = not params
    elif action == "category":
        valid = set(params) == {"index"} and type(params["index"]) is int and 0 <= params["index"] <= 13
    elif action == "resistor":
        valid = set(params) == {"ohms"} and type(params["ohms"]) is int and 100 <= params["ohms"] <= 100000
    elif action == "tools":
        valid = set(params) == {"key"} and type(params["key"]) is str and params["key"] in _TOOLS
    else:
        valid = False
    _check(valid, "Unsupported task or parameters")


def _json_value(value, depth=0):
    _check(depth <= 24, "JSON nesting too deep")
    if type(value) is dict:
        for key, item in value.items():
            _check(type(key) is str, "Expected JSON string key")
            _json_value(item, depth + 1)
    elif type(value) is list:
        for item in value:
            _json_value(item, depth + 1)
    else:
        _check(value is None or type(value) in (str, int, bool) or
               type(value) is float and math.isfinite(value), "Expected plain JSON data")


def _encode(doc):
    _json_value(doc)
    try:
        data = json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")
    except (ValueError, UnicodeError) as exc:
        raise QueueError("Invalid JSON value") from exc
    _check(0 < len(data) <= _MAX, "Oversized queue record")
    return data


def _unique(pairs):
    result = dict(pairs)
    _check(len(result) == len(pairs), "Duplicate JSON key")
    return result


def _root(path):
    _check(os.name == "nt" and path.is_absolute() and re.fullmatch("[a-zA-Z]:", path.drive)
           and path != path.parent and all(p not in (".", "..") and not p.endswith((" ", "."))
           and not re.search(r'[<>:"|?*\x00-\x1f]', p) for p in path.parts[1:]), "Expected a local directory")
    _check(ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 3, "Expected fixed local drive")
    identity = []
    for p in (*reversed(path.parents), path):
        s = p.lstat()
        _check(stat.S_ISDIR(s.st_mode) and not s.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
               "Unsafe queue directory")
        identity.append((s.st_dev, s.st_ino))
    _check(path.resolve(strict=True) == path, "Noncanonical queue directory")
    return tuple(identity)


def _file(path):
    s = path.lstat()
    _check(stat.S_ISREG(s.st_mode) and s.st_nlink == 1
           and not s.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT, "Unsafe queue record")
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def _read(path):
    info = _file(path)
    _check(0 < info[2] <= _MAX, "Invalid record size")
    with path.open("rb") as stream:
        s = os.fstat(stream.fileno())
        _check((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) == info and s.st_nlink == 1,
               "Queue file identity changed")
        data = stream.read(_MAX + 1)
    _check(len(data) == info[2] and _file(path) == info, "Queue record changed during read")
    try:
        record = json.loads(data.decode("utf8"), object_pairs_hook=_unique)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise QueueError("Invalid queue JSON") from exc
    _check(type(record) is dict and record.get("schema") == _SCHEMA, "Unknown queue record")
    _json_value(record)
    return record, hashlib.sha256(data).hexdigest()


def _exists(path):
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _request(record, ident):
    _check(set(record) == {"schema", "id", "session", "action", "params", "submitted_ns", "expires_ns"}
           and record["id"] == ident, "Unexpected request structure or ID")
    _id(record["session"])
    _task(record["action"], record["params"])
    start, end = record["submitted_ns"], record["expires_ns"]
    _check(type(start) is int and type(end) is int and start > 0 and end == start + _NS,
           "Invalid request timestamps")
    return {k: record[k] for k in ("id", "session", "action", "params")}


class Queue:
    def __init__(self, root):
        self.root = Path(root)
        self._identity = _root(self.root)

    def _guard(self):
        _check(_root(self.root) == self._identity, "Queue directory changed")

    def _write(self, target, doc, *, live=False):
        data = _encode(doc)
        self._guard()
        tmp = self.root / ("writing_" + uuid.uuid4().hex + ".tmp")
        stream = tmp.open("xb")
        try:
            with stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            self._guard()
            _check(_file(tmp)[2] == len(data), "Incomplete temporary record")
            if live and _exists(target):
                # Refuse an unrelated pre-existing file, including malformed live.json.
                self.status()
                for attempt in range(5):
                    try:
                        os.replace(tmp, target)
                        break
                    except PermissionError:
                        if attempt == 4:
                            raise
                        time.sleep(0.015)
                        self.status()
            else:
                # Windows rename never replaces an existing destination.
                os.rename(tmp, target)
        finally:
            self._guard()
            if _exists(tmp):
                _file(tmp)
                tmp.unlink()
        return hashlib.sha256(data).hexdigest()

    def publish(self, status_dict):
        _check(type(status_dict) is dict, "Expected status object")
        _id(status_dict.get("session"))
        self._write(self.root / "live.json", dict(schema=_SCHEMA, status=status_dict), live=True)

    def status(self):
        self._guard()
        path = self.root / "live.json"
        if not _exists(path):
            return None
        # Heartbeats are the only replaceable record. A reader may straddle
        # the atomic rename. Re-open a fresh snapshot, never relax validation.
        for attempt in range(4):
            try:
                data, _ = _read(path)
                break
            except (OSError, QueueError):
                if attempt == 3:
                    raise
                time.sleep(.012)
        _check(set(data) == {"schema", "status"} and type(data["status"]) is dict, "Invalid live record")
        _id(data["status"].get("session"))
        return data["status"]

    def _session(self, session):
        _id(session)
        current = self.status()
        _check(current and current["session"] == session, "Controller session missing or changed")

    def submit(self, session, action, params=None):
        params = {} if params is None else params
        _task(action, params)
        self._session(session)
        ident = uuid.uuid4().hex
        now = time.time_ns()
        doc = dict(schema=_SCHEMA, id=ident, session=session, action=action, params=params,
                   submitted_ns=now, expires_ns=now + _NS)
        for prefix in ("claimed_", "result_", "pending_"):
            _check(not _exists(self.root / (prefix + ident + ".json")), "Request ID reused")
        # Keep a write-once submission receipt so editing a command, clock,
        # parameters or ID in the pending file never changes what is executed.
        digest = hashlib.sha256(_encode(doc)).hexdigest()
        self._write(self.root / f"issued_{ident}.json", dict(schema=_SCHEMA, id=ident, digest=digest))
        self._write(self.root / f"pending_{ident}.json", doc)
        return ident

    def _authenticated(self, path, ident):
        doc, digest = _read(path)
        request = _request(doc, ident)
        issued, _ = _read(self.root / f"issued_{ident}.json")
        _check(issued == dict(schema=_SCHEMA, id=ident, digest=digest), "Submission receipt mismatch")
        return doc, request

    @contextmanager
    def _exclusive(self, ident):
        # Concurrent Windows renames of the SAME open source can both succeed.
        # Serialize each claim on a stable receipt. Lock past EOF so that normal
        # reads are never blocked. Closing the handle releases a crashed lock.
        self._guard()
        receipt = self.root / f"issued_{ident}.json"
        info = _file(receipt)
        with receipt.open("rb", buffering=0) as stream:
            s = os.fstat(stream.fileno())
            _check((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) == info and s.st_nlink == 1,
                   "Receipt identity changed")
            stream.seek(_MAX + 1)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
            try:
                yield True
            finally:
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)

    def _isolate(self, path):
        # Never follow links or change a malformed record's contents. If a
        # record cannot be safely moved, leave it untouched and unclaimed.
        self._guard()
        try:
            _file(path)
            os.rename(path, self.root / ("isolated_" + uuid.uuid4().hex + ".json"))
        except (QueueError, OSError):
            pass

    def claim(self, session):
        self._session(session)
        candidates = []
        for path in self.root.iterdir():
            match = _PENDING.fullmatch(path.name)
            if not match:
                continue
            ident = match[1]
            try:
                with self._exclusive(ident) as acquired:
                    if not acquired:
                        continue
                    doc, req = self._authenticated(path, ident)
                    _check(req["session"] == session and doc["submitted_ns"] <= time.time_ns() < doc["expires_ns"],
                           "Inactive request")
                    _check(not _exists(self.root / f"claimed_{ident}.json")
                           and not _exists(self.root / f"result_{ident}.json"), "Replayed request")
                    candidates.append((req["action"] != "stop", doc["submitted_ns"], ident))
            except (QueueError, OSError):
                self._isolate(path)
        for _, _, ident in sorted(candidates):
            self._session(session)
            source = self.root / f"pending_{ident}.json"
            target = self.root / f"claimed_{ident}.json"
            try:
                with self._exclusive(ident) as acquired:
                    if not acquired:
                        continue
                    _file(source)
                    _check(not _exists(target), "Request previously claimed")
                    os.rename(source, target)
            except (OSError, QueueError):
                self._isolate(source)
                continue
            try:
                doc, req = self._authenticated(target, ident)
                _check(req["session"] == session and doc["submitted_ns"] <= time.time_ns() < doc["expires_ns"]
                       and not _exists(self.root / f"result_{ident}.json"), "Inactive claim")
            except (OSError, QueueError):
                # Leave this tombstone in place. It prevents any automatic replay.
                continue
            self._session(session)
            return req
        return None

    def complete(self, id, payload):
        ident = _id(id)
        _check(type(payload) is dict, "Expected result object")
        self._guard()
        claim = self.root / f"claimed_{ident}.json"
        _check(_exists(claim), "Missing claim")
        with self._exclusive(ident) as acquired:
            _check(acquired, "Request busy")
            _, req = self._authenticated(claim, ident)
            self._session(req["session"])
            target = self.root / f"result_{ident}.json"
            _check(not _exists(target), "Result already completed")
            self._write(target, dict(schema=_SCHEMA, id=ident, session=req["session"], payload=payload))

    def result(self, id):
        ident = _id(id)
        self._guard()
        target = self.root / f"result_{ident}.json"
        if not _exists(target):
            return None
        data, _ = _read(target)
        _, req = self._authenticated(self.root / f"claimed_{ident}.json", ident)
        _check(set(data) == {"schema", "id", "session", "payload"} and data["id"] == ident
               and data["session"] == req["session"] and type(data["payload"]) is dict,
               "Invalid result record")
        return data["payload"]

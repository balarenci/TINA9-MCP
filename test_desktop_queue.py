"""Offline file-only tests. No TINA instance or desktop calls."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

import desktop_queue as api
from desktop_queue import Queue, QueueError


class QueueTests(TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve(strict=True)
        self.root = self.parent / "local"
        self.root.mkdir()
        self.client = Queue(self.root)
        self.server = Queue(self.root)
        self.session = "1a" * 16

    def publish(self):
        self.server.publish(dict(session=self.session, ready=True, detail=["正常", 123, None]))

    def test_all_routes_async_results(self):
        self.assertIsNone(self.client.status())
        self.assertIsNone(self.client.result("0"*32))
        self.publish()
        self.assertEqual(self.client.status()["detail"][0], "正常")
        tasks = [(k, {}) for k in ("inspect", "ac_a", "ac_b", "stop")]
        tasks += [("category", {"index": i}) for i in (0, 13)]
        tasks += [("resistor", {"ohms": i}) for i in (100, 100000)]
        tasks += [("tools", dict(key=k)) for k in
                  ("interpreter", "netlist_editor", "filter_design", "flowchart_editor", "design_tool")]
        for action, params in tasks:
            with self.subTest(action=action, params=params):
                ident = self.client.submit(self.session, action, params)
                self.assertRegex(ident, "^[0-9a-f]{32}$")
                self.assertIsNone(self.client.result(ident))
                with self.assertRaises(QueueError):
                    self.server.complete(ident, {})
                self.assertEqual(self.server.claim(self.session),
                                  dict(id=ident, session=self.session, action=action, params=params))
                self.assertIsNone(self.server.claim(self.session))
                self.server.complete(ident, dict(ok=True, value=3.4))
                with self.assertRaises(QueueError):
                    self.server.complete(ident, dict(ok=False))
                self.assertEqual(Queue(self.root).result(ident), dict(ok=True, value=3.4))

    def test_invalid_session_and_id(self):
        with self.assertRaises(QueueError):
            self.client.submit(self.session, "inspect")
        self.publish()
        for bad in ("", None, "Z"*32, self.session.upper(), self.session + "0", "../live.json", 7):
            with self.subTest(bad=bad):
                with self.assertRaises(QueueError):
                    self.client.result(bad)
                with self.assertRaises(QueueError):
                    self.client.submit(bad, "inspect")
                with self.assertRaises(QueueError):
                    self.server.publish(dict(session=bad))
        with self.assertRaises(QueueError):
            self.client.submit("b"*32, "inspect")
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_no_generic_input(self):
        self.publish()
        bad = [("open", {}), ("macro_export", {}), ("inspect", ["test"]),
               ("ac_a", {"path": "sample.tsc"}), ("stop", dict(why="test")),
               ("ac_b", dict(command=1)), ("category", None), ("resistor", None),
               ("tools", {"key": "export_macro"}), ("tools", {"key": "interpreter", "extra": 1}),
               ("tools", {"key": ["design_tool"]}), (None, {})]
        bad += [("resistor", {"ohms": x}) for x in (99, 100001, 1000.0, True, None, "1000")]
        bad += [("category", {"index": x}) for x in (-1, 14, 3.0, False, "8")]
        for action, params in bad:
            with self.subTest(action=action, params=params), self.assertRaises(QueueError):
                self.client.submit(self.session, action, params)
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_expiration_new_session_and_stop_priority(self):
        self.publish()
        self.client.submit(self.session, "inspect")
        self.session = "9"*32
        self.publish()
        t = 1234567890000000000
        with patch.object(api.time, "time_ns", return_value=t):
            self.client.submit(self.session, "ac_a")
        with patch.object(api.time, "time_ns", return_value=t + 60_000_000_000):
            inspect_id = self.client.submit(self.session, "inspect")
            stop_id = self.client.submit(self.session, "stop")
            self.assertEqual(self.server.claim(self.session)["id"], stop_id)
            self.assertEqual(self.server.claim(self.session)["id"], inspect_id)
            self.assertIsNone(self.server.claim(self.session))
        self.assertEqual(len(list(self.root.glob("isolated_*"))), 2)

    def test_altered_pending_and_unrecognized_payloads(self):
        self.publish()
        for edit in ("action", "timestamp", "truncated", "duplicate"):
            ident = self.client.submit(self.session, "inspect")
            path = self.root / f"pending_{ident}.json"
            doc = json.loads(path.read_bytes())
            if edit == "action":
                doc["action"] = "ac_b"
                path.write_text(json.dumps(doc), encoding="utf8")
            elif edit == "timestamp":
                doc["expires_ns"] += 1
                path.write_text(json.dumps(doc), encoding="utf8")
            elif edit == "duplicate":
                path.write_bytes(b'{"id":"other",' + path.read_bytes()[1:])
            else:
                path.write_bytes(b"{")
        good = self.client.submit(self.session, "category", {"index": 4})
        self.assertEqual(self.server.claim(self.session)["id"], good)
        self.assertIsNone(self.server.claim(self.session))
        self.assertEqual(len(list(self.root.glob("isolated_*"))), 4)

    def test_concurrent_claim_and_crash_never_replay(self):
        self.publish()
        ident = self.client.submit(self.session, "inspect")
        pending = self.root / f"pending_{ident}.json"
        original = pending.read_bytes()
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: Queue(self.root).claim(self.session), range(2)))
        self.assertEqual([r["id"] for r in results if r], [ident])
        pending.write_bytes(original)
        self.assertIsNone(Queue(self.root).claim(self.session))
        self.server.complete(ident, {"ok": True})
        pending.write_bytes(original)
        self.assertIsNone(self.server.claim(self.session))
        self.assertEqual(self.client.result(ident), {"ok": True})

    def test_strict_json_and_failed_replace(self):
        self.publish()
        before = self.client.status()
        for value in (float("nan"), float("inf"), self.root, {1: True}, "a" * (1024 * 1024)):
            with self.assertRaises(QueueError):
                self.server.publish(dict(session=self.session, value=value))
        with patch.object(api.os, "replace", side_effect=OSError("disk failure")), self.assertRaises(OSError):
            self.server.publish(dict(session=self.session, ready=False))
        self.assertEqual(self.client.status(), before)
        self.assertFalse(list(self.root.glob("writing_*")))

    def test_unrelated_live_and_hardlink_untouched(self):
        live = self.root / "live.json"
        live.write_bytes(b"unrelated")
        with self.assertRaises(QueueError):
            self.publish()
        self.assertEqual(live.read_bytes(), b"unrelated")
        live.unlink()
        self.publish()
        before = live.read_bytes()
        # Simulate metadata only. A sandbox can deny creation of real hardlinks.
        original = Path.lstat
        def linked(path, *args, **kwargs):
            info = original(path, *args, **kwargs)
            return SimpleNamespace(st_mode=info.st_mode, st_nlink=2) if path == live else info
        with patch.object(Path, "lstat", linked):
            with self.assertRaises(QueueError):
                self.server.publish(dict(session=self.session, ready=False))
            with self.assertRaises(QueueError):
                self.client.status()
        self.assertEqual(live.read_bytes(), before)

    def test_directory_identity_reparse_and_nonlocal(self):
        for root in (Path("relative"), self.root / ".." / "local", Path(self.root.anchor),
                     Path(r"\\example.invalid\share\queue"), Path("D:folder")):
            with self.assertRaises(QueueError):
                Queue(root)
        with patch.object(api.ctypes.windll.kernel32, "GetDriveTypeW", return_value=4), self.assertRaises(QueueError):
            Queue(self.root)
        original = Path.lstat
        def simulate(path, *args, **kwargs):
            info = original(path, *args, **kwargs)
            if path != self.parent:
                return info
            return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch.object(Path, "lstat", simulate), self.assertRaises(QueueError):
            self.publish()
        self.root.rename(self.parent / "saved")
        self.root.mkdir()
        with self.assertRaises(QueueError):
            self.publish()
        self.assertFalse(list(self.root.iterdir()))


if __name__ == "__main__":
    main()

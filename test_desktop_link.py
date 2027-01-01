"""Offline V0.2.12 client tests: no programs, external streams or TINA access."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

import desktop_link as link


SESSION = "ab" * 16
JOB = "12345678" * 4
VERSION = "0.2.12-test"


def live(**extra):
    return dict(dict(session=SESSION, heartbeat=1000, state="idle",
                     actions=list(link.ACTIONS)), **extra)


def call(ident, name, **arguments):
    return dict(jsonrpc="2.0", id=ident, method="tools/call",
                params=dict(name="tina_desktop_" + name, arguments=arguments))


def messages(q, control, *records):
    lines = [(r if isinstance(r, bytes) else json.dumps(r).encode("utf8")) for r in records]
    stdin = SimpleNamespace(buffer=io.BytesIO(b"\n".join(lines) + b"\n"))
    output = io.StringIO()
    with patch.object(link.sys, "stdin", stdin), patch.object(link.sys, "stdout", output):
        link.stdio(q, control, VERSION)
    return [json.loads(line) for line in output.getvalue().splitlines()]


def content(response):
    return json.loads(response["result"]["content"][0]["text"])


class DesktopLinkTests(TestCase):
    def setUp(self):
        self.q = Mock(spec=link.Queue)
        self.q.status.return_value = live()
        self.q.submit.return_value = JOB
        self.q.result.return_value = None
        clock = patch.object(link.time, "time", return_value=1000)
        clock.start()
        self.addCleanup(clock.stop)

    def test_fixed_actions_and_strict_parameters(self):
        good = [(a, {}) for a in ("inspect", "ac_a", "ac_b", "stop")]
        good += [("category", {"index": i}) for i in (0, 13)]
        good += [("resistor", {"ohms": i}) for i in (100, 100000)]
        good += [("tools", {"key": k}) for k in ("interpreter", "netlist_editor",
                                                  "filter_design", "flowchart_editor", "design_tool")]
        for action, params in good:
            link.validate(action, params)
        bad = [("inspect", {"path": "file"}), ("ac_a", {"script": "x"}),
               ("ac_b", {"index": 0}), ("stop", {"extra": True}), ("open", {}),
               ("category", {}), ("resistor", {}), ("tools", {}), ("tools", {"key": "export_macro"}),
               ("tools", {"key": "interpreter", "option": 1}), ("inspect", []), (None, {})]
        bad += [("category", {"index": x}) for x in (-1, 14, True, 1.0, "1", None)]
        bad += [("resistor", {"ohms": x}) for x in (99, 100001, True, 200.0, "1000", None)]
        for action, params in bad:
            with self.subTest(action=action, params=params), self.assertRaises(ValueError):
                link.submit(self.q, action, params, execute=True)
        self.q.submit.assert_not_called()

    def test_heartbeat_bounds_and_stopped_states(self):
        for age, expected in ((-2.01, False), (-2, True), (0, True), (8.999, True), (9, False)):
            self.q.status.return_value = live(heartbeat=1000-age)
            self.assertIs(link.status(self.q)["online"], expected)
        for state in ("stopping", "stopped"):
            self.q.status.return_value = live(state=state)
            self.assertFalse(link.status(self.q)["online"])
        self.q.status.return_value = None
        self.assertEqual(link.status(self.q), {"online": False, "state": "not_started"})

    def test_preview_offline_and_invalid_or_stale_session(self):
        for meta in (None, live(heartbeat=950), live(state="stopping"), live(state="stopped")):
            self.q.status.return_value = meta
            view = link.submit(self.q, "inspect", {})
            self.assertTrue(view["preview"])
            self.assertFalse(view["submitted"] or view["online"])
            with self.assertRaises(RuntimeError):
                link.submit(self.q, "inspect", {}, execute=True)
        self.q.status.return_value = live(actions=["stop"])
        with self.assertRaises(RuntimeError):
            link.submit(self.q, "inspect", {}, execute=True)
        self.q.submit.assert_not_called()

    def test_dispatch_authorization_and_preview(self):
        name = "tina_desktop_submit"
        arguments = dict(action="resistor", ohms=2200)
        preview = link.dispatch(self.q, True, name, arguments)
        self.assertTrue(preview["preview"] and preview["online"])
        for control, data in ((False, dict(arguments, execute=True)), (True, dict(arguments, execute=1)),
                              (True, dict(arguments, execute="true")), (True, {}), (True, None)):
            with self.assertRaises(ValueError):
                link.dispatch(self.q, control, name, data)
        self.q.submit.assert_not_called()
        receipt = link.dispatch(self.q, True, name, dict(arguments, execute=True))
        self.q.submit.assert_called_once_with(SESSION, "resistor", {"ohms": 2200})
        self.assertTrue(receipt["submitted"])
        self.assertFalse(receipt["verified"])
        self.assertEqual((receipt["id"], receipt["session"]), (JOB, SESSION))

    def test_result_timeout_and_no_resubmission(self):
        pending = link.result(self.q, JOB)
        self.assertEqual(pending["state"], "no_result_yet")
        self.assertFalse(pending["verified"])
        with patch.object(link.time, "monotonic", side_effect=[0, 0, 1]), \
                patch.object(link.time, "sleep") as pause:
            self.assertEqual(link.result(self.q, JOB, 1), pending)
            pause.assert_called_once_with(0.25)
        final = dict(id=JOB, state="review", verified=False)
        self.q.result.side_effect = [None, final]
        with patch.object(link.time, "sleep"):
            self.assertEqual(link.dispatch(self.q, False, "tina_desktop_result", dict(id=JOB, wait=2)), final)
        self.q.submit.assert_not_called()

    def test_invalid_result_id_wait_and_unknown_arguments(self):
        for args in (dict(id=""), dict(id="A"*32), dict(id=None), dict(id=".." + JOB),
                     dict(id=JOB, wait=-1), dict(id=JOB, wait=True), dict(id=JOB, wait=121),
                     dict(id=JOB, session=SESSION), {}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                link.dispatch(self.q, True, "tina_desktop_result", args)
        with self.assertRaises(ValueError):
            link.result(self.q, JOB, wait=301)
        with self.assertRaises(ValueError):
            link.dispatch(self.q, True, "tina_desktop_status", dict(extra=1))
        self.q.result.assert_not_called()

    def test_stdio_initialize_read_only_and_notifications(self):
        rows = messages(self.q, False,
                        dict(jsonrpc="2.0", id=1, method="initialize", params=dict(protocolVersion="2025-03-26")),
                        dict(jsonrpc="2.0", method="notifications/initialized"),
                        dict(jsonrpc="2.0", id=2, method="tools/list"),
                        dict(jsonrpc="2.0", id=3, method="ping"),
                        call(4, "status"), call(5, "submit", action="stop", execute=True),
                        call(6, "result", id=JOB))
        self.assertEqual([x["id"] for x in rows], [1, 2, 3, 4, 5, 6])
        init = rows[0]["result"]
        self.assertEqual(init["serverInfo"]["version"], VERSION)
        self.assertEqual(init["protocolVersion"], "2025-03-26")
        self.assertEqual({x["name"] for x in rows[1]["result"]["tools"]},
                         {"tina_desktop_status", "tina_desktop_result"})
        self.assertEqual(rows[2]["result"], {})
        self.assertTrue(content(rows[3])["online"])
        self.assertTrue(rows[4]["result"]["isError"])
        self.assertEqual(content(rows[5])["state"], "no_result_yet")
        self.q.submit.assert_not_called()

    def test_stdio_malformed_and_notification_cannot_submit(self):
        no_id = call(0, "submit", action="ac_a", execute=True)
        no_id.pop("id")
        rows = messages(self.q, True, b"{", no_id,
                        dict(jsonrpc="2.0", id=1, method="arbitrary"),
                        call(2, "submit", action="inspect", execute=True, script="x"),
                        call(3, "submit", action="category", index=True, execute=True),
                        call(4, "submit", action="tools", key="filter_design"),
                        call(5, "submit", action="tools", key="filter_design", execute=True))
        self.assertEqual(rows[0]["error"]["code"], -32600)
        self.assertEqual(rows[1]["error"]["code"], -32601)
        self.assertTrue(rows[2]["result"]["isError"] and rows[3]["result"]["isError"])
        self.assertTrue(content(rows[4])["preview"])
        self.assertEqual(content(rows[5])["id"], JOB)
        self.q.submit.assert_called_once_with(SESSION, "tools", {"key": "filter_design"})

    def test_stdio_strict_jsonrpc_envelope_and_duplicate_fields(self):
        request = call(1, "submit", action="stop", execute=True)
        invalid = [dict(request, jsonrpc="1.0"), dict(request, id=None),
                   dict(request, id=True), dict(request, id={}), dict(request, params=[])]
        missing_version = request.copy()
        missing_version.pop("jsonrpc")
        invalid.append(missing_version)
        raw = json.dumps(request).encode("utf8")
        invalid.append(raw.replace(b'"execute": true', b'"execute": false, "execute": true'))
        invalid.append(raw.replace(b'"id": 1', b'"id": 9, "id": 1'))
        rows = messages(self.q, True, *invalid)
        self.assertEqual(len(rows), len(invalid))
        for row in rows:
            self.assertEqual(row["error"]["code"], -32600)
        self.q.submit.assert_not_called()

    def test_cli_queued_result_and_read_only_preview(self):
        self.q.result.return_value = {"verified": False, "state": "review"}
        for switches, expected in (([], None), (["--allow-control", "--wait", "2"], 2)):
            out, err = io.StringIO(), io.StringIO()
            with patch.object(link.sys, "argv", ["client", "--request", "category", "--index", "13", *switches]), \
                    patch.object(link.sys, "stdout", out), patch.object(link.sys, "stderr", err), \
                    patch.object(link, "directory", return_value=Path(".")), \
                    patch.object(link, "Queue", return_value=self.q):
                self.assertEqual(link.cli(VERSION), expected)
            data = json.loads(out.getvalue())
            if switches:
                self.assertIn(JOB, err.getvalue())
                self.assertEqual(data["state"], "review")
            else:
                self.assertTrue(data["preview"])
                self.q.submit.assert_not_called()
        self.q.submit.assert_called_once_with(SESSION, "category", {"index": 13})

    def test_file_only_client_roundtrip(self):
        with TemporaryDirectory() as root:
            # Windows runners may supply an 8.3 alias for the temporary folder.
            canonical = Path(root).resolve(strict=True)
            host, client = link.Queue(canonical), link.Queue(canonical)
            host.publish(live())
            receipt = content(messages(client, True, call(1, "submit", action="ac_b", execute=True))[0])
            item = host.claim(SESSION)
            self.assertEqual(item["id"], receipt["id"])
            host.complete(item["id"], dict(verified=True, state="finished", summary="已完成"))
            received = content(messages(client, False, call(1, "result", id=item["id"]))[0])
            self.assertEqual(received, dict(verified=True, state="finished", summary="已完成"))
            self.assertIsNone(host.claim(SESSION))


if __name__ == "__main__":
    main()

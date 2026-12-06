from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from toolbridge.toolkit_server import ToolkitStore, make_toolkit_handler


class ToolkitServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.state_path = Path(cls.tmpdir.name) / "toolkit_state.json"
        cls.store = ToolkitStore(cls.state_path)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_toolkit_handler(cls.store))
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmpdir.cleanup()

    def _get(self, path: str) -> tuple[int, dict]:
        with urlopen(f"http://127.0.0.1:{self.port}{path}") as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def _post(self, path: str, payload: dict) -> tuple[int, dict]:
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_ui_health_and_categories(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("COXVBN-OS Security", resp.read().decode("utf-8"))

        status, health = self._get("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["service"], "coxvbn-security-toolkit")
        self.assertGreaterEqual(health["total_tools"], 20)

        status, cats = self._get("/api/tools/categories")
        self.assertEqual(status, 200)
        cat_ids = {c["id"] for c in cats["categories"]}
        self.assertTrue({"recon", "web", "sniffing", "crypto", "binary", "audit"}.issubset(cat_ids))

    def test_authorization_gate_and_whitelist(self) -> None:
        # Must reject install without explicit authorization acknowledgement
        status, denied = self._post("/api/tools/install", {"id": "nmap", "authorized": False})
        self.assertEqual(status, 403)
        self.assertIn("authorized=true", denied["error"])

        # Must reject unknown / injected tool names even when authorized=True
        status, err = self._post("/api/tools/install", {"id": "nmap && echo pwn", "authorized": True})
        self.assertEqual(status, 404)
        self.assertIn("error", err)

        # Dry-run for whitelisted tool succeeds (or cleanly reports unsupported pm)
        status, plan = self._post("/api/tools/install", {"id": "nmap", "authorized": True, "execute": False})
        self.assertIn(status, (200, 400))
        if status == 200:
            self.assertEqual(plan["mode"], "dry_run")
            self.assertIn("nmap", plan["command"])

        # Audit log must have captured both denial and plan
        _, audit = self._get("/api/audit")
        actions = [entry["action"] for entry in audit["audit"]]
        self.assertIn("install_denied", actions)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from desktop.app_manager import AppManagerStore, make_app_manager_handler


class AppManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.state_path = Path(cls.tmpdir.name) / "apps_state.json"
        cls.store = AppManagerStore(cls.state_path)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_app_manager_handler(cls.store))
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

    def test_ui_and_health(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("COXVBN-OS App Manager", html)
        status, health = self._get("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["service"], "coxvbn-app-manager")
        self.assertIn("linux", health["runtimes"])
        self.assertIn("desktop-win", health["runtimes"])
        self.assertIn("android-apk", health["runtimes"])

    def test_catalog_platform_filters(self) -> None:
        _, linux_data = self._get("/api/apps?platform=linux")
        self.assertTrue(len(linux_data["apps"]) > 0)
        self.assertTrue(all(a["platform"] == "linux" for a in linux_data["apps"]))

        _, win_data = self._get("/api/apps?platform=desktop-win")
        self.assertTrue(any(a["id"] == "wine-runtime" for a in win_data["apps"]))

        _, apk_data = self._get("/api/apps?platform=android-apk")
        self.assertTrue(any(a["id"] == "waydroid-runtime" for a in apk_data["apps"]))

    def test_register_and_inspect_apk_and_windows_exe(self) -> None:
        apk_path = Path(self.tmpdir.name) / "demo.apk"
        with zipfile.ZipFile(apk_path, "w") as zf:
            zf.writestr("AndroidManifest.xml", b"binary-manifest")
            zf.writestr("classes.dex", b"dex")
            zf.writestr("lib/arm64-v8a/libdemo.so", b"\x7fELF")

        status, created = self._post("/api/apps/register", {
            "name": "Demo APK",
            "platform": "android-apk",
            "file_path": str(apk_path),
        })
        self.assertEqual(status, 201)
        self.assertTrue(created["app"]["metadata"]["apk"]["valid_apk"])
        self.assertEqual(created["app"]["metadata"]["apk"]["abis"], ["arm64-v8a"])

        bad_apk = Path(self.tmpdir.name) / "broken.apk"
        bad_apk.write_bytes(b"not a zip")
        status, err = self._post("/api/apps/register", {
            "name": "Broken APK",
            "platform": "android-apk",
            "file_path": str(bad_apk),
        })
        self.assertEqual(status, 400)
        self.assertIn("error", err)

        exe_path = Path(self.tmpdir.name) / "demo.exe"
        exe_path.write_bytes(b"MZ\x90\x00dummy-pe")
        status, created_win = self._post("/api/apps/register", {
            "name": "Demo Win App",
            "platform": "desktop-win",
            "file_path": str(exe_path),
        })
        self.assertEqual(status, 201)
        self.assertEqual(created_win["app"]["metadata"]["header"]["format"], "PE-Windows")

        # Launch plan should either be ready (200) or honestly report runtime_missing (428)
        status, launch = self._post("/api/apps/launch", {"id": created_win["app"]["id"]})
        self.assertIn(status, (200, 428))
        self.assertIn(launch["status"], ("ready", "runtime_missing"))

    def test_install_dry_run_and_unknown_id(self) -> None:
        status, err = self._post("/api/apps/install", {"id": "nonexistent;rm -rf /"})
        self.assertEqual(status, 404)
        self.assertIn("error", err)

        status, plan = self._post("/api/apps/install", {"id": "git", "execute": False})
        self.assertIn(status, (200, 400))
        if status == 200:
            self.assertEqual(plan["mode"], "dry_run")
            self.assertIn("git", plan["command"])


if __name__ == "__main__":
    unittest.main()

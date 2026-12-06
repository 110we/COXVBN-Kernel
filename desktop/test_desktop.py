from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from desktop.port_utils import bind_http_server
from desktop.server import DesktopHandler, SidebarStore, make_desktop_handler


class DesktopServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.sidebar_store = SidebarStore(Path(cls.tmpdir.name) / "sidebar.json")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_desktop_handler(sidebar_store=cls.sidebar_store))
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmpdir.cleanup()

    def test_index_html_served(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
            self.assertIn("COXVBN-OS 1.0 Desktop", body)
            self.assertIn("setOrientation('landscape')", body)
            self.assertIn("setOrientation('portrait')", body)
            self.assertIn("orientation-portrait", body)
            self.assertIn('id="sidebar"', body)
            self.assertIn('id="sb-editor"', body)
            self.assertIn("toggleSidebarPosition()", body)

    def test_os_info_and_rootfs_api(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/api/os-info") as resp:
            info = json.loads(resp.read().decode("utf-8"))
            self.assertIn("COXVBN-OS", info["os_release"])
        with urlopen(f"http://127.0.0.1:{self.port}/api/services") as resp:
            services = json.loads(resp.read().decode("utf-8"))["services"]
            ports = {s["port"] for s in services}
            self.assertEqual(ports, {8080, 8081, 8082})
        with urlopen(f"http://127.0.0.1:{self.port}/api/rootfs") as resp:
            files = json.loads(resp.read().decode("utf-8"))["files"]
            self.assertTrue(any(f["path"] == "/etc/os-release" for f in files))

    def test_shell_api(self) -> None:
        req = Request(
            f"http://127.0.0.1:{self.port}/api/shell",
            data=json.dumps({"cmd": "uname"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertIn("COXVBN-OS 1.0", data["output"])

    def test_port_fallback_and_custom_service_ports(self) -> None:
        # Hold a port (simulating nginx occupying 8080) and verify auto-fallback.
        blocker, busy_port, fell_back = bind_http_server("127.0.0.1", 0, DesktopHandler)
        self.assertFalse(fell_back)
        try:
            cfg = {
                "host": "127.0.0.1",
                "desktop_port": 8097,
                "apps_port": 8181,
                "toolkit_port": 8182,
            }
            srv, actual_port, fell_back2 = bind_http_server(
                "127.0.0.1",
                busy_port,
                make_desktop_handler(cfg),
                auto_fallback=True,
            )
            cfg["desktop_port"] = actual_port
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                self.assertTrue(fell_back2)
                self.assertNotEqual(actual_port, busy_port)
                with urlopen(f"http://127.0.0.1:{actual_port}/api/services") as resp:
                    svcs = json.loads(resp.read().decode("utf-8"))["services"]
                    by_id = {s["id"]: s["port"] for s in svcs}
                    self.assertEqual(by_id["desktop"], actual_port)
                    self.assertEqual(by_id["app_manager"], 8181)
                    self.assertEqual(by_id["toolkit"], 8182)
            finally:
                srv.shutdown()
                srv.server_close()
        finally:
            blocker.server_close()

    def test_logo_icon_and_security_headers_and_csrf_guard(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/assets/coxvbn-logo.svg") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("image/svg+xml", resp.headers.get("Content-Type", ""))
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
            self.assertIn("<svg", resp.read().decode("utf-8"))

        with urlopen(f"http://127.0.0.1:{self.port}/favicon.ico") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("<svg", resp.read().decode("utf-8"))

        with urlopen(f"http://127.0.0.1:{self.port}/assets/avatar.jpg") as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Content-Type"), "image/jpeg")
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertTrue(resp.read().startswith(b"\xff\xd8\xff"))

        # Reject cross-origin CSRF POST
        req_csrf = Request(
            f"http://127.0.0.1:{self.port}/api/shell",
            data=json.dumps({"cmd": "uname"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req_csrf)
        self.assertEqual(ctx.exception.code, 403)

        # Reject non-JSON Content-Type POST (blocks simple form CSRF)
        req_ct = Request(
            f"http://127.0.0.1:{self.port}/api/shell",
            data=b'{"cmd":"uname"}',
            headers={"Content-Type": "text/plain"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx2:
            urlopen(req_ct)
        self.assertEqual(ctx2.exception.code, 415)

    def test_customizable_sidebar_api_and_validation(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/api/sidebar") as resp:
            self.assertEqual(resp.status, 200)
            cfg = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(cfg["position"], "left")
            self.assertGreaterEqual(len(cfg["items"]), 4)

        # Save custom right-side sidebar with custom command + https URL
        custom_cfg = {
            "position": "right",
            "collapsed": True,
            "items": [
                {"id": "c1", "label": "系统信息", "type": "command", "target": "info", "icon": "bolt"},
                {"id": "c2", "label": "仓库主页", "type": "url", "target": "https://github.com/110we/COXVBN-Kernel", "icon": "globe"},
            ],
        }
        req_save = Request(
            f"http://127.0.0.1:{self.port}/api/sidebar",
            data=json.dumps(custom_cfg).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req_save) as resp:
            saved = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(saved["position"], "right")
            self.assertTrue(saved["collapsed"])
            self.assertEqual(len(saved["items"]), 2)

        # Reject javascript: XSS URL in sidebar item
        bad_cfg = {
            "position": "left",
            "collapsed": False,
            "items": [
                {"id": "xss", "label": "bad", "type": "url", "target": "javascript:alert(1)", "icon": "globe"},
            ],
        }
        req_bad = Request(
            f"http://127.0.0.1:{self.port}/api/sidebar",
            data=json.dumps(bad_cfg).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx_bad:
            urlopen(req_bad)
        self.assertEqual(ctx_bad.exception.code, 400)

        # Reset back to defaults
        req_reset = Request(
            f"http://127.0.0.1:{self.port}/api/sidebar/reset",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req_reset) as resp:
            reset_cfg = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(reset_cfg["position"], "left")
            self.assertFalse(reset_cfg["collapsed"])
            self.assertGreaterEqual(len(reset_cfg["items"]), 6)


if __name__ == "__main__":
    unittest.main()

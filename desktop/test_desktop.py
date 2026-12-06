from __future__ import annotations

import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from desktop.server import DesktopHandler


class DesktopServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), DesktopHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_index_html_served(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
            self.assertIn("COXVBN-OS 1.0 Desktop", body)
            self.assertIn("setOrientation('landscape')", body)
            self.assertIn("setOrientation('portrait')", body)
            self.assertIn("orientation-portrait", body)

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


if __name__ == "__main__":
    unittest.main()

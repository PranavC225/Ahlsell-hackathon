import io
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import zipfile


TOOL = Path(__file__).resolve().parents[1]
ROOT = TOOL.parents[1]
BINARY = TOOL / "target/release/takeoff-stub"
SHEET = ROOT / "project-3-hospital/drawings/A-46-4-0050502-201.pdf"


class StarterSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not BINARY.is_file():
            raise RuntimeError("Build the release binary first: bash scripts/check.sh")

    def test_hospital_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            reference = Path(directory) / "reference.csv"
            converted = subprocess.run(
                ["python3", str(TOOL / "scripts/prepare_reference.py"),
                 str(ROOT / "project-3-hospital/reference-quote.csv")],
                check=True, capture_output=True,
            )
            reference.write_bytes(converted.stdout)
            result = subprocess.run(
                [str(BINARY), "run",
                 *map(str, sorted((ROOT / "project-3-hospital/drawings").glob("*.pdf"))),
                 "--score", str(reference)], check=True, capture_output=True,
            )
            data = json.loads(result.stdout)
            self.assertEqual(len(data["sheets"]), 17)
            self.assertEqual(data["score"]["quoted_codes"], 16)
            self.assertEqual(data["score"]["quoted_units"], 286)
            self.assertEqual(data["score"]["counted_units_for_quoted_codes"], 195)
            self.assertEqual(data["score"]["absolute_error"], 103)

    def test_health_centre_known_limitations(self):
        result = subprocess.run(
            [str(BINARY), "run",
             *map(str, sorted((ROOT / "project-4-health-centre/drawings").glob("*.pdf")))],
            check=True, capture_output=True,
        )
        data = json.loads(result.stdout)
        self.assertEqual(len(data["sheets"]), 11)
        self.assertEqual({item["designation"]: item["count"] for item in data["items"]},
                         {"H1": 10, "H2": 12, "H3": 4})
        self.assertTrue(data["notes"])

    def test_cli_annotations(self):
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(
                [str(BINARY), "run", str(SHEET), "--out", directory],
                check=True, capture_output=True,
            )
            data = json.loads((Path(directory) / "takeoff.json").read_text())
            self.assertTrue(data["items"])
            pdfs = list((Path(directory) / "annotated").glob("*.pdf"))
            self.assertEqual(len(pdfs), 1)
            self.assertTrue(pdfs[0].read_bytes().startswith(b"%PDF-"))
            subprocess.run(["pdftotext", str(pdfs[0]), "-"], check=True, capture_output=True)

    def test_http_api(self):
        with socket.socket() as socket_probe:
            socket_probe.bind(("127.0.0.1", 0))
            port = socket_probe.getsockname()[1]
        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen(
                [str(BINARY), "serve", "--port", str(port)],
                stdout=log, stderr=log,
            )
            try:
                base = f"http://127.0.0.1:{port}"
                for _ in range(100):
                    if process.poll() is not None:
                        log.seek(0)
                        self.fail(log.read().decode())
                    try:
                        with urllib.request.urlopen(base + "/health", timeout=1) as response:
                            self.assertEqual(response.read(), b"ok")
                        break
                    except (urllib.error.URLError, TimeoutError):
                        time.sleep(0.05)
                else:
                    self.fail("HTTP server did not become ready")

                boundary = "takeoff-smoke-boundary"
                body = (
                    f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                    f'filename="{SHEET.name}"\r\nContent-Type: application/pdf\r\n\r\n'
                ).encode() + SHEET.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
                headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
                request = urllib.request.Request(base + "/takeoff", body, headers)
                with urllib.request.urlopen(request, timeout=30) as response:
                    self.assertTrue(json.load(response)["items"])

                request = urllib.request.Request(base + "/takeoff?annotated=true", body, headers)
                with urllib.request.urlopen(request, timeout=30) as response:
                    self.assertEqual(response.headers.get_content_type(), "application/zip")
                    with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
                        self.assertIsNone(archive.testzip())
                        self.assertTrue(json.loads(archive.read("takeoff.json"))["items"])
                        pdfs = [name for name in archive.namelist() if name.endswith(".pdf")]
                        self.assertEqual(len(pdfs), 1)
                        self.assertTrue(archive.read(pdfs[0]).startswith(b"%PDF-"))

                request = urllib.request.Request(
                    base + "/takeoff", f"--{boundary}--\r\n".encode(), headers,
                )
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(request, timeout=5)
                self.assertEqual(error.exception.code, 400)
                self.assertIn(b"file", error.exception.read())
                error.exception.close()
            finally:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()

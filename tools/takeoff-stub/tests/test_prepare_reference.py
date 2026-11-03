import csv
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare_reference.py"
ROOT = Path(__file__).resolve().parents[3]


class PrepareReferenceTests(unittest.TestCase):
    def run_csv(self, text):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "quote.csv"
            source.write_text(text, encoding="utf-8")
            environment = {
                key: value for key, value in os.environ.items()
                if key in ("PATH", "LANG", "LC_ALL", "SYSTEMROOT")
            }
            return subprocess.run(
                [sys.executable, str(SCRIPT), str(source)],
                capture_output=True, text=True, env=environment, timeout=10,
            )

    def rows(self, text):
        result = self.run_csv(text)
        self.assertEqual(result.returncode, 0, result.stderr)
        reader = csv.DictReader(io.StringIO(result.stdout))
        self.assertEqual(reader.fieldnames, ["designation", "quantity"])
        return list(reader)

    def test_basic(self):
        self.assertEqual(self.rows("drawing_ref,quantity,line_type\n382-2,35,item\n"),
                         [{"designation": "382-2", "quantity": "35"}])

    def test_aggregate_exact_decimals(self):
        self.assertEqual(self.rows("drawing_ref,quantity,line_type\nH1,0.1,item\nH1,0.2,item\n"),
                         [{"designation": "H1", "quantity": "0.3"}])

    def test_whole_decimal_is_integer(self):
        self.assertEqual(self.rows("drawing_ref,quantity,line_type\nH1,2.00,item\n"),
                         [{"designation": "H1", "quantity": "2"}])

    def test_high_precision_aggregation(self):
        self.assertEqual(self.rows(
            "drawing_ref,quantity,line_type\nH1,123456789012345678901234567890,item\nH1,0.1,item\n"
        ), [{"designation": "H1", "quantity": "123456789012345678901234567890.1"}])

    def test_non_items_do_not_require_valid_quantities(self):
        self.assertEqual(self.rows(
            "drawing_ref,quantity,line_type\nH1,invalid,service\n,invalid,item\n"
        ), [])

    def test_non_stock_items_are_included(self):
        self.assertEqual(self.rows(
            "drawing_ref,quantity,line_type\nH1,2,item\nH1,3,item (non-stock)\n"
        ), [{"designation": "H1", "quantity": "5"}])

    def test_combined_designation_is_not_split(self):
        self.assertEqual(self.rows("drawing_ref,quantity,line_type\n381-3/381-2,9,item\n"),
                         [{"designation": "381-3/381-2", "quantity": "9"}])

    def test_excludes_non_items(self):
        text = "drawing_ref,quantity,line_type\nH1,2,item\n"
        for kind in ("alternative to pos 1", "suggestion", "equivalent (likvärdig)", "service", ""):
            text += f"H1,99,{kind}\n"
        self.assertEqual(self.rows(text), [{"designation": "H1", "quantity": "2"}])

    def test_blank_reference_skipped(self):
        self.assertEqual(self.rows("drawing_ref,quantity,line_type\n,3,item\n  ,4,item\n"), [])

    def test_trim_bom_quotes_and_sort(self):
        text = '\ufeffdrawing_ref,quantity,line_type,description\n KL2 , 2 , item ,"quoted, text"\nH1,1,item,x\n'
        self.assertEqual(self.rows(text), [
            {"designation": "H1", "quantity": "1"},
            {"designation": "KL2", "quantity": "2"},
        ])

    def test_zero_quantity(self):
        self.assertEqual(self.rows("drawing_ref,quantity,line_type\nH1,0,item\n"),
                         [{"designation": "H1", "quantity": "0"}])

    def test_header_only(self):
        self.assertEqual(self.rows("drawing_ref,quantity,line_type\n"), [])

    def test_invalid_quantities_fail_without_partial_output(self):
        for quantity in ("", "abc", "-1", "NaN", "Infinity", "-Infinity"):
            with self.subTest(quantity=quantity):
                result = self.run_csv(
                    f"drawing_ref,quantity,line_type\nH1,2,item\nH2,{quantity},item\n"
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("3", result.stderr)

    def test_missing_headers(self):
        for text in ("", "designation,quantity\nH1,1\n", "drawing_ref,line_type\nH1,item\n"):
            with self.subTest(text=text):
                result = self.run_csv(text)
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(result.stderr.strip())
                self.assertEqual(result.stdout, "")

    def test_missing_file(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "/nonexistent/quote.csv"],
            capture_output=True, text=True, timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip())

    def test_usage(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip())

    def test_real_hospital_quote(self):
        text = (ROOT / "project-3-hospital/reference-quote.csv").read_text(encoding="utf-8")
        rows = self.rows(text)
        self.assertEqual(len(rows), 16)
        self.assertEqual(sum(float(row["quantity"]) for row in rows), 286)

    def test_real_health_centre_quote(self):
        text = (ROOT / "project-4-health-centre/reference-quote.csv").read_text(encoding="utf-8")
        rows = self.rows(text)
        self.assertAlmostEqual(sum(float(row["quantity"]) for row in rows), 822.04)


if __name__ == "__main__":
    unittest.main()

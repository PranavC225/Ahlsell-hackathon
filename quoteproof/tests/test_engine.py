import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from quoteproof import engine as e

ROOT = Path(__file__).resolve().parents[2]


class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review = e.build_review(ROOT)
        cls.items = {i['id']: i for i in cls.review['items']}

    def evidence(self, code, kind):
        return [x for x in self.items['designation:' + code]['evidence'] if x['kind'] == kind]

    def test_actual_shelving(self):
        self.assertEqual(self.evidence('H1', 'customer_count')[0]['quantity'], '5')
        for code, rooms, marks in [('H1', 4, 10), ('H2', 12, 12), ('H3', 1, 4)]:
            self.assertEqual(len(self.evidence(code, 'requested_room')), rooms)
            self.assertEqual(len(self.evidence(code, 'drawing_text')), marks)
        self.assertIn('customer_room_mismatch', [i['code'] for i in self.items['designation:H1']['issues']])
        self.assertNotIn('customer_room_mismatch', [i['code'] for i in self.items['designation:H2']['issues']])

    def test_all_rows_and_opaque_entries(self):
        self.assertEqual(self.review['summary']['customer_rows'], 21)
        self.assertEqual(self.review['summary']['quote_rows'], 33)
        evidence = [x for i in self.review['items'] for x in i['evidence']]
        self.assertEqual(sum(x['kind'] == 'customer_count' for x in evidence), 21)
        self.assertEqual(sum(x['kind'] == 'quote_line' for x in evidence), 33)
        opaque = [i for i in self.review['items'] if i['designation'] is None]
        self.assertTrue(opaque)
        self.assertTrue(all('missing_link' in [x['code'] for x in i['issues']] for i in opaque))
        self.assertFalse(any(i['id'] == 'designation:Typ 1' for i in self.review['items']))

    def test_quote_details_and_units(self):
        kl5 = self.evidence('KL5', 'quote_line')[0]
        self.assertIsNone(kl5['article'])
        self.assertEqual(kl5['line_type'], 'item (non-stock)')
        mirror = self.evidence('7', 'quote_line')[0]
        self.assertEqual((mirror['quantity'], mirror['unit'], mirror['article']), ('14.04', 'M2', '35651799'))
        self.assertIn('antal 52 st', mirror['notes'])
        self.assertEqual(self.evidence('23', 'quote_line')[0]['unit'], 'FRP')
        self.assertNotIn('quantity', self.review['summary'])

    def test_determinism_and_locators(self):
        self.assertEqual(self.review, e.build_review(ROOT))
        ids = []
        for item in self.review['items']:
            self.assertEqual(len(item['fingerprint']), 64)
            for ev in item['evidence']:
                ids.append(ev['id'])
                self.assertIn(ev['source'], e.ALLOWED_SOURCES)
                if ev['kind'] == 'drawing_text':
                    self.assertIsNone(ev['quantity'])
                    self.assertEqual(len(ev['locator']['bbox']), 4)
                elif ev['kind'] == 'requested_room':
                    self.assertGreater(ev['locator']['line'], 0)
                    self.assertEqual(ev['locator']['room'], ev['room'])
                else:
                    self.assertGreater(ev['locator']['row'], 1)
        self.assertEqual(len(ids), len(set(ids)))
        json.dumps(self.review)


class FailureTests(unittest.TestCase):
    def test_decimal_exact_and_invalid(self):
        precise = '123456789012345678901234567890.1234567890123456789'
        self.assertEqual(e.quantity(precise, 'test'), precise)
        for text in ('NaN', 'Infinity', '-1', '', '1,2', '1e2'):
            with self.subTest(text=text), self.assertRaises(e.EvidenceError):
                e.quantity(text, 'test')

    def test_csv_malformed(self):
        for text in ('wrong\n1\n', 'a,b\n1\n', 'a,b\n1,2,3\n', 'a,b\n"unterminated,2'):
            with self.subTest(text=text), self.assertRaises(e.EvidenceError):
                e.csv_rows(text, ['a', 'b'], 'synthetic')

    def test_source_rejection_and_missing(self):
        with self.assertRaises(e.EvidenceError):
            e.source_path(ROOT, '../README.md')
        with tempfile.TemporaryDirectory(dir=ROOT / 'quoteproof') as root:
            with self.assertRaisesRegex(e.EvidenceError, 'Missing required'):
                e.build_review(Path(root))

    def test_poppler_errors(self):
        for effect in (FileNotFoundError(), subprocess.TimeoutExpired('pdftotext', 60)):
            with patch.object(e.subprocess, 'run', side_effect=effect), self.assertRaises(e.EvidenceError):
                e.drawing_words(Path('synthetic.pdf'), 'synthetic')
        for code, data in [(1, b''), (0, b'<broken'), (0, b'<html/>'),
                           (0, b'<html xmlns="http://www.w3.org/1999/xhtml"><page><word>H1</word></page></html>')]:
            with patch.object(e.subprocess, 'run', return_value=subprocess.CompletedProcess([], code, data, b'')):
                with self.assertRaises(e.EvidenceError):
                    e.drawing_words(Path('synthetic.pdf'), 'synthetic')

    def test_synthetic_quote_demand_semantics(self):
        original = e.csv_rows
        line_types = ('item', 'item (non-stock)', 'equivalent (likvärdig)',
                      'alternative', 'suggestion', 'service', 'unknown')

        def rows(text, columns, source):
            result = original(text, columns, source)
            if source == e.QUOTE:
                template = result[0][1]
                result = []
                for rownum, line_type in enumerate(line_types, 2):
                    row = copy.deepcopy(template)
                    row.update(position=str(rownum), drawing_ref='H1', line_type=line_type)
                    result.append((rownum, row))
            return result

        with patch.object(e, 'csv_rows', side_effect=rows), patch.object(e, 'drawing_words', return_value=[]):
            review = e.build_review(ROOT)
        item = next(i for i in review['items'] if i['id'] == 'designation:H1')
        quotes = {ev['line_type']: ev for ev in item['evidence'] if ev['kind'] == 'quote_line'}
        self.assertEqual(set(quotes), set(line_types))
        for line_type in line_types:
            with self.subTest(line_type=line_type):
                self.assertEqual(quotes[line_type]['claimed_demand'], line_type in line_types[:2])
                self.assertEqual(quotes[line_type]['quantity'], quotes['item']['quantity'])
        self.assertEqual(review['summary']['quote_rows'], len(line_types))

    def test_synthetic_units_exclusions_and_fingerprint(self):
        original = e.csv_rows
        def rows(text, columns, source):
            result = original(text, columns, source)
            if source == e.QUOTE:
                result = copy.deepcopy(result)
                result[0][1]['drawing_ref'] = 'KL1'
                result[0][1]['unit'] = 'FRP'
                result[1][1]['line_type'] = 'suggestion'
            return result
        with patch.object(e, 'csv_rows', side_effect=rows), patch.object(e, 'drawing_words', return_value=[]):
            review = e.build_review(ROOT)
        items = {i['id']: i for i in review['items']}
        self.assertIn('unit_difference', [x['code'] for x in items['designation:KL1']['issues']])
        self.assertFalse(items['designation:2']['evidence'][0]['claimed_demand'])
        self.assertTrue(any('excluded' in x for x in review['limitations']))
        original_item = next(i for i in e.build_review(ROOT)['items'] if i['id'] == 'designation:KL1')
        self.assertNotEqual(original_item['fingerprint'], items['designation:KL1']['fingerprint'])


if __name__ == '__main__':
    unittest.main()

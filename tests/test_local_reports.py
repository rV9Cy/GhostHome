import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import analyzer


class LocalReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git = patch.object(analyzer, 'git', return_value='')
        self.git.start()
        self.addCleanup(self.git.stop)

    def scan(self, name, contents):
        report = self.root / name
        report.write_text(contents, encoding='utf-8')
        return analyzer.scan_report(str(report), str(self.root))

    def test_jest_counts_all_assertions_but_only_creates_ghosts_for_failures(self):
        suite = {'name': str(self.root / 'tests' / 'clock.test.js'), 'status': 'failed',
                 'assertionResults': [
                     {'status': 'passed', 'title': 'ticks'},
                     {'status': 'pending', 'title': 'is skipped'},
                     {'status': 'failed', 'fullName': 'clock waits',
                      'failureMessages': ['Timed out waiting'], 'location': {'line': 19}},
                 ]}
        result = self.scan('report.json', json.dumps({'testResults': [suite]}))
        self.assertEqual(result['meta']['total'], 3)
        ghost, = result['S']
        self.assertEqual((ghost['n'], ghost['f'], ghost['l'], ghost['t']),
                         ('clock waits', 'tests/clock.test.js', 19, 'timeout'))
        self.assertIn(ghost['fam'], result['F'])

    def test_jest_suite_error_is_not_a_clean_scan(self):
        suite = {'name': 'tests/load.js', 'status': 'failed', 'message': 'Cannot import module',
                 'assertionResults': []}
        result = self.scan('report.json', json.dumps({'testResults': [suite]}))
        self.assertEqual(result['meta']['total'], 0)
        self.assertEqual([g['c'] for g in result['S']], ['Cannot import module'])

    def test_empty_report_and_unrelated_json_are_distinct(self):
        self.assertEqual(self.scan('empty.json', '{"testResults": []}')['S'], [])
        with self.assertRaisesRegex(ValueError, 'testResults'):
            self.scan('other.json', '{"version": 1}')

    def test_xml_still_uses_junit_importer(self):
        xml = '<testsuite><testcase name="test_a"><failure message="failed"/></testcase></testsuite>'
        result = self.scan('result.xml', xml)
        self.assertEqual(result['meta']['total'], 1)
        self.assertEqual(result['S'][0]['n'], 'test_a')

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from junit_coverage_diff import diff, inventory, parse_report

SCRIPT = Path(__file__).resolve().parents[1] / 'junit_coverage_diff.py'


class JUnitCoverageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='junit coverage ')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def write(self, name, source):
        path = self.root / name
        path.write_bytes(source)
        return path

    def test_nested_and_namespaced_suites(self):
        source = b'''<testsuites xmlns="urn:example" tests="99">
          <testsuite name="outer"><testsuite name="inner">
            <testcase name="a"><failure/></testcase><testcase classname="C" name="b"><error/></testcase>
            <testcase name="c"><skipped/></testcase>
          </testsuite></testsuite>
        </testsuites>'''
        self.assertEqual(list(parse_report(source)), [
            (('inner', 'a'), 'failed'), (('C', 'b'), 'error'), (('inner', 'c'), 'skipped'),
        ])

    def test_accepts_direct_cases_ignores_logs_and_suite_totals(self):
        source = b'''<testsuites tests="88"><testcase classname="test" name="a&amp;b">
        <system-out><testcase name="ignored"/></system-out></testcase></testsuites>'''
        self.assertEqual(list(parse_report(source)), [(('test', 'a&b'), 'passed')])

    def test_rejects_invalid_xml_and_dtd(self):
        invalid = [
            (b'<not-junit/>', ValueError),
            (b'<testsuites', ET.ParseError),
            (b'<testsuite><testcase/></testsuite>', ValueError),
            (b'<testsuite><testcase name="a"><failure/><skipped/></testcase></testsuite>', ValueError),
            (b'<!DOCTYPE testsuites><testsuites/>', ValueError),
            (b'\xff', UnicodeError),
        ]
        for source, error in invalid:
            with self.subTest(source=source), self.assertRaises(error):
                list(parse_report(source))
        self.assertEqual(list(parse_report(b'<testsuites><!-- <!DOCTYPE --> </testsuites>')), [])

    def test_inventories_shards_without_deduplicating_cases(self):
        one = self.write('one.xml', b'<testsuite name="a"><testcase name="b"/></testsuite>')
        two = self.write('two.xml', b'<testsuite name="a"><testcase name="b"><skipped/></testcase></testsuite>')
        self.assertEqual(inventory([one, two]), {('a', 'b'): Counter(passed=1, skipped=1)})
        with self.assertRaisesRegex(ValueError, 'distinct'):
            inventory([one, one])
        with self.assertRaisesRegex(ValueError, 'readable regular'):
            inventory([self.root])

    def test_additions_cannot_offset_a_removed_or_skipped_case(self):
        before = {('a','kept'): Counter(passed=1), ('a','missing'): Counter(passed=1), ('a','skip'): Counter(passed=1)}
        after = {('a','kept'): Counter(passed=1), ('a','extra'): Counter(passed=1), ('a','skip'): Counter(skipped=1)}
        result = diff(before, after)
        self.assertEqual(result['before_cases'], result['after_cases'])
        self.assertFalse(result['passed'])
        self.assertEqual(result['lost_execution_records'], 2)

    def test_failed_and_errored_count_as_non_skipped_reports(self):
        case = ('suite', 'repeated')
        before = {case: Counter(passed=2, skipped=1)}
        after = {case: Counter(failed=1, error=1, skipped=1)}
        self.assertTrue(diff(before, after)['passed'])
        after[case]['error'] = 0
        self.assertEqual(diff(before, after)['lost_execution_records'], 1)
        with self.assertRaisesRegex(ValueError, 'Baseline needs'):
            diff({case: Counter(skipped=2)}, after)

    def test_cli_success_coverage_loss_and_bad_reports_use_distinct_exit_codes(self):
        before = self.write('before.xml', b'<testsuite name="a"><testcase name="keep"/></testsuite>')
        after = self.write('after.xml', b'<testsuite name="a"/>')
        invalid = self.write('bad.xml', b'<broken')
        def run(*args):
            return subprocess.run([sys.executable, '-I', str(SCRIPT), *map(str,args)],
                                  cwd=self.root, check=False, capture_output=True, text=True)
        self.assertEqual(run('diff', '--before', before, '--after', before).returncode, 0)
        loss = run('diff', '--before', before, '--after', after, '--json')
        self.assertEqual(loss.returncode, 1, loss.stderr)
        self.assertEqual(json.loads(loss.stdout)['lost_execution_records'], 1)
        self.assertEqual(run('diff', '--before', before, '--after', invalid).returncode, 2)
        demo = run('demo', '--json')
        self.assertEqual(demo.returncode, 0, demo.stderr)
        self.assertTrue(json.loads(demo.stdout)['synthetic'])

#!/usr/bin/env python3
"""Compare test case coverage between two groups of JUnit XML reports."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from xml.etree import ElementTree

MAX_REPORTS = 64
MAX_BYTES = 16 * 1024 * 1024
MAX_CASES = 100_000
STATUSES = ('passed', 'failed', 'error', 'skipped')


class NoDoctype(ElementTree.TreeBuilder):
    def doctype(self, name, public_id, system_id):
        raise ValueError('DOCTYPE declarations are unsupported.')


def local_name(tag):
    return tag.rsplit('}', 1)[-1]


def parse_report(data):
    """Yield ((class name, test name), reported outcome) from supported JUnit elements."""
    if len(data) > MAX_BYTES:
        raise ValueError('Report exceeds 16 MiB.')
    source = data.decode('utf-8-sig')
    if '\x00' in source:
        raise ValueError('Report must be UTF-8 XML without NUL characters.')
    root = ElementTree.fromstring(source, parser=ElementTree.XMLParser(target=NoDoctype()))
    if local_name(root.tag) not in ('testsuite', 'testsuites'):
        raise ValueError('Expected a testsuite or testsuites root.')

    # Walk only suite containers so test-like payloads inside logs remain irrelevant.
    pending = [(root, '')]
    while pending:
        element, suite_name = pending.pop()
        tag = local_name(element.tag)
        if tag == 'testcase':
            name = element.get('name', '')
            group = element.get('classname') or suite_name
            if not name.strip() or len(name) > 1024 or len(group) > 1024:
                raise ValueError('Each testcase needs a name and identifiers of at most 1,024 characters.')
            outcomes = {local_name(child.tag) for child in element}
            markers = outcomes & {'failure', 'error', 'skipped'}
            if len(markers) > 1:
                raise ValueError('A testcase has conflicting outcome elements.')
            marker = next(iter(markers), None)
            status = {'failure': 'failed', 'error': 'error', 'skipped': 'skipped'}.get(marker, 'passed')
            yield (group, name), status
        else:
            if tag == 'testsuite':
                suite_name = element.get('name') or suite_name
            pending.extend(
                (child, suite_name) for child in reversed(element)
                if local_name(child.tag) in ('testsuite', 'testsuites', 'testcase')
            )


def inventory(reports):
    try:
        paths = [Path(report).resolve() for report in reports]
    except (OSError, RuntimeError) as exc:
        raise ValueError('Could not resolve report paths.') from exc
    if not 1 <= len(paths) <= MAX_REPORTS or len(set(paths)) != len(paths):
        raise ValueError('Provide 1 to 64 distinct report paths on each side.')
    cases = defaultdict(Counter)
    seen = 0
    for path in paths:
        try:
            if not path.is_file():
                raise ValueError('Expected a readable regular report file.')
            with path.open('rb') as stream:
                data = stream.read(MAX_BYTES + 1)
            for identity, outcome in parse_report(data):
                seen += 1
                if seen > MAX_CASES:
                    raise ValueError('Combined reports exceed 100,000 test case records.')
                cases[identity][outcome] += 1
        except (OSError, ValueError, ElementTree.ParseError) as exc:
            raise ValueError(f'{path.name!r}: {exc}') from exc
    return cases


def executed(counts):
    return sum(counts[status] for status in STATUSES if status != 'skipped')


def diff(before, after):
    if not any(executed(counts) for counts in before.values()):
        raise ValueError('Baseline needs at least one non-skipped test case.')
    changes = []
    for group, name in sorted(before.keys() | after.keys()):
        key = (group, name)
        old = before.get(key, Counter())
        new = after.get(key, Counter())
        if old == new:
            continue
        changes.append({
            'group': group, 'name': name,
            'before': {status: old[status] for status in STATUSES},
            'after': {status: new[status] for status in STATUSES},
            'lost_execution_records': max(0, executed(old) - executed(new)),
        })
    lost = sum(row['lost_execution_records'] for row in changes)
    return {
        'format': 1,
        'before_cases': sum(sum(counts.values()) for counts in before.values()),
        'after_cases': sum(sum(counts.values()) for counts in after.values()),
        'lost_execution_records': lost,
        'passed': lost == 0,
        'changes': changes,
    }


def demo():
    before = b"""<testsuite name="Synthetic checkout">
      <testcase name="find product"/><testcase name="apply coupon"/>
      <testcase name="confirm order"/>
    </testsuite>"""
    after = b"""<testsuite name="Synthetic checkout">
      <testcase name="find product"/><testcase name="confirm order"><skipped/></testcase>
      <testcase name="preview receipt"/>
    </testsuite>"""
    inventories = []
    for source in (before, after):
        cases = defaultdict(Counter)
        for identity, outcome in parse_report(source):
            cases[identity][outcome] += 1
        inventories.append(cases)
    return {'synthetic': True, **diff(*inventories)}


def format_counts(counts):
    return ', '.join(f'{value} {status}' for status, value in counts.items() if value) or 'absent'


def print_text(report):
    if report.get('synthetic'):
        print('Synthetic JUnit comparison')
    print(f"Test case records: {report['before_cases']} -> {report['after_cases']}")
    outcome = 'PASS' if report['passed'] else 'FAIL'
    print(f"{outcome} | {report['lost_execution_records']} fewer non-skipped records for baseline tests")
    for row in report['changes']:
        key = json.dumps([row['group'], row['name']])
        if sum(row['after'].values()) == 0:
            label = 'MISSING'
        elif sum(row['before'].values()) == 0:
            label = 'ADDED'
        elif row['lost_execution_records']:
            label = 'REDUCED'
        else:
            label = 'CHANGED'
        print(f"  {label} {key}: {format_counts(row['before'])} -> {format_counts(row['after'])}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    compare = commands.add_parser('diff', help='compare baseline and candidate reports')
    compare.add_argument('--before', nargs='+', required=True, metavar='XML')
    compare.add_argument('--after', nargs='+', required=True, metavar='XML')
    sample = commands.add_parser('demo', help='show a visibly synthetic example')
    for command in (compare, sample):
        command.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        report = demo() if args.command == 'demo' else diff(inventory(args.before), inventory(args.after))
    except ValueError as exc:
        message = ''.join(char if char.isprintable() else ' ' for char in str(exc))
        print('junit-coverage-diff: ' + message, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_text(report)
    return 0 if report['passed'] or args.command == 'demo' else 1


if __name__ == '__main__':
    sys.exit(main())

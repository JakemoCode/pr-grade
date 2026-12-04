#!/usr/bin/env python3
"""Unit tests for history_replay.py: a changed reader run over what earlier versions wrote.

    python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'
sys.path.insert(0, str(SCRIPTS))
import grade_mode  # noqa: E402
import history_replay  # noqa: E402

# A record is `- Rec <n>`, optionally tagged `| <tag>`, with one value per nested line.
BASE_READER = '''import re

def problems(text):
    found = []
    for line in text.splitlines():
        if line.startswith('- Rec ') and ' | ' in line:
            found.append(f'record {line!r} takes no tag')
        elif line.startswith('  - '):
            value = line[4:]
            if not (value == 'fixed' or value.startswith('declined: ') or re.fullmatch(r'issue #\\d+', value)):
                found.append(f'value {value!r} is unknown')
    return found
'''
# The head adds the `guard` tag, whose records take `record only`, and stops reading `issue #N`. Its
# defect: a guard record still takes every old value.
HEAD_READER = '''def problems(text):
    found, tag = [], None
    for line in text.splitlines():
        if line.startswith('- Rec '):
            tag = line.partition(' | ')[2] or None
            if tag not in (None, 'guard'):
                found.append(f'record {line!r} has tag {tag!r}')
        elif line.startswith('  - '):
            value = line[4:]
            if value == 'record only':
                if tag != 'guard':
                    found.append(f'value {value!r} needs a guard record')
            elif not (value == 'fixed' or value.startswith('declined: ')):
                found.append(f'value {value!r} is unknown')
    return found
'''
# The head as it should be: a guard record takes `record only` alone, and says so naming the value.
STRICT_READER = HEAD_READER.replace("""            elif not (value == 'fixed'""", """            elif tag == 'guard':
                found.append(f'value {value!r} is not for a guard record')
            elif not (value == 'fixed'""")
CHECK = '''import importlib.util, json, sys
spec = importlib.util.spec_from_file_location('reader', sys.argv[1] + '/fmt/reader.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
print(json.dumps([reader.problems(text) for text in json.load(open(sys.argv[2]))]))
'''
TEST_AT_HEAD = 'GUARDED = "- Rec 1 | guard\\n  - record only\\n"\n'


def git(root: Path, *args: str) -> str:
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=root, check=True,
                          capture_output=True, text=True).stdout


def fmt(**overrides) -> dict:
    return {'name': 'records', 'readers': ['fmt/reader.py'],
            'check': [sys.executable, 'check.py', '{tree}', '{instances}'],
            'instances': [{'files': 'records/*.txt'}],
            'records': r'- (?P<type>Rec) \d+(?P<kind>(?: \| \w+)*)',
            'values': r'  - (?P<value>[\w :#]+)', **overrides}


class ReportTest(unittest.TestCase):
    """A repository whose branch changes the reader of `records/*.txt` and adds the `guard` tag."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name).resolve() / 'repo'
        (self.repo / 'fmt').mkdir(parents=True)
        (self.repo / 'records').mkdir()
        git(self.repo, 'init', '-q', '-b', 'main')
        (self.repo / 'check.py').write_text(CHECK)
        (self.repo / 'fmt/reader.py').write_text(BASE_READER)
        (self.repo / 'records/a.txt').write_text('- Rec 1\n  - fixed\n  - declined: out of scope\n')
        (self.repo / 'records/b.txt').write_text('- Rec 1\n  - issue #4\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'base')
        self.fork = git(self.repo, 'rev-parse', 'HEAD').strip()
        (self.repo / 'fmt/reader.py').write_text(HEAD_READER)
        (self.repo / 'fmt/test_reader.py').write_text(TEST_AT_HEAD)
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'guard')
        self.head = git(self.repo, 'rev-parse', 'HEAD').strip()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def report(self, *formats: dict, changed: list[str] | None = None) -> list[str]:
        changed = ['fmt/reader.py', 'fmt/test_reader.py'] if changed is None else changed
        return history_replay.report(self.repo, self.fork, self.head, {'formats': list(formats)}, changed)

    def test_a_branch_that_touches_no_declared_reader_gets_nothing(self) -> None:
        self.assertEqual(self.report(fmt(), changed=['check.py']), [])

    def test_a_repository_that_declares_no_format_gets_nothing(self) -> None:
        self.assertEqual(history_replay.report(self.repo, self.fork, self.head, grade_mode.load_config(self.repo),
                                               ['fmt/reader.py']), [])

    def test_the_replay_names_an_instance_the_base_accepts_and_the_head_refuses(self) -> None:
        out = '\n'.join(self.report(fmt()))
        self.assertIn('read 2 recorded instances. The head refuses 1 the base accepts, and accepts 0', out)
        self.assertIn("- records/b.txt: value 'issue #4' is unknown", out)

    def test_the_transplant_runs_recorded_values_through_the_new_kind(self) -> None:
        out = self.report(fmt())
        self.assertIn('Transplant, kind ` | guard` of `Rec` records, which the change adds. Each value ran through '
                      'the head reader in records/a.txt, under the new kind and under the record\'s own kind ``:', out)
        self.assertIn('- `declined: ...` (1 recorded): new kind accepted; own kind accepted', out)
        self.assertIn('- `fixed` (1 recorded): new kind accepted; own kind accepted', out)
        self.assertIn("- `issue #N` (1 recorded): new kind refused: value '<value>' is unknown; "
                      "own kind refused: value '<value>' is unknown", out)
        self.assertIn("- `record only` (new in this change): new kind accepted; own kind refused: value '<value>' "
                      'needs a guard record', out)
        self.assertIn('The new kind accepts 2 of the 2 values the old kind accepts.', '\n'.join(out))

    def test_a_new_kind_that_refuses_every_old_value_reads_as_refusing_them(self) -> None:
        # No value is new here, so every value draws the same masked refusal under the new kind; that is
        # the kind refusing the values, not the carrier's own problem.
        (self.repo / 'fmt/reader.py').write_text(STRICT_READER)
        (self.repo / 'fmt/test_reader.py').write_text('GUARDED = "- Rec 1 | guard\\n"\n')
        git(self.repo, 'commit', '-q', '-am', 'strict')
        self.head = git(self.repo, 'rev-parse', 'HEAD').strip()
        out = self.report(fmt())
        self.assertIn("- `fixed` (1 recorded): new kind refused: value '<value>' is not for a guard record; "
                      'own kind accepted', out)
        self.assertIn('The new kind accepts 0 of the 2 values the old kind accepts.', '\n'.join(out))

    def test_a_carrier_holding_the_example_value_does_not_read_its_other_findings_as_refusals(self) -> None:
        # The carrier's second value is also the newest `issue #N`, the example the transplant runs. Masking
        # that text for one value alone used to drop the carrier's problem from the intersection, and the
        # problem then read as the new kind refusing `fixed`.
        git(self.repo, 'checkout', '-q', self.fork)
        git(self.repo, 'rm', '-q', 'records/a.txt', 'records/b.txt')
        (self.repo / 'records').mkdir(exist_ok=True)
        (self.repo / 'records/c.txt').write_text('- Rec 1\n  - fixed\n  - issue #5\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'one recorded instance')
        self.fork = git(self.repo, 'rev-parse', 'HEAD').strip()
        git(self.repo, 'cherry-pick', self.head)
        self.head = git(self.repo, 'rev-parse', 'HEAD').strip()
        out = self.report(fmt())
        self.assertIn('- `fixed` (1 recorded): new kind accepted; own kind accepted', out)
        # The example value is itself refused, so its refusal still shows beside the carrier's identical one.
        self.assertIn("- `issue #N` (1 recorded): new kind refused: value '<value>' is unknown; "
                      "own kind refused: value '<value>' is unknown", out)
        self.assertIn('The new kind accepts 1 of the 1 values the old kind accepts.', '\n'.join(out))

    def test_a_change_adding_two_kinds_gets_a_transplant_for_each(self) -> None:
        (self.repo / 'fmt/test_reader.py').write_text(TEST_AT_HEAD + 'OTHER = "- Rec 2 | other\\n"\n')
        git(self.repo, 'commit', '-q', '-am', 'a second kind')
        self.head = git(self.repo, 'rev-parse', 'HEAD').strip()
        out = '\n'.join(self.report(fmt()))
        self.assertNotIn('The replay stopped', out)
        self.assertEqual(out.count('Transplant, kind'), 2, out)

    def test_a_reader_the_base_lacks_still_gets_the_transplant(self) -> None:
        # A path the base lacks is left out of the extract; the replay runs while the base holds the reader.
        self.assertIn('Replay:', '\n'.join(self.report(fmt(tree=['fmt', 'nowhere']))))
        lacking = '\n'.join(self.report(fmt(tree=['nowhere'])))
        self.assertIn('Note: the base commit holds none of nowhere, so there is no base reader', lacking)
        self.assertNotIn('Replay:', lacking)
        self.assertIn('Transplant, kind ` | guard` of `Rec` records', lacking)

    def test_an_optional_value_group_that_did_not_match_is_skipped(self) -> None:
        out = '\n'.join(self.report(fmt(values=r'(?P<value>zzz)?  - ')))
        self.assertNotIn('The replay stopped', out)
        self.assertIn('Transplant, kind ` | guard`', out)

    def test_a_kind_an_unchanged_base_file_holds_is_not_new(self) -> None:
        git(self.repo, 'checkout', '-q', self.fork)
        (self.repo / 'kinds.txt').write_text('- Rec 1 | guard\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'the guard kind, documented')
        self.fork = git(self.repo, 'rev-parse', 'HEAD').strip()
        git(self.repo, 'cherry-pick', self.head)
        self.head = git(self.repo, 'rev-parse', 'HEAD').strip()
        self.assertIn('Transplant: the change adds no kind of record that the recorded instances and the base lack.',
                      self.report(fmt()))

    def test_a_kind_the_base_already_wrote_is_not_new(self) -> None:
        (self.repo / 'records/c.txt').write_text('- Rec 1 | guard\n  - fixed\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '--amend', '--no-edit')
        self.head = git(self.repo, 'rev-parse', 'HEAD').strip()
        git(self.repo, 'checkout', '-q', '-b', 'later', self.fork)
        out = '\n'.join(history_replay.report(self.repo, self.fork, self.head, {'formats': [fmt()]},
                                              ['fmt/reader.py']))
        # c.txt is not at the fork, so it is no instance; the kind is still new against the base.
        self.assertIn('Transplant, kind ` | guard`', out)

    def test_a_kind_a_recorded_instance_holds_is_not_new(self) -> None:
        (self.repo / 'records/c.txt').write_text('- Rec 1 | guard\n  - fixed\n')
        git(self.repo, 'checkout', '-q', self.fork)
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'an old guard record')
        self.fork = git(self.repo, 'rev-parse', 'HEAD').strip()
        out = '\n'.join(history_replay.report(self.repo, self.fork, self.head, {'formats': [fmt()]},
                                              ['fmt/reader.py']))
        self.assertIn('Transplant: the change adds no kind of record', out)

    def test_without_both_regexes_only_the_replay_runs(self) -> None:
        out = '\n'.join(self.report(fmt(records=None)))
        self.assertIn('Replay:', out)
        self.assertNotIn('Transplant', out)

    def test_a_check_that_fails_is_a_note_not_a_crash(self) -> None:
        out = '\n'.join(self.report(fmt(check=[sys.executable, '-c', 'import sys; sys.exit("boom")'])))
        self.assertIn('The replay failed, so nothing was replayed:', out)
        self.assertIn('exited 1: boom, from `', out)

    def test_a_check_that_raises_names_the_error_not_the_frames(self) -> None:
        out = '\n'.join(self.report(fmt(check=[sys.executable, '-c', 'import missing_reader_module'])))
        self.assertIn("exited 1: ModuleNotFoundError: No module named 'missing_reader_module', from `", out)

    def test_a_check_printing_the_wrong_shape_is_a_note(self) -> None:
        out = '\n'.join(self.report(fmt(check=[sys.executable, '-c', 'print("[]")'])))
        self.assertIn('not one list of problem strings per instance (2)', out)

    def test_a_malformed_format_is_named_even_when_untouched(self) -> None:
        out = self.report({'name': 'odd', 'readers': 'fmt/reader.py'}, changed=['check.py'])
        self.assertEqual(out, ["Note: format 'odd' needs `readers` as a list of strings in .claude/pr-grade.json, "
                               'so it was not replayed.'])

    def test_a_missing_gh_is_a_note(self) -> None:
        def run(command, *args, **kwargs):
            raise FileNotFoundError(2, 'No such file or directory', command[0])

        with mock.patch.object(history_replay.subprocess, 'run', run):
            found, notes = history_replay.instances(self.repo, self.fork, {'instances': [{'prBodies': 3}]}, None)
        self.assertEqual(found, [])
        self.assertEqual(len(notes), 1)
        self.assertIn('pull request bodies were not read: gh did not start:', notes[0])

    def test_a_bad_pattern_stops_its_format_not_the_grade(self) -> None:
        out = self.report(fmt(records='(?P<kind>'), fmt(name='second', records=None))
        # re.error is the runtime's name for the class: `error` up to Python 3.13, `PatternError` from 3.14.
        self.assertIn('The replay stopped, so this format is not replayed: '
                      f'{re.error.__name__}: missing ), unterminated subpattern at position 0', out)
        self.assertIn('### second (reader: fmt/reader.py)', out)

    def test_formats_that_is_not_a_list_is_a_note(self) -> None:
        out = history_replay.report(self.repo, self.fork, self.head, {'formats': 5}, ['fmt/reader.py'])
        self.assertEqual(out, ['Note: a format is 5, not an object in .claude/pr-grade.json, so it was not replayed.'])

    def test_values_new_in_the_change_are_capped(self) -> None:
        (self.repo / 'fmt/values.txt').write_text(''.join(f'  - word{n:03}\n' for n in range(300)))
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'many values')
        self.head = git(self.repo, 'rev-parse', 'HEAD').strip()
        rows = [line for line in self.report(fmt()) if line.endswith('accepted') or 'refused' in line]
        self.assertLessEqual(sum('(new in this change)' in row for row in rows), history_replay.VALUES_SHOWN)

    def test_an_unknown_source_is_a_note(self) -> None:
        out = self.report(fmt(instances=[{'rows': 'x'}, {'files': 'records/*.txt'}]))
        self.assertIn('Note: an instance source names no known key: {"rows": "x"}', out)

    def test_lines_reads_each_non_empty_line_as_an_instance(self) -> None:
        found, notes = history_replay.instances(self.repo, self.fork, {'instances': [{'lines': 'records/a.txt'}]}, None)
        self.assertEqual((found, notes), ([('records/a.txt:1', '- Rec 1'), ('records/a.txt:2', '  - fixed'),
                                          ('records/a.txt:3', '  - declined: out of scope')], []))

    def test_pull_request_bodies_are_read_oldest_first_and_before_drops_later_ones(self) -> None:
        prs = [{'number': 9, 'body': 'nine', 'mergedAt': '2026-10-09T00:00:00Z'},
               {'number': 7, 'body': 'seven', 'mergedAt': '2026-10-07T00:00:00Z'},
               {'number': 8, 'body': None, 'mergedAt': '2026-10-08T00:00:00Z'}]
        real = subprocess.run

        def run(command, *args, **kwargs):
            if command[0] == 'gh':
                return subprocess.CompletedProcess(command, 0, json.dumps(prs), '')
            return real(command, *args, **kwargs)

        with mock.patch.object(history_replay.subprocess, 'run', run):
            found, _ = history_replay.instances(self.repo, self.fork, {'instances': [{'prBodies': 3}]},
                                                '2026-10-09T00:00:00Z')
        self.assertEqual(found, [('PR #7', 'seven'), ('PR #8', '')])

    def test_before_compares_times_not_strings(self) -> None:
        # 23:30Z is 01:30 at +02:00, after the cutoff, though it sorts before it as text.
        prs = [{'number': 7, 'body': 'seven', 'mergedAt': '2026-10-08T23:30:00Z'}]
        with mock.patch.object(history_replay.subprocess, 'run', self.fake_gh(json.dumps(prs))):
            found, _ = history_replay.instances(self.repo, self.fork, {'instances': [{'prBodies': 3}]},
                                                '2026-10-09T01:00:00+02:00')
        self.assertEqual(found, [])

    def test_unreadable_gh_output_is_a_note_and_other_sources_still_read(self) -> None:
        source = {'instances': [{'prBodies': 3}, {'files': 'records/b.txt'}]}
        with mock.patch.object(history_replay.subprocess, 'run', self.fake_gh('warning: rate limit\n[]')):
            found, notes = history_replay.instances(self.repo, self.fork, source, None)
        self.assertEqual(found, [('records/b.txt', '- Rec 1\n  - issue #4\n')])
        self.assertEqual(len(notes), 1)
        self.assertIn('pull request bodies were not read: gh printed', notes[0])

    def fake_gh(self, stdout: str):
        real = subprocess.run

        def run(command, *args, **kwargs):
            if command[0] == 'gh':
                return subprocess.CompletedProcess(command, 0, stdout, '')
            return real(command, *args, **kwargs)
        return run

    def test_a_failing_gh_is_a_note(self) -> None:
        def run(command, *args, **kwargs):
            return subprocess.CompletedProcess(command, 1, '', 'not logged in')

        with mock.patch.object(history_replay.subprocess, 'run', run):
            found, notes = history_replay.instances(self.repo, self.fork, {'instances': [{'prBodies': 3}]}, None)
        self.assertEqual(found, [])
        self.assertEqual(notes, ['pull request bodies were not read: gh exited 1: not logged in'])

    def test_the_base_reader_runs_from_the_base_commit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tree = history_replay.base_tree(self.repo, self.fork, fmt(), Path(tmp))
            # The reader's directory as the base held it: no records, and no test the head added.
            self.assertEqual({p.relative_to(tree).as_posix(): p.read_text() for p in tree.rglob('*') if p.is_file()},
                             {'fmt/reader.py': BASE_READER})


class MaskTest(unittest.TestCase):
    def test_a_value_is_masked_only_where_it_stands_alone(self) -> None:
        self.assertEqual(history_replay.mask('value 1 at line 12', '1'), 'value <value> at line 12')

    def test_an_empty_value_masks_nothing(self) -> None:
        self.assertEqual(history_replay.mask('value at line 12', ''), 'value at line 12')


class ShapeTest(unittest.TestCase):
    def test_hashes_numbers_and_reasons_fold(self) -> None:
        cases = {'fixed in 8d957ce, red 3a1f2c9': 'fixed in <sha>, red <sha>', 'issue #12': 'issue #N',
                 'declined: both callers read it': 'declined: ...', 'decision WP-24-D29': 'decision WP-N-DN'}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(history_replay.shape(value), expected)


if __name__ == '__main__':
    unittest.main()

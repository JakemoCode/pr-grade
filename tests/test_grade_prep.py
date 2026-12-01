#!/usr/bin/env python3
"""Unit tests for grade_prep.py: one call that builds every grader's dispatch.

    python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'
sys.path.insert(0, str(SCRIPTS))
import grade_prep  # noqa: E402

LENSES = grade_prep.grade_block.DEFAULT_LENSES
REST = [lens for lens in LENSES if lens not in ('L1', 'L2', 'L7')]


def git(root: Path, *args: str) -> str:
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=root, check=True,
                          capture_output=True, text=True).stdout


class GroupsTest(unittest.TestCase):
    def test_fan_out_without_a_table_uses_the_three_default_groups(self) -> None:
        self.assertEqual(grade_prep.groups_for('fan-out', LENSES, None, []), grade_prep.DEFAULT_GROUPS)

    def test_the_lens_files_table_names_the_groups(self) -> None:
        table = ('## Fan-out groups\n\n| Group | Lenses | Shared reading |\n|---|---|---|\n'
                 f"| Timing | L1, L2, L7 | x |\n| Everything else | {', '.join(REST)} | y |\n\n## Next\n")
        self.assertEqual(grade_prep.groups_for('fan-out', LENSES, table, []),
                         {'timing': ['L1', 'L2', 'L7'], 'everything-else': REST})

    def test_a_lens_no_group_holds_gets_a_grader_of_its_own(self) -> None:
        # A lens the lens file added must not go ungraded because the default groups predate it.
        groups = grade_prep.groups_for('fan-out', [*LENSES, 'L17'], None, [])
        self.assertEqual(groups['other-lenses'], ['L17'])

    def test_a_group_naming_a_lens_the_file_lacks_stops_the_run(self) -> None:
        with self.assertRaises(SystemExit):
            grade_prep.groups_for('fan-out', LENSES, None, ['odd=L1,L12'])

    def test_a_lens_given_to_two_groups_stops_the_run(self) -> None:
        with self.assertRaises(SystemExit):
            grade_prep.groups_for('fan-out', LENSES, None, ['a=L1,L7', 'b=L7'])

    def test_two_groups_with_one_name_stop_the_run(self) -> None:
        with self.assertRaises(SystemExit):
            grade_prep.groups_for('fan-out', LENSES, None, ['Timing=L1', 'timing=L2'])

    def test_one_grader_holds_every_lens_below_fan_out(self) -> None:
        self.assertEqual(grade_prep.groups_for('subagent', LENSES, None, []), {'grade': LENSES})

    def test_a_skipped_lens_reaches_no_group_and_a_group_it_empties_is_dropped(self) -> None:
        self.assertEqual(grade_prep.groups_for('fan-out', LENSES, None, [], ['L2', 'L9', 'L10', 'L4', 'L11', 'L15']),
                         {'timing': ['L1', 'L7', 'L16'], 'lifetime-and-contract': ['L3', 'L5', 'L6', 'L8', 'L14']})

    def test_a_skipped_lens_leaves_the_lens_files_table_too(self) -> None:
        table = f"## Fan-out groups\n\n| Group | Lenses |\n|---|---|\n| Timing | L1, L2, L7 |\n| Rest | {', '.join(REST)} |\n"
        self.assertEqual(grade_prep.groups_for('fan-out', LENSES, table, [], ['L2']),
                         {'timing': ['L1', 'L7'], 'rest': REST})

    def test_one_grader_holds_every_lens_not_skipped(self) -> None:
        self.assertEqual(grade_prep.groups_for('subagent', LENSES, None, [], ['L4']),
                         {'grade': [lens for lens in LENSES if lens != 'L4']})

    def test_a_given_group_naming_a_skipped_lens_stops_the_run(self) -> None:
        with self.assertRaises(SystemExit) as stopped:
            grade_prep.groups_for('fan-out', LENSES, None, ['timing=L1,L2'], ['L2'])
        self.assertIn('L2', str(stopped.exception.code))

    def test_a_skipped_lens_left_out_of_given_groups_gets_no_grader(self) -> None:
        self.assertEqual(grade_prep.groups_for('fan-out', LENSES, None, ['timing=L1,L7'], ['L2', 'L3']),
                         {'timing': ['L1', 'L7'], 'other-lenses': [lens for lens in REST if lens not in ('L3',)]})


class SkipTest(unittest.TestCase):
    def test_skipped_lenses_come_back_in_the_lens_files_order(self) -> None:
        self.assertEqual(grade_prep.skipped_lenses(['L5,L2', 'L3'], LENSES), ['L2', 'L3', 'L5'])

    def test_spaces_after_the_commas_are_allowed(self) -> None:
        self.assertEqual(grade_prep.skipped_lenses(['L2, L3'], LENSES), ['L2', 'L3'])

    def test_nothing_given_skips_nothing(self) -> None:
        self.assertEqual(grade_prep.skipped_lenses([], LENSES), [])

    def test_a_lens_the_file_does_not_define_stops_the_run(self) -> None:
        with self.assertRaises(SystemExit) as stopped:
            grade_prep.skipped_lenses(['L2,L12'], LENSES)
        self.assertIn('L12', str(stopped.exception.code))

    def test_a_word_that_is_not_a_lens_id_stops_the_run(self) -> None:
        # `--skip timing` must not read as skipping nothing.
        with self.assertRaises(SystemExit) as stopped:
            grade_prep.skipped_lenses(['timing'], LENSES)
        self.assertIn('timing', str(stopped.exception.code))

    def test_skipping_every_lens_stops_the_run(self) -> None:
        with self.assertRaises(SystemExit):
            grade_prep.skipped_lenses([','.join(LENSES)], LENSES)


class SymbolTest(unittest.TestCase):
    def test_what_a_caller_writes(self) -> None:
        cases = {'claim': 'claim', 'Store.claim': 'claim', 'Store.__init__': 'Store', 'Store.constructor': 'Store',
                 'run > items.map callback': None, '<anonymous>@12': None, 'main': None, 'Store.__repr__': None}
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(grade_prep.symbol(name), expected)


class CliTest(unittest.TestCase):
    """A Python repository whose branch changes `claim`, adds `fresh`, and touches a shell script."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.repo, self.proofs = base / 'repo', base / 'proofs'
        self.repo.mkdir()
        self.proofs.mkdir()
        git(self.repo, 'init', '-q', '-b', 'main')
        (self.repo / '.claude').mkdir()
        (self.repo / '.claude/pr-grade.json').write_text('{"promptFiles": false, "silent": ["store.py"]}\n')
        (self.repo / 'store.py').write_text('def claim(x):\n    return x\n\n\ndef other():\n    return 1\n')
        (self.repo / 'app.py').write_text('from store import claim\n\nprint(claim(1))\n')
        (self.repo / 'NOTES.md').write_text('Always claim before you release.\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'base')
        git(self.repo, 'checkout', '-q', '-b', 'topic')
        (self.repo / 'store.py').write_text('def claim(x):\n    return x + 1\n\n\ndef other():\n    return 1\n\n\n'
                                            'def fresh():\n    return claim(2)\n')
        (self.repo / 'deploy.sh').write_text('echo hi\n')
        (self.repo / 'package-lock.json').write_text('{}\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'change')

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / 'grade_prep.py'), '--base', 'main', *args], cwd=self.repo,
                              env={**os.environ, 'TMPDIR': str(self.proofs)}, capture_output=True, text=True)

    def prep(self, *args: str) -> str:
        return self.prep_with('--base', 'main', *args)

    def prep_with(self, *args: str, script: Path = SCRIPTS) -> str:
        run = subprocess.run([sys.executable, str(script / 'grade_prep.py'), *args], cwd=self.repo,
                             env={**os.environ, 'TMPDIR': str(self.proofs)}, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def test_it_lists_the_callers_of_a_modified_function_only(self) -> None:
        out = self.prep()
        self.assertIn('- `claim`, defined store.py:1: app.py:1, app.py:3, store.py:10', out)
        # `fresh` is new on the branch and `other` is untouched: neither has a caller worth walking.
        self.assertNotIn('`fresh`', out)
        self.assertNotIn('`other`', out)

    def test_prose_that_uses_a_function_name_is_not_a_caller(self) -> None:
        # NOTES.md writes "claim" as a word; a hit under `notCode` is dropped, as the change command leaves it out.
        self.assertNotIn('NOTES.md', self.prep())

    def test_a_file_countascode_names_is_searched_though_notcode_covers_it(self) -> None:
        (self.repo / 'docs/tools').mkdir(parents=True)
        (self.repo / 'docs/tools/run.py').write_text('from store import claim\n\nclaim(3)\n')
        (self.repo / 'docs/tools/run.md').write_text('claim\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'docs tool')
        config = {**grade_prep.grade_mode.DEFAULTS, 'countAsCode': ['docs/tools/*.py']}
        head = git(self.repo, 'rev-parse', 'HEAD').strip()
        [line] = grade_prep.callers(self.repo, head, {'claim': ['store.py:1']}, config)
        self.assertIn('docs/tools/run.py:3', line)
        self.assertNotIn('run.md', line)

    def test_a_name_with_a_dollar_sign_is_matched_as_a_fixed_string(self) -> None:
        (self.repo / 'app.js').write_text('const items$ = load();\nitems$();\n')
        (self.repo / 'lib.js').write_text('const items = [];\nreturn items\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'js')
        head = git(self.repo, 'rev-parse', 'HEAD').strip()
        [line] = grade_prep.callers(self.repo, head, {'items$': ['app.js:1']}, grade_prep.grade_mode.DEFAULTS)
        self.assertEqual(line, '- `items$`, defined app.js:1: app.js:2')

    def test_code_it_cannot_parse_is_named_not_dropped(self) -> None:
        self.assertIn('- not derived for deploy.sh: no adapter reads this language; search by hand', self.prep())

    def test_the_change_command_leaves_out_lock_files_and_says_so(self) -> None:
        out = self.prep()
        self.assertRegex(out, r"diff [0-9a-f]{40} [0-9a-f]{40} -- \. ':!package-lock\.json'`")
        self.assertIn('lock files left out: package-lock.json', out)

    def test_settled_and_declined_go_into_the_shared_block_as_given(self) -> None:
        out = self.prep('--settled', 'pytest: 3 passed', '--declined', 'rename x: out of scope')
        self.assertIn('Settled at the head, do not re-run: pytest: 3 passed', out)
        self.assertIn('Declined review findings, with reasons: rename x: out of scope', out)

    def test_each_grader_gets_its_own_copy_and_report_path_and_the_l7_holder_gets_the_scan(self) -> None:
        out = self.prep('--groups', 'timing=L1,L2,L7', '--groups', f"rest={','.join(REST)}")
        copies = re.findall(r'- Your proof copy: (\S+)', out)
        self.assertEqual(len(set(copies)), 2)
        for copy in copies:
            self.assertEqual(git(Path(copy), 'rev-parse', 'HEAD').strip(), git(self.repo, 'rev-parse', 'HEAD').strip())
        timing, rest = out.split('===== timing =====')[1].split('===== rest =====')
        self.assertIn('check-then-act candidates (L7)', timing)
        self.assertNotIn('check-then-act candidates (L7)', rest)
        root = Path(re.search(r'^merge: .* merge (\S+)$', out, re.M).group(1))
        meta = json.loads((root / 'grade.json').read_text())
        self.assertEqual((meta['mode'], meta['groups']['rest']), ('subagent', REST))
        self.assertIn(f"- Write your report to: {root / 'timing' / 'grade.md'}", out)
        self.assertIn(f"- Your proofs directory, for each proof test you keep: {root / 'timing' / 'proofs'}", out)
        self.assertIn(f"- Your refuted directory, for each test that refutes a suspect: {root / 'timing' / 'proofs' / 'refuted'}",
                      out)

    def test_a_skipped_lens_gets_no_grader_and_no_proof_copy(self) -> None:
        out = self.prep('--groups', 'timing=L1,L7', '--groups', f"rest={','.join(l for l in REST if l != 'L3')}", '--skip', 'L2,L3')
        self.assertEqual(len(re.findall(r'- Your proof copy: (\S+)', out)), 2)
        self.assertNotIn('===== other-lenses =====', out)
        self.assertIn('skipped: L2, L3', out)
        root = Path(re.search(r'^merge: .* merge (\S+)$', out, re.M).group(1))
        meta = json.loads((root / 'grade.json').read_text())
        self.assertEqual((meta['skipped'], list(meta['groups'])), (['L2', 'L3'], ['timing', 'rest']))
        self.assertEqual(meta['lenses'], LENSES)

    def test_without_skip_grade_json_records_none_skipped(self) -> None:
        root = Path(re.search(r'^merge: .* merge (\S+)$', self.prep(), re.M).group(1))
        self.assertEqual(json.loads((root / 'grade.json').read_text())['skipped'], [])

    def test_a_bad_skip_stops_the_run_before_any_copy_is_made(self) -> None:
        run = self.run_cli('--skip', 'L12')
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('L12', run.stderr)
        self.assertEqual(list(self.proofs.iterdir()), [])

    def test_a_subagent_may_write_to_the_report_path(self) -> None:
        # Claude Code 2.1.286 refuses a subagent's Write to a basename matching this, case-insensitively.
        refused = re.compile(r'^(REPORT|SUMMARY|FINDINGS|ANALYSIS).*\.md$', re.I)
        paths = re.findall(r'^- Write your report to: (\S+)$', self.prep(), re.M)
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(path=path):
                self.assertIsNone(refused.match(Path(path).name))

    def test_the_printed_remove_line_removes_the_copies(self) -> None:
        out = self.prep()
        root = Path(re.search(r'^merge: .* merge (\S+)$', out, re.M).group(1))
        remove = re.search(r'^remove: (.+)$', out, re.M).group(1)
        subprocess.run(remove, shell=True, check=True, capture_output=True)
        self.assertFalse(root.exists())

    def test_the_prompt_carries_every_input_the_agent_description_names(self) -> None:
        # The words tests/test_grade_contract.py holds the agent, its Inputs, and the skill to.
        out = self.prep().lower()
        for word in ('repository', 'lens file', 'base', 'head', 'settled', 'declined', 'callers', 'check_then_act.py',
                     'proof copy', 'proofs directory', 'ambient.py', 'near_miss.py', 'report'):
            with self.subTest(word=word):
                self.assertIn(word, out)

    def test_a_declared_env_sweep_runs_the_changed_tests_in_a_copy_of_its_own(self) -> None:
        (self.repo / 'tests').mkdir()
        (self.repo / 'tests/test_claim.py').write_text('import unittest\nfrom store import claim\n\n\nclass T(unittest.TestCase):\n'
                                                      '    def test_claim(self):\n        self.assertEqual(claim(1), 2)\n')
        (self.repo / '.claude/pr-grade.json').write_text(json.dumps(
            {'promptFiles': False, 'silent': ['store.py'], 'envSweep': {'command': [sys.executable, '-m', 'unittest', '{tests}'], 'timeout': 60}}))
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'a test and a sweep')
        out = self.prep()
        self.assertIn('ambient.py at the head, for L16:', out)
        self.assertIn('Tests the change touches: tests/test_claim.py;', out)
        self.assertIn('- baseline, no perturbation: pass', out)
        self.assertEqual(out.count('- TZ=Pacific/Kiritimati'), 1)
        root = Path(re.search(r'^merge: .* merge (\S+)$', out, re.M).group(1))
        self.assertTrue((root / 'env-sweep' / 'repo' / 'store.py').is_file())
        self.assertNotIn('env-sweep', json.loads((root / 'grade.json').read_text())['groups'])

    def test_a_lens_file_without_l16_gets_no_scan_sweep_or_sweep_copy(self) -> None:
        (self.repo / '.claude/pr-grade-lenses.md').write_text(''.join(f'### {lens}. Lens\n' for lens in LENSES if lens != 'L16'))
        (self.repo / 'tests').mkdir()
        (self.repo / 'tests/test_claim.py').write_text('import unittest\n\n\nclass T(unittest.TestCase):\n'
                                                      '    def test_ok(self):\n        self.assertTrue(True)\n')
        (self.repo / '.claude/pr-grade.json').write_text(json.dumps(
            {'promptFiles': False, 'silent': ['store.py'], 'envSweep': {'command': [sys.executable, '-m', 'unittest', '{tests}'], 'timeout': 60}}))
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'nine lenses and a sweep')
        out = self.prep()
        self.assertNotIn('ambient.py', out)
        root = Path(re.search(r'^merge: .* merge (\S+)$', out, re.M).group(1))
        self.assertFalse((root / 'env-sweep').exists())

    def test_the_near_miss_table_and_second_readers_reach_the_l9_holder_only(self) -> None:
        (self.repo / 'store.py').write_text('def claim(x):\n    return x + 1\n\n\ndef other():\n    return 1\n\n\n'
                                            "def fresh(line):\n    return line.startswith('## Loose ends')\n")
        (self.repo / 'app.py').write_text("from store import claim\n\nprint(claim(1))\nLOOSE = '## Loose ends'\n")
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'a heading reader')
        out = self.prep('--groups', f"correctness=L9,L10", '--groups',
                        f"rest={','.join(lens for lens in LENSES if lens not in ('L9', 'L10'))}")
        shared, correctness = out.split('===== correctness =====')
        correctness, rest = correctness.split('===== rest =====')
        self.assertIn('near_miss.py at the head, for L9:', correctness)
        self.assertIn("- store.py:10 startswith '## Loose ends'", correctness)
        self.assertIn('app.py:4', correctness)
        self.assertNotIn('near_miss.py', shared + rest)

    def test_a_skipped_l9_gets_no_near_miss_table(self) -> None:
        out = self.prep('--skip', 'L9')
        self.assertNotIn('near_miss.py', out)
        self.assertNotIn('### Near misses', out)

    def test_nearmisslens_routes_the_table_to_another_lens(self) -> None:
        (self.repo / '.claude/pr-grade.json').write_text('{"promptFiles": false, "silent": ["store.py"], "nearMissLens": "L4"}\n')
        git(self.repo, 'commit', '-q', '-am', 'route near misses to L4')
        out = self.prep()
        self.assertIn('near_miss.py at the head, for L4:', out)

    def test_without_a_sweep_the_exit_code_list_still_reaches_the_l10_holder(self) -> None:
        out = self.prep()
        self.assertIn('### Exit codes', out)
        self.assertIn('Not run: the repository declares no `envSweep`', out)
        self.assertEqual(len(re.findall(r'^- Your proof copy: ', out, re.M)), 1)

    def test_callers_found_by_hand_join_the_list(self) -> None:
        self.assertIn('- `Mode` type: cli.py:4', self.prep('--callers', '`Mode` type: cli.py:4'))

    def test_two_modified_functions_with_one_name_both_count_as_definitions(self) -> None:
        git(self.repo, 'checkout', '-q', 'main')
        (self.repo / 'other.py').write_text('def claim(y):\n    return y\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'second claim')
        git(self.repo, 'checkout', '-q', 'topic')
        git(self.repo, 'merge', '-q', '--no-edit', 'main')
        (self.repo / 'other.py').write_text('def claim(y):\n    return y * 2\n')
        git(self.repo, 'commit', '-q', '-am', 'change the other claim')
        line = next(l for l in self.prep().splitlines() if l.startswith('- `claim`'))
        self.assertIn('defined other.py:1, store.py:1:', line)
        self.assertNotIn('other.py:1,', line.split(': ', 1)[1])

    def test_a_modified_dunder_is_named_as_not_derived(self) -> None:
        git(self.repo, 'checkout', '-q', 'main')
        (self.repo / 'box.py').write_text('class Box:\n    def __repr__(self):\n        return "a"\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'box')
        git(self.repo, 'checkout', '-q', 'topic')
        git(self.repo, 'merge', '-q', '--no-edit', 'main')
        (self.repo / 'box.py').write_text('class Box:\n    def __repr__(self):\n        return "b"\n')
        git(self.repo, 'commit', '-q', '-am', 'change repr')
        self.assertIn('- not derived for box.py:2 `Box.__repr__`: an entry point or dunder', self.prep())

    def test_a_file_the_author_never_added_is_left_out(self) -> None:
        (self.repo / 'scratch.py').write_text('def claim(z):\n    return z\n')
        out = self.prep()
        self.assertNotIn('scratch.py', out)
        self.assertIn('(3 files;', out)

    def test_a_config_without_ordinary_prints_the_notice_before_the_shared_block(self) -> None:
        out = self.prep()
        self.assertEqual(out.count('notice: no `ordinary` key'), 1)
        self.assertLess(out.index('notice:'), out.index('===== shared block ====='))

    def test_an_empty_config_runs_and_prints_the_notice(self) -> None:
        # load_config reads an empty file as no config; prep used to stop on it after making the copies.
        (self.repo / '.claude/pr-grade.json').write_text('')
        git(self.repo, 'commit', '-q', '-am', 'empty config')
        self.assertIn('notice: no `ordinary` key', self.prep())

    def test_in_thread_prints_no_merge_line(self) -> None:
        (self.repo / '.claude/pr-grade.json').write_text('{"promptFiles": false, "silent": [], "ordinary": ["*"]}\n')
        git(self.repo, 'commit', '-q', '-am', 'nothing silent')
        out = self.prep()
        self.assertIn('mode: in-thread', out)
        self.assertNotIn('notice:', out)
        self.assertNotIn('merge:', out)
        self.assertIn('remove:', out)

    def test_a_regrade_keeps_the_whole_branchs_mode_for_the_block(self) -> None:
        graded = git(self.repo, 'rev-parse', 'HEAD').strip()
        (self.repo / 'README.md').write_text('notes\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'docs only')
        out = self.prep_with('--base', graded, '--branch-base', 'main')
        self.assertIn('mode: in-thread', out)
        self.assertIn('the grade block keeps subagent', out)
        root = Path(re.search(r'^remove: .* remove (\S+)$', out, re.M).group(1))
        self.assertEqual(json.loads((root / 'grade.json').read_text())['mode'], 'subagent')

    def test_a_regrade_leaves_an_excluded_prefix_out_of_the_change_and_its_count(self) -> None:
        graded = git(self.repo, 'rev-parse', 'HEAD').strip()
        (self.repo / 'docs/reviews/grades/abc').mkdir(parents=True)
        (self.repo / 'docs/reviews/grades/abc/grade.md').write_text('kept report\n')
        (self.repo / 'app.py').write_text('from store import claim\n\nprint(claim(2))\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'keep and fix')
        out = self.prep_with('--base', graded, '--exclude-path', 'docs/reviews/grades/')
        self.assertNotIn('docs/reviews/grades/abc', out)
        change = re.search(r'^- Change: `([^`]*)` \((\d+) files', out, re.M)
        self.assertEqual(change.group(2), '1')
        command = shlex.split(change.group(1))
        command.insert(command.index('diff') + 1, '--name-only')
        diffed = subprocess.run(command, capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(diffed, ['app.py'])

    def test_an_excluded_path_still_decides_the_mode(self) -> None:
        # grade_block.py check sizes the mode from every file the pull request touches, so the block must too.
        out = self.prep('--exclude-path', 'store.py', '--exclude-path', 'deploy.sh')
        self.assertIn('mode: subagent', out)
        self.assertRegex(out, r'- Change: `[^`]*` \(1 files')

    def declare_format(self, **config) -> None:
        # A reader that accepts everything, over one recorded instance, so only where its output lands is tested.
        check = [sys.executable, '-c', 'import json, sys; print(json.dumps([[] for _ in json.load(open(sys.argv[2]))]))',
                 '{tree}', '{instances}']
        fmt = {'name': 'store records', 'readers': ['store.py'], 'check': check, 'instances': [{'files': 'app.py'}]}
        (self.repo / '.claude/pr-grade.json').write_text(json.dumps({'promptFiles': False, 'silent': ['store.py'], 'formats': [fmt], **config}))
        git(self.repo, 'commit', '-q', '-am', 'declare a format')

    def test_the_grader_holding_the_old_state_lens_gets_the_replay(self) -> None:
        self.declare_format()
        out = self.prep('--groups', 'timing=L1,L2,L7', '--groups', f"rest={','.join(REST)}")
        before_rest, rest = out.split('===== rest =====')
        self.assertIn('history_replay.py at the head, for L14:\n### store records (reader: store.py)\n'
                      'Replay: the base and head readers read 1 recorded instances.', rest)
        self.assertNotIn('Replay:', before_rest)

    def test_old_state_lens_names_the_lens_that_reads_it(self) -> None:
        self.declare_format(oldStateLens='L4')
        out = self.prep('--groups', 'timing=L1,L2,L7', '--groups', 'reach=L3,L4,L10,L11,L15,L16', '--groups', 'rest=L5,L6,L8,L9,L14')
        self.assertIn('history_replay.py at the head, for L4:', out.split('===== reach =====')[1].split('=====')[0])

    def test_a_skipped_old_state_lens_skips_the_replay(self) -> None:
        self.declare_format()
        out = self.prep('--skip', 'L14')
        self.assertIn('skipped: L14', out)
        self.assertNotIn('Replay:', out)

    def test_an_old_state_lens_no_grader_holds_puts_the_replay_in_the_shared_block(self) -> None:
        self.declare_format(oldStateLens='L12')
        shared = self.prep().split('===== shared block =====')[1].split('\n===== ')[0]
        self.assertIn('No grader holds L12, so every grader reads what history_replay.py found:', shared)
        self.assertIn('Replay: the base and head readers read 1 recorded instances.', shared)

    def test_a_branch_touching_no_declared_reader_gets_no_replay(self) -> None:
        self.declare_format()
        path = self.repo / '.claude/pr-grade.json'
        path.write_text(path.read_text().replace('"readers": ["store.py"]', '"readers": ["other.py"]'))
        git(self.repo, 'commit', '-q', '-am', 'another reader')
        self.assertNotIn('Replay:', self.prep())

    def test_uncommitted_edits_stop_it_before_anything_is_made(self) -> None:
        (self.repo / 'store.py').write_text('changed\n')
        run = self.run_cli()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('uncommitted edits', run.stderr)
        self.assertEqual(list(self.proofs.iterdir()), [])


class PromptFilesTest(unittest.TestCase):
    """CliTest's repository with prompt files on, as they are by default: each grader's prompt goes to a file,
    and the print names it in one line the coordinator passes as the Agent prompt, so it retypes nothing."""

    setUp, tearDown, prep, prep_with, run_cli = (CliTest.setUp, CliTest.tearDown, CliTest.prep, CliTest.prep_with,
                                                 CliTest.run_cli)
    GROUPS = ('--groups', 'timing=L1,L2,L7', '--groups', f"rest={','.join(REST)}")
    # The line carries the diff command, so the grader's first turn reads its file and the change together.
    DISPATCH = re.compile(r'^Read your pr-grade dispatch from (\S+/prompt\.md) and run `git -C \S+ diff [0-9a-f]{40} '
                          r'[0-9a-f]{40} -- \.[^`]*` in your first turn, in parallel, then grade exactly as it says\.$',
                          re.M)

    def config(self, text: str) -> None:
        (self.repo / '.claude/pr-grade.json').write_text(text)
        git(self.repo, 'commit', '-q', '-am', 'config')

    def test_each_grader_gets_one_line_naming_its_prompt_file_in_place_of_the_blocks(self) -> None:
        self.config('{"silent": ["store.py"]}\n')
        out = self.prep(*self.GROUPS)
        root = Path(re.search(r'^merge: python3 \S+/grade_block\.py merge (\S+)$', out, re.M).group(1))
        self.assertEqual(self.DISPATCH.findall(out), [str(root / 'timing/prompt.md'), str(root / 'rest/prompt.md')])
        self.assertNotIn('===== shared block =====', out)
        self.assertNotIn('- Write your report to:', out)
        self.assertRegex(out, r'(?m)^mode: subagent \(.*store\.py \(matches store\.py\)\)$')
        self.assertRegex(out, r'(?m)^graders: timing \(L1, L2, L7\), rest \(')
        self.assertRegex(out, r'(?m)^remove: python3 \S+/proof_dir\.py remove \S+$')
        self.assertIn(f"- Write your report to: {root / 'rest/grade.md'}", (root / 'rest/prompt.md').read_text())

    def test_a_prompt_file_holds_the_shared_block_and_its_own_exactly_as_the_blocks_print(self) -> None:
        self.config('{"silent": ["store.py"]}\n')
        on = self.prep(*self.GROUPS)
        # The same head with prompt files off: the config edit stays out of git's sight, so the change is the same.
        git(self.repo, 'update-index', '--skip-worktree', '.claude/pr-grade.json')
        (self.repo / '.claude/pr-grade.json').write_text('{"silent": ["store.py"], "promptFiles": false}\n')
        off = self.prep(*self.GROUPS)

        def root(out: str) -> str:
            return re.search(r'^merge: .* merge (\S+)$', out, re.M).group(1)

        printed = off.replace(root(off), '<root>')
        shared = printed.split('\n===== shared block =====\n\n')[1].split('\n\n===== timing =====\n\n')[0]
        timing = printed.split('\n===== timing =====\n\n')[1].split('\n\n===== rest =====\n\n')[0]
        rest = printed.split('\n===== rest =====\n\n')[1].split('\n\nmerge: ')[0]
        for name, own in (('timing', timing), ('rest', rest)):
            with self.subTest(grader=name):
                # The lens text follows the dispatch; LensSliceTest pins what it holds.
                written = (Path(root(on)) / name / 'prompt.md').read_text().replace(root(on), '<root>')
                self.assertTrue(written.startswith(f'{shared}\n\n{own}\n\n'), written[:2000])
        self.assertIn('check-then-act candidates (L7)', timing)
        self.assertIn('- `claim`, defined store.py:1:', shared)

    def test_prompt_files_false_prints_the_blocks_and_writes_no_file(self) -> None:
        self.config('{"silent": ["store.py"], "promptFiles": false}\n')
        out = self.prep(*self.GROUPS)
        root = Path(re.search(r'^merge: .* merge (\S+)$', out, re.M).group(1))
        self.assertIn('===== shared block =====', out)
        self.assertEqual(self.DISPATCH.findall(out), [])
        self.assertEqual(sorted(root.glob('*/prompt.md')), [])

    def test_in_thread_prints_the_blocks_and_writes_no_file(self) -> None:
        # In-thread has no grader to hand a file to.
        self.config('{"silent": [], "ordinary": ["*"]}\n')
        out = self.prep()
        self.assertIn('mode: in-thread', out)
        self.assertIn('===== shared block =====', out)
        self.assertIn('- Write your report to:', out)
        self.assertEqual(self.DISPATCH.findall(out), [])
        remove = re.search(r'^remove: .* remove (\S+)$', out, re.M).group(1)
        self.assertEqual(sorted(Path(remove).glob('*/prompt.md')), [])

    def test_a_prompt_files_value_that_is_not_true_or_false_stops_the_run_before_any_copy(self) -> None:
        # "false" as a string is truthy, and would turn on the files the author meant to turn off.
        self.config('{"silent": ["store.py"], "promptFiles": "false"}\n')
        run = self.run_cli()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('promptFiles', run.stderr)
        self.assertEqual(list(self.proofs.iterdir()), [])


# A lens file shaped like forgesmith-os's: a `##` section between two lens sections, a deeper heading and a fenced
# shell comment inside one, and a lens the skill does not define.
FS_SHAPED = ('# pr-grade lenses: X\n\n## Mode\n\nmode text\n\n## The lenses\n\nlens intro\n\n'
             '### L9. Correctness here\n\nnine text\n\n#### Boundaries\n\nnine deeper\n\n'
             '### L15. Promised coverage here\n\nfifteen text\n\n## Ranking\n\nranking text\n\n'
             '### L16. Ambient here\n\nsixteen text\n\n```sh\n# a shell comment, not a heading\n```\n\nsixteen tail\n\n'
             '### L17. Repository only\n\nseventeen text\n\n## Proof\n\nproof text\n')


class LensSliceTest(unittest.TestCase):
    """What a grader keeps of each source: every piece but the lens sections of lenses it does not hold."""

    def test_a_lens_section_ends_at_the_next_heading_of_its_level_or_higher(self) -> None:
        self.assertEqual(grade_prep.sliced_lens_file(FS_SHAPED, ['L16']),
                         '# pr-grade lenses: X\n\n## Mode\n\nmode text\n\n## The lenses\n\nlens intro\n\n'
                         '## Ranking\n\nranking text\n\n'
                         '### L16. Ambient here\n\nsixteen text\n\n```sh\n# a shell comment, not a heading\n```\n\n'
                         'sixteen tail\n\n## Proof\n\nproof text\n')

    def test_a_held_lens_keeps_its_deeper_headings_and_a_dropped_one_loses_them(self) -> None:
        kept = grade_prep.sliced_lens_file(FS_SHAPED, ['L9', 'L17'])
        self.assertIn('### L9. Correctness here\n\nnine text\n\n#### Boundaries\n\nnine deeper\n\n### L15', FS_SHAPED)
        self.assertIn('nine deeper', kept)
        self.assertIn('seventeen text', kept)
        self.assertNotIn('fifteen text', kept)
        self.assertNotIn('sixteen tail', kept)

    def test_holding_every_lens_keeps_the_file_whole(self) -> None:
        self.assertEqual(grade_prep.sliced_lens_file(FS_SHAPED, ['L9', 'L15', 'L16', 'L17']), FS_SHAPED)

    def test_a_lens_file_with_no_lens_headings_is_kept_whole(self) -> None:
        text = '# lenses\n\n## Proof\n\nrun pytest\n\n### L9 without a dot\n\nkept\n'
        self.assertEqual(grade_prep.sliced_lens_file(text, ['L1']), text)

    def test_a_fenced_heading_ends_no_section_of_the_skill(self) -> None:
        text = ('## 3. Lenses\n\nopen\n\n### L1. A\n\na\n\n```md\n## 9. fenced\n```\n\na tail\n\n## 4. Finding\n\nb\n\n'
                '## 5. Score\n\n```md\n## Grade\n## 6. fenced\n```\n\nscore tail\n\n## 6. Report\n\nc\n')
        lenses, rules = grade_prep.skill_lens_text([text])
        self.assertEqual(lenses, '## 3. Lenses\n\nopen\n\n### L1. A\n\na\n\n```md\n## 9. fenced\n```\n\na tail\n\n')
        self.assertEqual(rules, '## 4. Finding\n\nb\n\n## 5. Score\n\n```md\n## Grade\n## 6. fenced\n```\n\nscore tail\n\n')

    def test_a_lens_heading_an_unclosed_fence_hides_keeps_the_lens_file_whole(self) -> None:
        # grade_block.lens_ids still reads L16 there, so its grader exists; which piece holds its text is unknown.
        text = '### L15. A\n\nfifteen\n\n```sh\nno closing fence\n\n### L16. B\n\nsixteen\n'
        self.assertEqual(grade_prep.sliced_lens_file(text, ['L16']), text)

    def test_a_skill_lens_heading_inside_a_fence_gives_none(self) -> None:
        # The lens-id regex reads the fenced heading as a lens; the slicer cannot say where its text is.
        text = '## 3. Lenses\n\n### L1. A\n\n```md\n### L2. B\n```\n\nb\n\n## 4. F\n\nf\n\n## 5. S\n\ns\n'
        self.assertIsNone(grade_prep.skill_lens_text([text]))

    def test_a_skill_text_missing_a_section_gives_none(self) -> None:
        self.assertIsNone(grade_prep.skill_lens_text(['## 3. Lenses\n\n### L1. A\n\na\n\n## 4. Finding\n\nb\n']))


class LensSliceCliTest(unittest.TestCase):
    """CliTest's repository with prompt files on: each grader's file carries its lens text after the dispatch."""

    setUp, tearDown, prep, prep_with, run_cli = (CliTest.setUp, CliTest.tearDown, CliTest.prep, CliTest.prep_with,
                                                 CliTest.run_cli)
    SKILL_L9 = '*Examples, from EngOS:* PR #900'
    SKILL_L16 = 'What does the change assume about the world outside the process'

    def commit(self, config: str, lenses: str | None) -> None:
        (self.repo / '.claude/pr-grade.json').write_text(config)
        path = self.repo / '.claude/pr-grade-lenses.md'
        if lenses is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(lenses)
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'config')

    def prompts(self, out: str) -> dict[str, str]:
        return {Path(path).parent.name: Path(path).read_text() for path in PromptFilesTest.DISPATCH.findall(out)}

    def test_each_grader_gets_both_texts_of_the_lenses_it_holds_and_every_other_piece(self) -> None:
        self.commit('{"silent": ["store.py"]}\n', FS_SHAPED)
        files = self.prompts(self.prep('--groups', 'a=L9,L15', '--groups', 'b=L16,L17'))
        a, b = files['a'], files['b']
        for text in (a, b):
            for piece in ('## 3. The fourteen lenses', '## 4. What a finding must carry', '## 5. Score it', 'mode text',
                          'lens intro', 'ranking text', 'proof text'):
                self.assertIn(piece, text)
            self.assertNotIn('## 6. Report it', text)
            self.assertNotIn('### L1. Abandoned work', text)
        # A held lens the skill defines: both texts. L17, which only the repository defines: its section alone.
        for piece in (self.SKILL_L9, '### L15. Promised coverage\n', 'nine deeper', 'fifteen text'):
            self.assertIn(piece, a)
        for piece in (self.SKILL_L16, 'sixteen tail', 'seventeen text'):
            self.assertIn(piece, b)
            self.assertNotIn(piece, a)
        for piece in (self.SKILL_L9, 'nine text', 'fifteen text'):
            self.assertNotIn(piece, b)

    def test_without_a_lens_file_the_skills_sections_go_in_alone(self) -> None:
        self.commit('{"silent": ["store.py"]}\n', None)
        files = self.prompts(self.prep('--groups', 'a=L9'))
        self.assertIn(self.SKILL_L9, files['a'])
        self.assertNotIn(self.SKILL_L16, files['a'])
        self.assertIn(self.SKILL_L16, files['other-lenses'])
        self.assertIn('No lens file', files['a'])

    def test_a_lens_file_with_no_lens_headings_goes_in_whole(self) -> None:
        self.commit('{"silent": ["store.py"]}\n', '# lenses\n\n## Proof\n\nrun pytest here\n')
        files = self.prompts(self.prep('--groups', 'a=L9'))
        for text in files.values():
            self.assertIn('# lenses\n\n## Proof\n\nrun pytest here\n', text)
        self.assertIn(self.SKILL_L9, files['a'])

    def test_one_grader_holding_every_lens_gets_every_section_and_the_whole_lens_file(self) -> None:
        self.commit('{"silent": ["store.py"]}\n', FS_SHAPED)
        [text] = self.prompts(self.prep()).values()
        self.assertIn(FS_SHAPED, text)
        self.assertIn(self.SKILL_L9, text)
        self.assertIn(self.SKILL_L16, text)

    def test_slice_lenses_false_writes_the_dispatch_alone(self) -> None:
        self.commit('{"silent": ["store.py"], "sliceLenses": false}\n', FS_SHAPED)
        [text] = self.prompts(self.prep()).values()
        self.assertNotIn('ranking text', text)
        self.assertNotIn('## 4. What a finding must carry', text)
        self.assertNotIn('===== lens text =====', text)

    def test_prompt_files_false_prints_no_lens_text(self) -> None:
        self.commit('{"silent": ["store.py"], "promptFiles": false}\n', FS_SHAPED)
        out = self.prep()
        self.assertIn('===== shared block =====', out)
        self.assertNotIn('ranking text', out)
        self.assertNotIn('## 4. What a finding must carry', out)

    def test_a_slice_lenses_value_that_is_not_true_or_false_stops_the_run_before_any_copy(self) -> None:
        self.commit('{"silent": ["store.py"], "sliceLenses": "false"}\n', FS_SHAPED)
        run = self.run_cli()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('sliceLenses', run.stderr)
        self.assertEqual(list(self.proofs.iterdir()), [])

    def test_skill_names_the_copy_to_slice(self) -> None:
        # The nightly replays slice a copy with the pool's pull request numbers stripped.
        self.commit('{"silent": ["store.py"]}\n', FS_SHAPED)
        blinded = Path(self.tmp.name) / 'blinded'
        shutil.copytree(SCRIPTS.parent, blinded, ignore=shutil.ignore_patterns('scripts', 'templates'))
        lenses = blinded / 'lenses.md'
        lenses.write_text(lenses.read_text().replace('PR #900', 'PR #<n>'))
        [text] = self.prompts(self.prep('--skill', str(blinded))).values()
        self.assertIn('*Examples, from EngOS:* PR #<n>', text)
        self.assertNotIn('PR #900', text)
        self.assertIn(str(blinded), text)

    def test_a_non_lens_section_between_the_skills_lenses_reaches_every_grader(self) -> None:
        # Issue #81: a grader loses only the lens sections of lenses it does not hold, as in the lens file.
        self.commit('{"silent": ["store.py"]}\n', FS_SHAPED)
        noted = Path(self.tmp.name) / 'noted.md'
        noted.write_text('## 3. Lenses\n\nopen\n\n### L9. A\n\nnine skill\n\n### Note on ranking\n\nranking prose\n\n'
                         '### L16. B\n\nsixteen skill\n\n## 4. F\n\nf\n\n## 5. S\n\ns\n')
        files = self.prompts(self.prep('--skill', str(noted), '--groups', 'a=L9,L15', '--groups', 'b=L16,L17'))
        for text in files.values():
            self.assertIn('### Note on ranking\n\nranking prose\n\n', text)
        self.assertNotIn('nine skill', files['b'])

    def test_a_skill_that_is_missing_or_cannot_be_sliced_stops_the_run_before_any_copy(self) -> None:
        self.commit('{"silent": ["store.py"]}\n', FS_SHAPED)
        odd = Path(self.tmp.name) / 'odd.md'
        odd.write_text('# no sections here\n')
        for given in (str(Path(self.tmp.name) / 'absent.md'), str(odd)):
            with self.subTest(skill=given):
                run = self.run_cli('--skill', given)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(given, run.stderr)
                self.assertEqual(list(self.proofs.iterdir()), [])

    def test_with_no_skill_beside_the_scripts_the_lens_file_is_sliced_alone_and_the_notice_says_so(self) -> None:
        # forgesmith-os vendors the scripts without SKILL.md.
        self.commit('{"silent": ["store.py"]}\n', FS_SHAPED)
        vendored = Path(self.tmp.name) / 'vendor/scripts'
        shutil.copytree(SCRIPTS, vendored, ignore=shutil.ignore_patterns('__pycache__'))
        out = self.prep_with('--base', 'main', '--groups', 'a=L9,L15', '--groups', 'b=L16,L17', script=vendored)
        self.assertRegex(out, r'(?m)^notice: no skill beside .*, so each prompt file carries the lens file alone')
        a = self.prompts(out)['a']
        self.assertIn('ranking text', a)
        self.assertNotIn('sixteen text', a)
        self.assertNotIn(self.SKILL_L9, a)
        self.assertNotIn('## 4. What a finding must carry', a)
        self.assertIn('sections 3 to 5', a)

    def test_a_skill_file_that_cannot_be_read_is_named_and_a_stray_one_drops_no_text(self) -> None:
        self.commit('{"silent": ["store.py"]}\n', FS_SHAPED)
        skill = Path(self.tmp.name) / 'skill'
        shutil.copytree(SCRIPTS.parent, skill, ignore=shutil.ignore_patterns('__pycache__'))
        groups = ('--base', 'main', '--groups', 'a=L9,L15', '--groups', 'b=L16,L17')
        scoring = (skill / 'scoring.md').read_bytes()
        (skill / 'scoring.md').write_bytes(scoring + b'\xff\xfe\n')
        run = self.run_cli('--skill', str(skill))
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(str(skill / 'scoring.md'), run.stderr)
        self.assertEqual(list(self.proofs.iterdir()), [])
        out = self.prep_with(*groups, script=skill / 'scripts')
        self.assertRegex(out, r'(?m)^notice: no skill beside ')
        self.assertRegex(out, rf"(?m)^notice: .*{re.escape(str(skill / 'scoring.md'))}")
        (skill / 'scoring.md').write_bytes(scoring)
        # A stray file beside the skill, such as a Latin-1 README.md, costs the graders none of the skill's text.
        (skill / 'README.md').write_bytes('# Notes, caf\xe9\n'.encode('latin-1'))
        out = self.prep_with(*groups, script=skill / 'scripts')
        self.assertNotIn('notice: no skill beside', out)
        self.assertRegex(out, rf"(?m)^notice: .*{re.escape(str(skill / 'README.md'))}")
        self.assertIn(self.SKILL_L9, self.prompts(out)['a'])


class SurfaceTest(unittest.TestCase):
    """One commit on main, graded by path: no branch touched `src`."""

    EMPTY_TREE = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.repo, self.proofs = base / 'repo', base / 'proofs'
        for folder in (self.repo / '.claude', self.repo / 'src', self.repo / 'tests', self.repo / 'lib', self.repo / 'docs',
                       self.proofs):
            folder.mkdir(parents=True)
        (self.repo / 'docs/plan.md').write_text('Callers claim a row, then release it; peek never writes.\n')
        git(self.repo, 'init', '-q', '-b', 'main')
        (self.repo / '.claude/pr-grade.json').write_text('{"promptFiles": false, "silent": ["src/store.py"], "ordinary": ["src/*", "lib/*"]}\n')
        (self.repo / 'src/store.py').write_text(
            'def claim(x):\n    return x\n\n\ndef release(x):\n    return x\n\n\ndef peek():\n    return 1\n')
        (self.repo / 'src/inner.py').write_text('from store import claim\n\nclaim(1)\n')
        (self.repo / 'src/window.py').write_text(
            'async def reserve(repo, stream, item_id):\n    row = repo.get(item_id)\n    if row:\n        return\n'
            '    events = [event async for event in stream]\n    repo.update(item_id, events)\n')
        (self.repo / 'tests/test_store.py').write_text('from src.store import claim\n\nclaim(2)\n')
        (self.repo / 'lib/other.py').write_text('def unrelated():\n    return 2\n')
        (self.repo / 'app.py').write_text('from src.store import claim\n\nprint(claim(1))\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'only commit')

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / 'grade_prep.py'), *args], cwd=self.repo,
                              env={**os.environ, 'TMPDIR': str(self.proofs)}, capture_output=True, text=True)

    def surface(self, *args: str) -> str:
        run = self.run_cli('--surface', *args)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def test_it_lists_every_function_though_no_branch_touched_one(self) -> None:
        out = self.surface('src')
        for name in ('claim', 'release', 'peek', 'reserve'):
            with self.subTest(name=name):
                self.assertRegex(out, rf'(?m)^- `{name}`, defined src/\w+\.py:\d+:')

    def test_the_change_command_names_the_empty_tree_the_head_and_only_the_paths(self) -> None:
        out = self.surface('src')
        head = git(self.repo, 'rev-parse', 'HEAD').strip()
        change = re.search(r'- Change: `(.+?)` \(', out).group(1)
        self.assertIn(f'diff {self.EMPTY_TREE} {head} -- src ', change)
        self.assertNotIn('-- .', change)
        self.assertIn('- Surface: src', out)
        self.assertIn('This is a surface grade. Treat every function in the change as if the diff introduced it.', out)

    def test_the_whole_repository_can_be_a_surface(self) -> None:
        out = self.surface('.')
        self.assertIn('- Surface: .', out)
        self.assertRegex(out, r'(?m)^- `unrelated`, defined lib/other\.py:1:')

    def test_a_repeated_surface_flag_adds_to_the_first(self) -> None:
        run = self.run_cli('--surface', 'src', '--surface', 'lib')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('- Surface: src lib', run.stdout)

    def test_the_change_command_selects_the_surfaces_code_and_no_tests(self) -> None:
        out = self.surface('src', 'tests')
        command = re.search(r'- Change: `git -C \S+ (.+?)` \(', out).group(1)
        args = shlex.split(command)
        args.insert(1, '--name-only')
        names = git(self.repo, *args).split()
        self.assertEqual(sorted(names), ['src/inner.py', 'src/store.py', 'src/window.py'])

    def test_callers_outside_the_surface_are_listed_and_the_rest_counted(self) -> None:
        line = next(l for l in self.surface('src').splitlines() if l.startswith('- `claim`'))
        # src/inner.py is inside the surface, tests/test_store.py is a test: two hits each.
        self.assertEqual(line, '- `claim`, defined src/store.py:1: app.py:1, app.py:3, and 4 more inside the surface or in tests')

    def test_a_function_with_no_outside_caller_says_so(self) -> None:
        line = next(l for l in self.surface('src').splitlines() if l.startswith('- `peek`'))
        self.assertEqual(line, '- `peek`, defined src/store.py:9: none found outside the surface')

    def test_documentation_under_notcode_is_not_searched_for_callers(self) -> None:
        out = self.surface('src')
        self.assertNotIn('docs/plan.md', out)
        self.assertIn('- `release`, defined src/store.py:5: none found outside the surface', out)

    def test_a_base_is_refused(self) -> None:
        for flag in ('--base', '--branch-base'):
            with self.subTest(flag=flag):
                run = self.run_cli('--surface', 'src', flag, 'main')
                self.assertNotEqual(run.returncode, 0)
                self.assertIn('a surface grade has no base', run.stderr)
        self.assertEqual(list(self.proofs.iterdir()), [])

    def test_a_missing_path_is_refused_by_name(self) -> None:
        run = self.run_cli('--surface', 'src', 'nope/')
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('nope/', run.stderr)
        self.assertEqual(list(self.proofs.iterdir()), [])

    def test_a_path_outside_the_repository_is_refused_by_name(self) -> None:
        run = self.run_cli('--surface', '../elsewhere')
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('../elsewhere', run.stderr)

    def test_a_file_that_exists_only_on_disk_is_refused(self) -> None:
        # Graders read commits, not the working tree.
        (self.repo / 'src/draft.py').write_text('def draft():\n    return 0\n')
        run = self.run_cli('--surface', 'src/draft.py')
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('src/draft.py', run.stderr)

    def test_a_surface_of_tests_alone_has_nothing_to_grade(self) -> None:
        run = self.run_cli('--surface', 'tests')
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('tests', run.stderr)

    def test_l7_scans_the_whole_surface_not_a_diff(self) -> None:
        out = self.surface('src')
        self.assertRegex(out, r'check-then-act candidates \(L7\): 1 in \d+ functions')
        self.assertIn('src/window.py:1  reserve', out)

    def test_grade_json_holds_the_surface_and_the_empty_tree_as_base(self) -> None:
        out = self.surface('src', 'lib')
        root = Path(re.search(r'merge (\S+)$', out, re.M).group(1))
        meta = json.loads((root / 'grade.json').read_text())
        self.assertEqual((meta['surface'], meta['base']), (['src', 'lib'], self.EMPTY_TREE))
        self.assertEqual(meta['head'], git(self.repo, 'rev-parse', 'HEAD').strip())

    def test_the_mode_comes_from_the_surfaces_files(self) -> None:
        self.assertIn('mode: subagent', self.surface('src'))
        self.assertIn('mode: in-thread', self.surface('lib'))

    def test_the_proof_copy_keeps_the_tests(self) -> None:
        copy = Path(re.search(r'- Your proof copy: (\S+)', self.surface('src')).group(1))
        self.assertTrue((copy / 'tests/test_store.py').is_file())

    def test_a_pinned_install_is_linked_because_a_surface_has_no_since(self) -> None:
        # With the empty tree as `since`, every pin file reads as changed on the branch and the
        # install would be dropped from the copy.
        config = {'promptFiles': False, 'silent': ['src/store.py'], 'ordinary': ['src/*'],
                  'proofDir': [{'path': '.venv', 'pinnedBy': ['requirements.txt']}]}
        (self.repo / '.claude/pr-grade.json').write_text(json.dumps(config))
        (self.repo / 'requirements.txt').write_text('pytest\n')
        (self.repo / '.gitignore').write_text('.venv/\n')
        (self.repo / '.venv').mkdir()
        (self.repo / '.venv/marker').write_text('installed\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'pin an install')
        copy = Path(re.search(r'- Your proof copy: (\S+)', self.surface('src')).group(1))
        self.assertTrue((copy / '.venv/marker').is_file())

    def test_history_replay_runs_for_a_format_whose_reader_is_under_the_surface(self) -> None:
        config = {'promptFiles': False, 'silent': ['src/store.py'], 'ordinary': ['src/*', 'lib/*'], 'formats': [
            {'name': 'store', 'readers': ['src/store.py'], 'check': ['true'], 'instances': []},
            {'name': 'other', 'readers': ['lib/other.py'], 'check': ['true'], 'instances': []}]}
        (self.repo / '.claude/pr-grade.json').write_text(json.dumps(config))
        git(self.repo, 'commit', '-q', '-am', 'declare formats')
        out = self.surface('src')
        self.assertIn('### store (reader: src/store.py)', out)
        self.assertNotIn('### other', out)

    def test_the_transplant_does_not_call_the_whole_repository_the_change(self) -> None:
        # Diffed against the empty tree, every record kind in the repository would read as added.
        reader = ['python3', '-c', 'import json,sys;print(json.dumps([[] for _ in json.load(open(sys.argv[1]))]))',
                  '{instances}']
        config = {'promptFiles': False, 'silent': ['src/store.py'], 'ordinary': ['src/*'], 'formats': [
            {'name': 'notes', 'readers': ['src/store.py'], 'check': reader, 'instances': [{'files': 'notes/*.txt'}],
             'records': r'^(?P<kind>[a-z]+): ', 'values': r'value=(?P<value>\w+)'}]}
        (self.repo / '.claude/pr-grade.json').write_text(json.dumps(config))
        (self.repo / 'notes').mkdir()
        (self.repo / 'notes/a.txt').write_text('alpha: value=one\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'record something')
        out = self.surface('src')
        self.assertIn('Transplant: the change adds no kind of record', out)

    def test_uncommitted_edits_stop_it(self) -> None:
        (self.repo / 'src/store.py').write_text('changed\n')
        run = self.run_cli('--surface', 'src')
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('uncommitted edits', run.stderr)

    def test_a_branch_grade_prints_no_surface(self) -> None:
        git(self.repo, 'checkout', '-q', '-b', 'topic')
        (self.repo / 'src/store.py').write_text('def claim(x):\n    return x + 1\n')
        git(self.repo, 'commit', '-q', '-am', 'change')
        run = self.run_cli('--base', 'main')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn('Surface:', run.stdout)
        self.assertNotIn('surface grade', run.stdout)


if __name__ == '__main__':
    unittest.main()

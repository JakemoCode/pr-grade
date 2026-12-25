"""A caller that embeds `problems()` with a config that does not name `readFirst` gets the shipped default."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class MissingKeyTest(unittest.TestCase):
    def test_a_config_without_the_key_takes_a_read_first_block(self) -> None:
        self.assertIs(base.grade_mode.DEFAULTS['readFirst'], True)
        body = (f"## Grade\n\nMode: read-first\nGraded: {'a' * 40}\nScore: 5/5\nBlocking: nothing\n"
                f'Verified and clear: {base.OFF}\nCould not verify: none\n')
        with tempfile.TemporaryDirectory() as tmp:
            base.git(Path(tmp), 'init', '-q')
            config = base.grade_mode.load_config(Path(tmp), json.dumps({}))
            del config['readFirst']  # a config the embedding caller built itself
            found = base.grade_block.problems(base.grade_block.parse(body), pr_files=['src/x.py'], lenses=base.LENSES,
                                              compare={'status': 'identical', 'files': []}, root=Path(tmp), config=config)
        self.assertEqual(found, [], 'refused though nothing sets readFirst to false')


if __name__ == '__main__':
    unittest.main()

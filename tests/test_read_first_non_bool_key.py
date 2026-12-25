"""A caller that embeds `problems()` with a config whose `readFirst` is not the boolean true does not get a read-first pass."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class NonBoolKeyTest(unittest.TestCase):
    def test_a_false_written_as_a_string_still_refuses_a_read_first_block(self) -> None:
        body = (f"## Grade\n\nMode: read-first\nGraded: {'a' * 40}\nScore: 5/5\nBlocking: nothing\n"
                f'Verified and clear: {base.OFF}\nCould not verify: none\n')
        with tempfile.TemporaryDirectory() as tmp:
            base.git(Path(tmp), 'init', '-q')
            config = base.grade_mode.load_config(Path(tmp), json.dumps({}))
            config['readFirst'] = 'false'  # a config the embedding caller built itself, past load_config's check
            found = base.grade_block.problems(base.grade_block.parse(body), pr_files=['src/x.py'], lenses=base.LENSES,
                                              compare={'status': 'identical', 'files': []}, root=Path(tmp), config=config)
        self.assertTrue(any('readFirst' in p for p in found),
                        f"readFirst 'false' turns every lens off and check passes the read-first block: {found}")


if __name__ == '__main__':
    unittest.main()

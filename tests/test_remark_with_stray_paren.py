import unittest

import test_grade_block as t


class RemarkWithStrayParen(unittest.TestCase):
    setUp, tearDown, write, merged = t.MergeTest.setUp, t.MergeTest.tearDown, t.MergeTest.write, t.MergeTest.merged

    def test_a_remark_on_a_lens_led_line_with_a_stray_paren_voids_the_field(self) -> None:
        self.write('timing', t.report('5/5', '\nL1 (walked 6 callers)\nL2 (two writers at line 40)\n'
                                             'L1 (everything above is a quick look( not verified'))
        self.write('reach', t.report('5/5', 'L3'))
        merged = self.merged()
        self.assertEqual(t.floor(t.grade_block.parse(merged)), '2/5', merged)


if __name__ == '__main__':
    unittest.main()

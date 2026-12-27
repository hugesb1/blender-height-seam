# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"height_seam"))
from core import solve
from example import example, FACES, CORNERS


class CoreTests(unittest.TestCase):
    def test_exact_rotated(self):
        src = example()
        snapshot = src.copy()
        patch = solve(src,FACES,CORNERS)
        self.assertEqual(patch.stats['eligible'],1)
        for k in ('FIRST','SECOND','BOTH','ORIGINAL'):
            dst = patch.apply(src,k)
            expected = src.copy()
            if k in ('FIRST','BOTH'):
                expected[16:80,40] = src[88,16:80][::-1]
                expected[87,16:80] = src[16:80,39][::-1]
            if k in ('SECOND','BOTH'):
                expected[16:80,41] = src[89,16:80][::-1]
                expected[86,16:80] = src[16:80,38][::-1]
            np.testing.assert_array_equal(dst,expected)
        np.testing.assert_array_equal(src,snapshot)

    def test_order_and_winding(self):
        src = example()
        uv = CORNERS[::-1,::-1].copy()
        rev = solve(src,FACES[::-1,::-1],uv)
        ref = solve(src,FACES,CORNERS)
        np.testing.assert_array_equal(rev.apply(src),ref.apply(src))

    def test_unmarked(self):
        self.assertFalse(solve(example(),FACES,CORNERS,marked=set()).index.size)
        self.assertTrue(solve(example(),FACES,CORNERS,marked={(4,1)}).index.size)

    def test_approximate_opt_in(self):
        uv = CORNERS.copy()
        uv[2:,:,0] += .4/128
        self.assertFalse(solve(example(),FACES,uv).index.size)
        patch = solve(example(),FACES,uv,exact=False)
        self.assertTrue(patch.index.size)
        out = patch.apply(example())
        np.testing.assert_array_equal(out[16:80,8:40],example()[16:80,8:40])
        np.testing.assert_array_equal(out[88:120,16:80],example()[88:120,16:80])

    def test_shared_gutter_conflict(self):
        uv = CORNERS.copy()
        uv[2:] = (np.array([[(42,16),(74,16),(74,80)],[(42,16),(74,80),(42,80)]]))/128
        self.assertFalse(solve(example(),FACES,uv).index.size)

    def test_invalid_inputs(self):
        src = example()
        for uv in (CORNERS*2, CORNERS*0, np.concatenate((CORNERS[:2],CORNERS[:2]))):
            with self.assertRaises(ValueError):
                solve(src,FACES,uv)
        src[0,0]=np.nan
        with self.assertRaises(ValueError):
            solve(src,FACES,CORNERS)


if __name__=="__main__":
    unittest.main()

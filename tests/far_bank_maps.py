"""The water matte and depth grid must agree on direct and reflected surfaces."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from far_bank import corrected_grid, corrected_mask, install_far_bank, visible_triangles


class FarBankMaps(unittest.TestCase):
    def test_wall_and_its_reflection_share_a_waterline(self):
        camera = dict(pos=[0, 1, 0], tgt=[0, 1, -1], tan=0.5, aspect=1)
        # A two-metre-wide wall rises from the water to camera height, four metres away.
        vertices = np.array([[-1, 0, -4], [1, 0, -4], [1, 1, -4], [-1, 1, -4]])
        triangles = np.array([[0, 1, 2], [0, 2, 3]])
        mask = Image.new('L', (17, 17), 255)
        grid = np.empty((17, 17, 3), dtype=np.uint8)
        grid[:, :] = [0, 76, 255]  # old sky at the far plane
        grid[10, 6] = [51, 51, 0]  # a nearer solid surface, 1.5 metres away
        image = Image.fromarray(grid)
        result = np.asarray(corrected_grid(camera, image, vertices, triangles))
        matte = np.asarray(corrected_mask(camera, mask, vertices, triangles))
        for row, expect_water in ((10, False), (14, True)):
            # At the lower ray the image of the wall lies below the water.
            distance = 4 * np.hypot(1, (8-row)/16)
            code = int(result[row, 8, 0]) * 256 + int(result[row, 8, 1])
            self.assertEqual(code, round(0.3 * 65535 / distance))
            self.assertEqual(result[row, 8, 2] > 127, expect_water)
            self.assertEqual(matte[row, 8] > 127, expect_water)
        np.testing.assert_array_equal(result[10, 6], grid[10, 6])
        np.testing.assert_array_equal(result[2, 0], grid[2, 0])
        # Reprocessing already-correct auxiliary data preserves its bytes.
        again = corrected_grid(camera, Image.fromarray(result), vertices, triangles)
        np.testing.assert_array_equal(np.asarray(again), result)

    def test_camera_plane_and_unknown_geometry(self):
        triangle = np.array([[0, 1, -1], [1, -1, 2], [-1, -1, 2]])
        clipped = list(visible_triangles(triangle, [[0, 1, 2]]))
        self.assertEqual(len(clipped), 2)
        self.assertTrue(all(np.min(t[:, 2]) > 0 for t in clipped))
        record = dict(bundle='renders/custom', sceneRevision='a different canal')
        self.assertIs(install_far_bank(Path('.'), record, 'desk-test'), record)


if __name__ == '__main__':
    unittest.main()

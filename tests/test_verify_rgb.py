"""Check camera/frame evidence against in-memory raw and encoded HDF5 streams."""
from hashlib import sha256
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from verify_rgb import read_json, verify_rgb


def review():
    doc = read_json(ROOT / 'examples' / 'semantic-review.json')
    doc['episodes'] = doc['episodes'][:1]
    return doc


class ReviewChecks(unittest.TestCase):
    def test_multiple_episodes_rejected_before_file_access(self):
        doc = read_json(ROOT / 'examples' / 'semantic-review.json')
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            verify_rgb(doc, 'unused.hdf5')

    def test_strict_mode_rejects_unpinned_image(self):
        with self.assertRaisesRegex(ValueError, 'head frame 0: missing RGB checksum'):
            verify_rgb(review(), 'unused.hdf5', require_checksums=True)


HAS_RENDERER = all(find_spec(mod) for mod in ('cv2', 'h5py', 'numpy', 'PIL'))
if HAS_RENDERER:
    import cv2
    import h5py
    import numpy as np
    import render_evidence


@unittest.skipUnless(HAS_RENDERER, 'Install requirements.txt to test HDF5 image verification')
class RGBChecks(unittest.TestCase):
    def setUp(self):
        self.doc = review()
        self.episode = self.doc['episodes'][0]
        self.streams = {
            camera: np.arange(7 * 3 * 4 * 3, dtype=np.uint8).reshape(7, 3, 4, 3) + offset
            for offset, camera in enumerate(('head_camera', 'left_camera', 'right_camera'))
        }

    def hdf5(self):
        data = BytesIO()
        with h5py.File(data, 'w') as h5:
            for camera, values in self.streams.items():
                h5.create_dataset(f'observation/{camera}/rgb', data=values)
        data.seek(0)
        return data

    def test_unique_images_and_partial_checksums(self):
        digest = sha256(self.streams['head_camera'][0].tobytes()).hexdigest()
        self.episode['facts'][0]['evidence'][0]['sha256'] = digest.upper()
        with patch.object(render_evidence, 'decode_rgb', wraps=render_evidence.decode_rgb) as decode:
            result = verify_rgb(self.doc, self.hdf5())
        self.assertEqual(result['references'], 19)
        self.assertEqual(result['unique_frames'], 6)
        self.assertEqual(decode.call_count, 6)
        self.assertEqual(result['matched_checksums'], 1)
        self.assertEqual(result['missing_checksums'], 5)
        self.assertEqual(result['frames'][0], {
            'camera': 'head', 'frame': 0, 'shape': [3, 4, 3], 'sha256': digest, 'matched': True,
        })
        self.assertFalse(result['frames'][1]['matched'])

    def test_strict_one_digest_per_image_including_reused_references(self):
        for fact in self.episode['facts']:
            for image in fact['evidence'] + fact.get('end_evidence', []):
                stream = self.streams[render_evidence.CAMERAS[image['camera']]]
                image['sha256'] = sha256(stream[image['frame']].tobytes()).hexdigest()
        checked = verify_rgb(self.doc, self.hdf5(), require_checksums=True)
        self.assertEqual(checked['matched_checksums'], 6)
        self.assertEqual(checked['missing_checksums'], 0)

    def test_camera_and_frame_errors(self):
        data = self.streams.pop('right_camera')
        with self.assertRaisesRegex(ValueError, 'Missing camera stream observation/right_camera/rgb'):
            verify_rgb(self.doc, self.hdf5())
        self.streams['right_camera'] = data[:6]
        with self.assertRaisesRegex(ValueError, 'right_wrist: expected 7 frames, got 6'):
            verify_rgb(self.doc, self.hdf5())
        self.streams['right_camera'] = np.uint8(42)
        with self.assertRaisesRegex(ValueError, 'frame axis'):
            verify_rgb(self.doc, self.hdf5())

    def test_stage_and_end_evidence_checked(self):
        for image in [self.episode['stages'][0]['evidence']['handoff_frame'][0],
                      self.episode['facts'][1]['end_evidence'][0]]:
            with self.subTest(frame=image['frame']):
                image['sha256'] = 'f' * 64
                with self.assertRaisesRegex(ValueError, f"left_wrist frame {image['frame']}: RGB checksum mismatch"):
                    verify_rgb(self.doc, self.hdf5())
                del image['sha256']

    def test_jpeg_checksums_use_decoded_rgb_and_skip_unreferenced_frames(self):
        sample = np.full((8, 8, 3), [21, 105, 200], dtype=np.uint8)
        ok, encoded = cv2.imencode('.jpg', sample)
        self.assertTrue(ok)
        decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        tagged = encoded[:2].tobytes() + b'\xff\xfe\x00\x0aXPL-RGB1' + encoded[2:].tobytes()
        self.streams['head_camera'] = np.array([tagged] + [b'invalid'] * 6)
        checksum = sha256(decoded[:, :, ::-1].tobytes()).hexdigest()
        self.episode['snapshots'][0]['evidence'][0]['sha256'] = checksum
        result = verify_rgb(self.doc, self.hdf5())
        self.assertEqual(result['matched_checksums'], 1)
        self.assertEqual(result['frames'][0]['sha256'], checksum)
        self.streams['head_camera'][0] = b'invalid'
        with self.assertRaisesRegex(ValueError, 'head frame 0:'):
            verify_rgb(self.doc, self.hdf5())


if __name__ == '__main__':
    unittest.main()

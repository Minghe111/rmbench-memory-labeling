"""Verify the published clip and its manually reviewed event boundaries offline."""

import hashlib
import json
from pathlib import Path
import struct
import unittest


ROOT = Path(__file__).resolve().parents[1]


def box(data, *path):
    """Read a box from the pinned single-track MP4 with 32-bit box sizes."""
    for kind in path:
        pos = 0
        while pos + 8 <= len(data):
            length, name = struct.unpack_from('>I4s', data, pos)
            if length < 8 or pos + length > len(data):
                raise AssertionError(f'Invalid MP4 box {name!r}')
            if name == kind:
                data = data[pos + 8:pos + length]
                break
            pos += length
        else:
            raise AssertionError(f'Missing MP4 box {kind!r}')
    return data


class RolloutEventsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((ROOT / 'examples/rollout-events.json').read_text(encoding='utf-8'))
        cls.events = cls.index['events']

    def test_pinned_video_and_presentation_clock(self):
        index = self.index
        self.assertEqual(index['video'], 'assets/rmbench-rollout.mp4')
        video = (ROOT / index['video']).read_bytes()
        self.assertEqual(hashlib.sha256(video).hexdigest(), index['sha256'])
        self.assertEqual(index['sha256'],
                         '8dd94b7e9b26c8ef925ed4eae271c119d4f81cc2badae74175fb7dc7ffb3ab66')
        track = box(video, b'moov', b'trak')
        self.assertEqual(box(track, b'mdia', b'hdlr')[8:12], b'vide')
        scale, duration = struct.unpack_from('>II', box(track, b'mdia', b'mdhd'), 12)
        samples = box(track, b'mdia', b'minf', b'stbl')
        runs, count, tick = struct.unpack_from('>III', box(samples, b'stts'), 4)
        self.assertEqual((runs, count, duration), (1, index['frame_count'], count * tick))
        self.assertEqual(index['fps']['num'] * tick, scale * index['fps']['den'])
        # B-frames have a different decode order. Resolve the edit and composition
        # offsets before treating a display-frame number as a seek position.
        start = struct.unpack_from('>i', box(track, b'edts', b'elst'), 12)[0]
        offsets = [offset for repeat, offset in struct.iter_unpack('>II', box(samples, b'ctts')[8:])
                   for _ in range(repeat)]
        pts = sorted(i * tick + offset - start for i, offset in enumerate(offsets))
        self.assertEqual(pts, list(range(0, duration, tick)))
        for event in self.events:
            frame = event['frame']
            self.assertAlmostEqual(event['time_s'], pts[frame] / scale)
            self.assertAlmostEqual(event['seek_s'], (pts[frame] + tick / 2) / scale)

    def test_reviewed_frames_and_terminal_hold(self):
        index = self.index
        self.assertEqual(index['schema'], 'rmbench.rollout-events.v1')
        self.assertEqual((index['task'], index['seed'], index['source']),
                         ('put_back_block', 4, 'rendered_rollout'))
        self.assertEqual((index['frame_count'], index['last_step'], index['tail_hold_frames']),
                         (362, 350, 11))
        self.assertEqual(index['frame_count'], 1 + index['last_step'] + index['tail_hold_frames'])
        self.assertEqual([(e['id'], e['frame']) for e in self.events], [
            ('origin', 0), ('center', 153), ('before_press', 207), ('press', 208),
            ('before_return', 349), ('return', 350),
        ])
        for e in self.events:
            with self.subTest(event=e['id']):
                self.assertEqual(e['step'], e['frame'])
                self.assertLessEqual(e['step'], index['last_step'])
                self.assertAlmostEqual(e['sim_s'], 20.98 if e['step'] == 350 else e['step'] * .06)
                self.assertEqual(e['press_count'], int(e['step'] >= 208))
                self.assertIs(e['success_visible'], e['step'] == 350)
                for field in ('title_en', 'title_zh', 'en', 'zh'):
                    self.assertTrue(e[field].strip())

    def test_camera_observations_and_overlay_outcomes_are_distinct(self):
        origin, center, *boundaries = self.events
        self.assertEqual((origin['evidence'], origin['views']), ('camera', ['head']))
        self.assertEqual((center['evidence'], center['views']), ('camera', ['head', 'right_wrist']))
        for event in boundaries:
            self.assertEqual((event['evidence'], event['views']), ('overlay', []))
        for event in self.events:
            self.assertFalse({'memory', 'claims', 'hdf5_frame', 'supervise_memory'} & event.keys())


if __name__ == '__main__':
    unittest.main()

"""Check consistency of optional RGB hashes wherever one camera frame is cited."""
from collections import defaultdict
from copy import deepcopy
from itertools import combinations
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from validate_annotation import ReviewError, read_json, validate


def references(episode):
    for section, fields in (('facts', ('evidence', 'end_evidence')), ('snapshots', ('evidence',))):
        for i, row in enumerate(episode[section]):
            for field in fields:
                for j, item in enumerate(row.get(field, [])):
                    yield f'{section}[{i}].{field}[{j}]', item
    for i, stage in enumerate(episode['stages']):
        for clock, images in stage['evidence'].items():
            for j, item in enumerate(images):
                yield f'stages[{i}].evidence.{clock}[{j}]', item


class EvidenceConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.review = read_json(ROOT / 'examples' / 'semantic-review.json')

    def check_pairs(self, conflicting):
        pairs = 0
        for i, episode in enumerate(self.review['episodes']):
            images = defaultdict(list)
            for path, item in references(episode):
                images[item['camera'], item['frame']].append((f'episodes[{i}].{path}.sha256', item))
            for group in images.values():
                for (left, a), (right, b) in combinations(group, 2):
                    pairs += 1
                    with self.subTest(left=left, right=right):
                        a['sha256'] = 'a' * 64
                        b['sha256'] = ('b' if conflicting else 'A') * 64
                        try:
                            if conflicting:
                                with self.assertRaises(ReviewError) as error:
                                    validate(self.review, {})
                                self.assertIn(left, str(error.exception))
                                self.assertIn(right, str(error.exception))
                            else:
                                counts = validate(self.review, {})
                                self.assertEqual(counts['facts_in_supervised_targets'], 19)
                        finally:
                            del a['sha256'], b['sha256']
        self.assertEqual(pairs, 86)

    def test_conflicting_hashes_for_every_reused_image_pair(self):
        self.check_pairs(conflicting=True)

    def test_case_insensitive_hashes_for_every_reused_image_pair(self):
        self.check_pairs(conflicting=False)

    def test_distinct_episodes_cameras_and_frames_can_have_different_hashes(self):
        first = self.review['episodes'][0]
        second = deepcopy(first)
        second['episode_id'] += '_other'
        self.review['episodes'].append(second)
        first['snapshots'][0]['evidence'][0]['sha256'] = 'a' * 64
        second['snapshots'][0]['evidence'][0]['sha256'] = 'b' * 64
        first['snapshots'][0]['evidence'].append({'frame': 0, 'camera': 'right_wrist', 'sha256': 'c' * 64})
        first['snapshots'][1]['evidence'].append({'frame': 1, 'camera': 'head', 'sha256': 'd' * 64})
        self.assertEqual(validate(self.review, {})['complete_episodes'], 4)

    def test_separate_reviews_do_not_share_checksums(self):
        image = self.review['episodes'][0]['facts'][0]['evidence'][0]
        for digit in ('a', 'b'):
            image['sha256'] = digit * 64
            self.assertEqual(validate(self.review, {})['facts'], 22)


if __name__ == '__main__':
    unittest.main()

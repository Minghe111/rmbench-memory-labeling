"""Tests for offline review sampling. No robot, GPU or external dataset required."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from audit_handoffs import audit, select_points, uniform_indices
from validate_annotation import ReviewError, read_json


def compact_example():
    name = "test/episode_0"
    snapshots = [dict(frame=i, memory_target="A test label", evidence_frame=i,
                      supporting_cameras=["head"]) for i in (0, 6, 9)]
    rows = []
    for f in range(10):
        memory = max(s["frame"] for s in snapshots if s["frame"] <= f)
        rows.append(dict(frame=f, prev_decision_frame=(f - 1 if f else None),
                         previous_memory_frame=(rows[-1]["memory_frame"] if rows else None),
                         memory_frame=memory, source_subtask_index=int(f >= 3),
                         subtask_segment_index=int(f >= 5) + int(f >= 9),
                         supervise_memory=True, supervise_subtask=True))
    labels = dict(format="robotwin_recap.multitask_memory_labels.v1", episodes={
        name: dict(frames=10, task_id="test", memory_timeline_v2=dict(snapshots=snapshots),
                   decisions=rows)})
    segments = [dict(start=0, end=5, text="Move."), dict(start=5, end=9, text="Stop."),
                dict(start=9, end=10, text="end")]
    targets = dict(format="robotwin_recap.rmbench_reviewed_subtasks.v1",
                   episodes={name: dict(frames=10, segments=segments)})
    return name, labels, targets


class HandoffTests(unittest.TestCase):
    def test_selection_minimal_with_pinned_endpoints(self):
        for n in range(1, 7):
            for keys in product(range(3), repeat=n):
                keep = select_points(keys)
                self.assertEqual(keep, sorted(set(keep)))
                self.assertEqual((keep[0], keep[-1]), (0, n-1))
                self.assertEqual({keys[i] for i in keep}, set(keys))
                self.assertEqual(len(keep), len(set(keys)) + int(n>1 and keys[0] == keys[-1]))

    def test_uniform_budget_and_half_up(self):
        self.assertEqual(uniform_indices(6, 3), [0, 3, 5])
        for n in range(2, 50):
            for k in range(2, n+1):
                chosen = uniform_indices(n, k)
                self.assertEqual(len(set(chosen)), k)
                self.assertEqual((chosen[0], chosen[-1]), (0, n-1))

    def test_original_predecessors_and_distinct_segment_ids(self):
        _, labels, targets = compact_example()
        original = deepcopy(labels)
        result = audit(labels, targets, True)
        ep = result["episodes"][0]
        self.assertEqual(ep["selected_frames"], [0, 1, 3, 5, 6, 7, 9])
        self.assertEqual(ep["previous_decision_frames"], [None, 0, 2, 4, 5, 6, 8])
        self.assertEqual(ep["selected_updates"], 2)
        self.assertEqual(ep["selected_snapshots"], 3)
        self.assertEqual(ep["selected_source_segments"], 2)
        self.assertEqual(ep["selected_segments"], 3)
        self.assertEqual(labels, original)

    def test_inactive_terminal_target(self):
        name, labels, targets = compact_example()
        targets["episodes"][name]["segments"][-1]["text"] = None
        with self.assertRaisesRegex(ReviewError, "mask"):
            audit(labels, targets)
        labels["episodes"][name]["decisions"][-1]["supervise_subtask"] = False
        self.assertEqual(audit(labels, targets)["totals"]["episodes"], 1)

    def test_malformed_decisions(self):
        name, labels, targets = compact_example()
        for field, value in (("memory_frame", 6), ("previous_memory_frame", 6),
                             ("prev_decision_frame", 5), ("source_subtask_index", 5),
                             ("subtask_segment_index", 2)):
            broken = deepcopy(labels)
            broken["episodes"][name]["decisions"][3][field] = value
            with self.subTest(field=field), self.assertRaises(ReviewError):
                audit(broken, targets)

    def test_v1_does_not_invent_decisions_for_unsampled_snapshots(self):
        result = audit(read_json(ROOT / "examples/semantic-review.json"))
        self.assertEqual(result["totals"]["snapshots"], 17)
        self.assertEqual(result["totals"]["supervised_snapshots"], 12)
        self.assertEqual(result["totals"]["selected_snapshots"], 12)
        self.assertEqual(result["totals"]["decisions"], 12)

    def test_official_change_one_decision_late(self):
        name, labels, targets = compact_example()
        clocks = {"test": {"ends": {"episode_0": [3, 10]}}}
        result = audit(labels, targets, clocks=clocks)
        self.assertTrue(result["source_clocks_checked"])
        labels["episodes"][name]["decisions"][3]["source_subtask_index"] = 0
        with self.assertRaisesRegex(ReviewError, "source segment at frame 3"):
            audit(labels, targets, clocks=clocks)

    def test_text_change_is_measured_after_selection(self):
        name, labels, targets = compact_example()
        a = audit(labels, targets, True)["episodes"][0]
        labels["episodes"][name]["memory_timeline_v2"]["snapshots"][1]["memory_target"] += " Updated."
        b = audit(labels, targets, True)["episodes"][0]
        self.assertEqual(a["selected_frames"], b["selected_frames"])
        self.assertEqual((a["updates"], a["text_changes"], b["text_changes"]), (2, 0, 2))

    def test_empty_or_mismatched_inputs(self):
        name, labels, targets = compact_example()
        targets["episodes"].pop(name)
        with self.assertRaises(ReviewError):
            audit(labels, targets)
        with self.assertRaises(ReviewError):
            select_points([])


if __name__ == "__main__":
    unittest.main()

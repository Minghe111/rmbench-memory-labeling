# Reviewing memory handoffs

[Open the offline viewer](../examples/review.html) after cloning the repository. It uses the included three-camera recording. No server or model weights are needed.

## What gets selected

A review point is an existing high-level decision. Its context includes the previous and current memory snapshot IDs, the original subtask interval ID, the revised subtask interval ID when available, and the two supervision flags. Two decisions that show the same sentence can represent different handoffs.

For each trajectory, keep one representative of each distinct context. Use the first occurrence, except for the final context, where the last decision wins. Always retain both endpoints. This is the smallest set covering those keys and endpoints. Each distinct key needs a representative, and a shared key at both endpoints requires both positions. A selected decision retains its original predecessor. The generated index does not rewrite the trajectory or reschedule training.

The uniform comparison takes **the same number of points within each trajectory**. For a list of n ordered decisions and a budget k greater than one, take the nearest integer to i × (n − 1) / (k − 1) for i from 0 through k − 1, rounding half up. Both methods include the first and last decisions. Only the original trace defines memory changes.

## Results on archived demonstrations

The input was a compact annotation release derived from RMBench `demo_clean` at revision `5d8ff21038fba32ea549e9eee8497aaba9aab5cf`. The release adds reviewed memory snapshots and revised subtasks. It covers 12 tasks, 50 demonstrations per task, 417,311 frames, and 73,010 candidate decisions. At 24,083 selections per method, the index omits 48,927 redundant review positions for this definition of context.

| Unit counted across trajectories | Uniform | Handoff selection | Available |
| --- | ---: | ---: | ---: |
| Memory text changes | 3,136 | 9,058 | 9,058 |
| Snapshot switches | 3,519 | 9,520 | 9,520 |
| Distinct contexts | 15,225 | 24,083 | 24,083 |
| Supervised snapshots | 9,468 | 10,120 | 10,120 |
| Original intervals | 5,839 | 5,854 | 5,854 |
| Revised intervals | 9,262 | 9,685 | 9,685 |

Selection uses timestamps and identifiers, with no text comparison. After selection we count how often the memory string differs from the one read at the previous original decision. Initial snapshots are excluded. In 462 switches the ID changed while the text stayed identical. A different string can also express the same fact.

Full context coverage follows from the selection rule. It is useful for checking annotation transitions. Within one interval the gripper can move, contact an object or lose it. Inspect adjoining images to judge the underlying claim. No human review times or downstream policy improvements were measured.

[Per-task summary, source version and file digests](../examples/review-summary.json) · [Comparison chart](../assets/review-coverage.svg)

## Run the audit

```bash
python scripts/audit_handoffs.py examples/semantic-review.json --frames
python -m unittest discover -s tests
```

The small v1 example exercises the schema and the original predecessor rule. The full evaluation requires the corresponding compact release. The repository contains aggregates and a separate public rollout. It excludes training labels, per-episode indices, raw HDF5 data, and weights.

```bash
python scripts/audit_handoffs.py labels.json --compact-subtasks subtasks.json --source-clocks clocks.json --frames
```

- For v1 reviews, provide decisions. If `source_subtasks` is present, that timeline supplies stage IDs. A snapshot with no decision reading it cannot be recovered by selecting a subset.
- For compact input, pair `robotwin_recap.multitask_memory_labels.v1` with `robotwin_recap.rmbench_reviewed_subtasks.v1`. The candidate decisions store both interval IDs. In the reference release, 549 terminal decisions supervise the explicit `end` label. The other 51 have null targets and no subtask supervision. The adapter keeps those original flags in the selection key. It disables terminal subtask supervision only in the temporary v1 validation copy.
- Optional `--source-clocks` validates the original stage ID at each decision, including boundary frames. Use a JSON object such as `{"put_back_block":{"ends":{"episode_0":[69,85,138]}}}` for a 138-frame example. Build each list by summing official durations cumulatively. Ends are exclusive. Without this file, compact input is checked for ordered source IDs without gaps. The reported run also compared all 12 official annotation file digests with the task manifests and all 73,010 stage IDs with the original intervals.
- Use `--frames` to return the selected and uniform frame indices plus the original predecessor of each selected point. Omit it for counts. Text, images, and model predictions are not emitted.

## Check what a frame actually shows

In the [example recording](../assets/rmbench-rollout.mp4), the status counter is 0 on frame 207 and 1 on frame 208. The return confirmation first appears on frame 350. Frames 351–361 hold the final state. [Six indexed frames](../examples/rollout-events.json) distinguish camera observations from simulator overlays. The video alone does not establish when a policy wrote its memory.

For a single-episode v1 document, install the optional dependencies and run the following commands.

```bash
python -m pip install -r requirements.txt
python scripts/verify_rgb.py review.json episode.hdf5
python scripts/verify_rgb.py review-with-digests.json episode.hdf5 --require-checksums
```

The verifier reads each referenced camera and frame once. It checks stream lengths and compares decoded RGB bytes with provided SHA-256 values. Missing digests are reported separately. Strict mode requires a digest for every unique image. A repeated reference may supply it.

We checked the HDF5 file digests of all 50 archived `put_back_block` demonstrations. Their 750 snapshots referenced 750 head, 250 left-wrist and 350 right-wrist images. All 1,350 decoded successfully. These annotations supplied no pixel digests, so the first pass computed them. A second pass matched all 1,350. That measures repeatability with the same decoder. Reviewers still determine whether each image supports the sentence.

The independent synthetic regression enumerates 86 pairs of references to identical images in the bundled example. Version `b06abef` accepted all 86 deliberately conflicting pairs. The updated validator rejects all conflicts and accepts all 86 case-only variations. Run `python -m unittest discover -s tests -p test_evidence_consistency.py` to repeat this check.

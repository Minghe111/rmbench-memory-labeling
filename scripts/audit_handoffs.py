#!/usr/bin/env python3
"""Select review points without changing the decisions used for training.

A review point refers to the ORIGINAL decision and its predecessor, not to
the preceding selected point. Only interval IDs and masks enter selection.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import sys

if __package__:
    from .validate_annotation import SCHEMA, read_json, require, source_segments, validate
else:
    from validate_annotation import SCHEMA, read_json, require, source_segments, validate


def compact_review(name, item, targets):
    """Map a compact release to v1. Keep its end-token mask for the audit."""
    count = item['frames']
    require(targets['frames'] == count, name, 'frame counts disagree')
    task, episode = name.split('/', 1)
    require(item['task_id'] == task, name, 'task ID mismatch')
    snaps = [
        dict(frame=s['frame'], memory=s['memory_target'],
             evidence=[dict(frame=s['evidence_frame'], camera=c) for c in s['supporting_cameras']])
        for s in item['memory_timeline_v2']['snapshots']
    ]
    # These are revised targets, not the original language_annotation.json.
    # In this release, terminal "end" is supervised; terminal null is not.
    spans = targets['segments']
    for i, seg in enumerate(spans):
        if seg['text'] is None:
            require(i == len(spans)-1 and seg['start'] == count-1, name,
                    'only the final one-frame segment may be null')
    source_segments([dict(s, text='<terminal>' if s["text"] is None else s["text"])
                     for s in spans], count, name + '.segments')
    starts = [s['start'] for s in spans]
    projected = []
    last_source = -1
    for row in item['decisions']:
        frame = row['frame']
        source = row['source_subtask_index']
        require(type(source) is int and 0 <= source and last_source <= source <= last_source+1,
                name, f'expected ordered source segments without gaps at frame {frame}')
        last_source = source
        k = bisect_right(starts, frame)-1
        require(k == row['subtask_segment_index'], name, f'wrong segment at frame {frame}')
        require(row['supervise_subtask'] is (spans[k]['text'] is not None), name,
                f'wrong supervision mask at frame {frame}')
        if frame == count-1:
            require(spans[k]['text'] in ('end', None), name, 'unexpected final subtask')
        # v1 does not use the compact format's explicit terminal classification.
        projected.append(dict(row, supervise_subtask=False) if frame == count-1 else dict(row))
    review = dict(task_id=task, collection='demo_clean', episode_id=episode, scope='complete',
                  frame_count=count, snapshots=snaps, decisions=projected)
    validate(dict(schema=SCHEMA, episodes=[review]), {})
    return review, starts


def select_points(keys):
    """Keep the first occurrence of each key, and retain both endpoints.

    Use the last decision as the representative of its key where possible.
    Each distinct key needs a representative. The only extra index needed
    is the last endpoint if the first and last keys coincide.
    """
    require(len(keys) > 0, 'decisions', 'no decisions to review')
    first = {}
    for i, key in enumerate(keys):
        first.setdefault(key, i)
    first[keys[-1]] = len(keys)-1
    return sorted(set(first.values()) | {0})


def uniform_indices(n, k):
    """Round evenly spaced positions in the original decision list."""
    require(1 <= k <= n, 'sampling', 'impossible budget')
    if k == 1:
        return [0]
    return [(2*i*(n-1) + k-1)//(2*(k-1)) for i in range(k)]


def audit_episode(ep, decisions, starts, include_frames=False, *, compact=False):
    name = ep['task_id'] + '/' + ep['collection'] + '/' + ep['episode_id']
    require(bool(decisions), name, 'a decision trace is required')
    keys = []
    for d in decisions:
        index = bisect_right(starts, d['frame'])-1 if starts else None
        source = d['source_subtask_index'] if compact else index
        keys.append((d['previous_memory_frame'], d['memory_frame'], source, index,
                     d['supervise_memory'], d['supervise_subtask']))
    chosen = select_points(keys)
    uniform = uniform_indices(len(keys), len(chosen))
    # Text is evaluated after selection. It is never part of the sampling key.
    snapshots = {s['frame']: s['memory'] for s in ep['snapshots']}
    updates = {i for i, k in enumerate(keys) if k[0] is not None and k[0] != k[1]}
    text_changes = {i for i in updates if snapshots[keys[i][0]] != snapshots[keys[i][1]]}
    sampled = {d['memory_frame'] for d in decisions if d['supervise_memory']}
    unique = set(keys)
    counts = dict(episodes=1, frames=ep['frame_count'], snapshots=len(snapshots),
                  supervised_snapshots=len(sampled), segments=len(starts),
                  decisions=len(keys), selected=len(chosen), distinct=len(unique),
                  selected_distinct=len({keys[i] for i in chosen}),
                  uniform_distinct=len({keys[i] for i in uniform}))
    if compact:
        counts['source_segments'] = len({key[2] for key in keys})
    for kind, indices in [('selected', chosen), ('uniform', uniform)]:
        counts[kind+'_snapshots'] = len({keys[i][1] for i in indices if decisions[i]['supervise_memory']})
        counts[kind+'_updates'] = len(updates.intersection(indices))
        counts[kind+'_text_changes'] = len(text_changes.intersection(indices))
        counts[kind+'_segments'] = len({keys[i][3] for i in indices if keys[i][3] is not None})
        if compact:
            counts[kind+'_source_segments'] = len({keys[i][2] for i in indices})
    counts['updates'] = len(updates)
    counts['text_changes'] = len(text_changes)
    require(counts['distinct'] == counts['selected_distinct'], name, 'uncovered handoff')
    record = dict(id=name, **counts)
    if include_frames:
        record['selected_frames'] = [decisions[i]['frame'] for i in chosen]
        record['uniform_frames'] = [decisions[i]['frame'] for i in uniform]
        record['previous_decision_frames'] = [decisions[i]['prev_decision_frame'] for i in chosen]
    return counts, record


def check_source_clock(ep, decisions, clocks):
    task, eid = ep['task_id'], ep['episode_id']
    ends = clocks[task]['ends'][eid]
    require(isinstance(ends, list) and ends and all(type(v) is int for v in ends)
            and all(a < b for a, b in zip([0]+ends, ends))
            and ends[-1] == ep['frame_count'], eid, 'invalid source segment ends')
    for row in decisions:
        expected = bisect_right(ends, row['frame'])
        require(row['source_subtask_index'] == expected, f'{task}/{eid}',
                f"wrong source segment at frame {row['frame']}, expected {expected}")


def audit(document, subtasks=None, include_frames=False, clocks=None):
    by_task = {}
    total = Counter()
    records = []

    def add(ep, decisions, starts):
        counts, record = audit_episode(ep, decisions, starts, include_frames, compact=subtasks is not None)
        total.update(counts)
        by_task.setdefault(ep['task_id'], Counter()).update(counts)
        records.append(record)

    if subtasks is None:
        require(clocks is None, 'clocks', 'source clocks require compact subtasks')
        validate(document, {})
        for ep in document['episodes']:
            add(ep, ep.get('decisions'), [s['start'] for s in ep.get('source_subtasks', [])])
    else:
        require(document.get('format') == 'robotwin_recap.multitask_memory_labels.v1' and
                subtasks.get('format') == 'robotwin_recap.rmbench_reviewed_subtasks.v1',
                'input', 'expected compact labels and reviewed subtasks')
        episodes = document['episodes']
        require(episodes and episodes.keys() == subtasks['episodes'].keys(),
                'episodes', 'episode lists differ or are empty')
        for name, item in episodes.items():
            ep, starts = compact_review(name, item, subtasks['episodes'][name])
            if clocks is not None:
                check_source_clock(ep, item['decisions'], clocks)
            add(ep, item['decisions'], starts)
    return dict(schema='rmbench.handoff-audit.v1', source_clocks_checked=clocks is not None,
                totals=dict(total),
                tasks={k: dict(v) for k, v in sorted(by_task.items())}, episodes=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review', type=Path, help='v1 review, or compact labels.json')
    parser.add_argument('--compact-subtasks', type=Path, help='paired compact subtasks.json')
    parser.add_argument('--source-clocks', type=Path, help='optional official segment ends by task and episode')
    parser.add_argument('--frames', action='store_true', help='include frame lists and original predecessors')
    args = parser.parse_args()
    try:
        other = read_json(args.compact_subtasks) if args.compact_subtasks else None
        clocks = read_json(args.source_clocks) if args.source_clocks else None
        if args.source_clocks and clocks is None:
            raise ValueError('empty source clock file')
        data = audit(read_json(args.review), other, args.frames, clocks)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        parser.exit(1, f'Cannot construct review index: {exc}\n')
    json.dump(data, sys.stdout, ensure_ascii=True, indent=2)
    print()


if __name__ == '__main__':
    main()

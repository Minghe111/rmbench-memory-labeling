#!/usr/bin/env python3
"""Verify a single review's referenced RGB images against its raw RMBench HDF5."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from .validate_annotation import ReviewError, read_json, validate
else:
    from validate_annotation import ReviewError, read_json, validate


def _references(episode):
    """Traverse the image-bearing fields in the validated v1 schema."""
    for snapshot in episode['snapshots']:
        yield from snapshot['evidence']
    for fact in episode.get('facts', []):
        yield from fact['evidence']
        yield from fact.get('end_evidence', [])
    for stage in episode.get('stages', []):
        for evidence in stage['evidence'].values():
            yield from evidence


def verify_rgb(document: dict, hdf5_path: str | Path, *, require_checksums: bool = False) -> dict:
    """Decode each referenced (frame, camera) once and compare any declared RGB hashes.

    One checksum anywhere in the review covers that image. Unhashed images
    get a computed digest for later pinning, but do not count as matches.
    """
    validate(document, {})
    if len(document['episodes']) != 1:
        raise ReviewError('Expected exactly one reviewed trajectory per HDF5 file')
    episode = document['episodes'][0]
    expected = {}
    references = 0
    for image in _references(episode):
        key = (image['frame'], image['camera'])
        references += 1
        # validate() already rejected conflicting checksums for any one image.
        if 'sha256' in image:
            expected[key] = image['sha256'].lower()
        else:
            expected.setdefault(key, None)

    if require_checksums:
        for (frame, camera), digest in expected.items():
            if digest is None:
                raise ReviewError(f'{camera} frame {frame}: missing RGB checksum')

    # Keep schema checks and CLI help available without renderer dependencies.
    import cv2
    import h5py
    if __package__:
        from .render_evidence import CAMERAS, decode_rgb
    else:
        from render_evidence import CAMERAS, decode_rgb

    frames = []
    with h5py.File(hdf5_path, 'r') as h5:
        streams = {}
        for camera in sorted({role for _, role in expected}):
            path = f'observation/{CAMERAS[camera]}/rgb'
            stream = h5.get(path)
            if not isinstance(stream, h5py.Dataset):
                raise ReviewError(f'Missing camera stream {path}')
            if not stream.ndim:
                raise ReviewError(f'{path} must have a frame axis')
            if len(stream) != episode['frame_count']:
                raise ReviewError(f"{camera}: expected {episode['frame_count']} frames, got {len(stream)}")
            streams[camera] = stream
        for (frame, camera), declared in sorted(expected.items()):
            try:
                rgb = decode_rgb(streams[camera][frame])
                if not rgb.size:
                    raise ValueError('Empty RGB image')
            except (ValueError, OSError, cv2.error) as exc:
                raise ReviewError(f'{camera} frame {frame}: {exc}') from exc
            actual = sha256(rgb.tobytes()).hexdigest()
            if declared is not None and declared != actual:
                raise ReviewError(f'{camera} frame {frame}: RGB checksum mismatch '
                                  f'(expected {declared}, got {actual})')
            frames.append({
                'frame': frame, 'camera': camera, 'shape': list(rgb.shape),
                'sha256': actual, 'matched': declared is not None,
            })

    matched = sum(image['matched'] for image in frames)
    return {
        'task_id': episode['task_id'], 'collection': episode['collection'],
        'episode_id': episode['episode_id'], 'frame_count': episode['frame_count'],
        'references': references, 'unique_frames': len(frames),
        'matched_checksums': matched, 'missing_checksums': len(frames) - matched,
        'frames': frames,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('review', type=Path, help='Single-trajectory rmbench.memory-review.v1 JSON')
    parser.add_argument('hdf5', type=Path, help='Corresponding raw RMBench HDF5 file')
    parser.add_argument('--require-checksums', action='store_true',
                        help='Require a declared RGB SHA-256 for each unique camera/frame pair')
    args = parser.parse_args()
    try:
        report = verify_rgb(read_json(args.review), args.hdf5, require_checksums=args.require_checksums)
    except ImportError as exc:
        parser.exit(1, f'Install the packages in requirements.txt to verify RGB evidence: {exc}\n')
    except (ValueError, OSError) as exc:
        parser.exit(1, f'RGB verification failed: {exc}\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()

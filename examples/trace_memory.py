"""Print the supervised memory trace for the bundled synthetic examples."""

import json
from pathlib import Path


def trace(episode):
    """Yield decision, snapshot and fact IDs in annotation order."""
    snapshots = {row["frame"]: row for row in episode["snapshots"]}
    for decision in episode["decisions"]:
        if not decision["supervise_memory"]:
            continue
        snapshot = snapshots[decision["memory_frame"]]
        ids = dict.fromkeys(
            fact for claim in snapshot["claims"] for fact in claim["facts"]
        )
        yield decision["frame"], snapshot["frame"], tuple(ids)


def main():
    path = Path(__file__).with_name("semantic-review.json")
    review = json.loads(path.read_text(encoding="utf-8"))
    for episode in review["episodes"]:
        print(f"\n{episode['task_id']} / {episode['episode_id']}")
        seen = set()
        for decision, frame, facts in trace(episode):
            seen.update(facts)
            print(f"  decision {decision} <- memory {frame}   {', '.join(facts)}")
        missed = [fact["id"] for fact in episode["facts"] if fact["id"] not in seen]
        print("  absent from supervised targets:", ", ".join(missed) or "none")


if __name__ == "__main__":
    main()

# RMBench Memory Labeling

[![RMBench · Red block recall in a recorded bimanual rollout](assets/project-cover.jpg)](assets/rmbench-rollout.mp4?raw=true)

**Which observations actually reach a robot's training targets?** This Codex skill and Python toolkit connect each sentence in a robot's memory to the camera frames that support it. You can inspect a single handoff or follow a full trajectory.

[Watch the rollout](assets/rmbench-rollout.mp4) · [Run the small example](#try-it-locally) · [Read the schema](references/annotation-schema.md) · [中文说明](#中文说明)

## Rollout · Which mat was the block on?

The robot moves a red block to the center of the table, presses a button and returns the block to its original mat. At the button press, all three cameras show the current scene. The robot still needs to remember where the block started.

[![RMBench simulation, seed 4. The head and wrist cameras follow the block from the front mat and back.](assets/rmbench-rollout.gif)](https://github.com/Minghe111/rmbench-memory-labeling/raw/refs/heads/main/assets/rmbench-rollout.mp4)

[Watch or download the full MP4](https://github.com/Minghe111/rmbench-memory-labeling/raw/refs/heads/main/assets/rmbench-rollout.mp4) · 21.72 s · RMBench simulation · Front mat · Seed 4

The simulator's counter changes from 0 to 1 between frames **207 and 208**. The return first registers on frame **350**. Inspect the [six indexed events](examples/rollout-events.json) or open [the interactive replay](examples/review.html) locally after cloning. The viewer lets you step through the original video one frame at a time.

## What would a reviewer miss with uniform sampling?

Across **600 demonstrations and 12 tasks**, 73,010 candidate decisions reduce to **24,083 review points** when we keep one example of each handoff and retain both endpoints. A handoff records the previous and current memory IDs, the original and revised subtask intervals, and the supervision flags.

At the same review budget, uniform sampling captured **3,136 of 9,058** changes in memory text. Handoff selection captured **9,058 of 9,058**. It uses the annotation structure to select points. The text comparison runs afterwards.

![Uniform and handoff selection compared at the same budget](assets/review-coverage.svg)

We also read **1,350 referenced camera images** from 50 block-return demonstrations. All 50 HDF5 file digests matched the source manifest. The annotations lacked pixel digests, so a second decode checked the values computed on the first pass.

These results measure review coverage and image consistency. Human review time, label correctness and robot success require separate evaluation. The rollout above illustrates how to inspect a boundary. The counts come from the archived training annotations.

[Evaluation protocol](references/handoff-audit.md) · [Per-task results](examples/review-summary.json) · [Review sampler](scripts/audit_handoffs.py) · [RGB verification](scripts/verify_rgb.py)

## Follow one fact through the pipeline

Start with the original mat. The block can leave the mat while its starting location remains relevant to the return instruction. To audit that fact, check three things in order.

1. **What was visible?** Find the last frame before the lift with a clear view of the block and mat. Record the camera and frame in the [evidence fields](references/annotation-schema.md).
2. **What was retained?** Follow the fact ID across memory snapshots. A later view of the empty mat alone cannot tell you which block started there.
3. **What reached training?** Run the trace below. A fact can be correct and still disappear between two sampled decisions. Compare the short-lived `press_in_progress` with the persistent `pressed` outcome.

The [rollout event index](examples/rollout-events.json) belongs to the recorded demonstration. The [small fixture](examples/semantic-review.json) below uses its own frame numbers so you can debug the sampler without HDF5 files.

## Try it locally

With Python 3.11 or newer, run the included examples using only the standard library.

```bash
git clone https://github.com/Minghe111/rmbench-memory-labeling.git
cd rmbench-memory-labeling
python scripts/validate_annotation.py examples/semantic-review.json
python examples/trace_memory.py
python scripts/audit_handoffs.py examples/semantic-review.json --frames
python -m unittest discover -s tests
```

The validator checks 22 facts across [three synthetic tasks](examples/semantic-review.json). **19 appear in supervised memory targets.** The trace shows which three are missing and which memory snapshot each decision reads.

```text
decision 0 <- memory 0   origin
decision 2 <- memory 2   origin, pressed, retreat
decision 5 <- memory 4   origin, pressed, return_in_progress
decision 6 <- memory 6   origin, pressed, returned
```

The left gripper starts pressing at frame 1. The button is down at frame 2, and the right gripper takes over at frame 4. The brief action `press_in_progress` falls between samples. The outcome `pressed` persists. This is why the tool tracks the first visible motion, the outcome and the handoff separately.

### Compare the three missed facts

| Example | Absent from sampled memory targets | What to inspect |
| --- | --- | --- |
| Button | `press_in_progress` | Compare the first motion with the frame where the button is down. |
| Cover | `cover_partial` and `uncover_partial` | Check which observations fall between consecutive decisions. |
| Battery | None | Use this as a control when modifying the sampling interval. |

## Review a trajectory

### Install the Codex skill

```bash
git clone https://github.com/Minghe111/rmbench-memory-labeling.git ~/.codex/skills/rmbench-memory-labeling
```

Invoke `$rmbench-memory-labeling` with the local trajectory path, task, collection and frame interval. For each memory claim, identify the supporting camera, the first frame where it holds and when it stops being true.

### Inspect camera evidence

Install the optional renderer dependencies from the repository root.

```bash
python -m pip install -r requirements.txt
python scripts/render_evidence.py path/to/episode.hdf5 --window-end 120 \
  --output evidence.png --metadata evidence.json
```

The default contact sheet shows frames 117–120, with one column per synchronized camera. Replace `--window-end 120` with `--frames 100 110 120` to compare specific moments.

Check the images against each claim. The validator checks fact lifetimes, clause references, decision history and, when provided, official annotation intervals. See the [task guide](references/task-rules.md) and [annotation schema](references/annotation-schema.md).

## 中文说明

上面是 RMBench 仿真中一次完整的三视角回放。机器人把红色方块移到桌面中央，按下按钮，再把方块送回最初的前垫。第 207 帧按键计数还是 0，第 208 帧首次变成 1，第 350 帧首次显示归位成功。标注时要分开记录方块的初始位置、按键结果和归位结果。

下载仓库后用浏览器打开[交互展示页](examples/review.html)，可以逐帧查看三机位录像，并切换 12 个任务的抽样结果。按记忆和子任务的交接位置选取审阅点，600 条示范从 73,010 个候选点减少到 24,083 个，覆盖了全部 9,058 次记忆文字变化。同等数量的等距抽样覆盖了 3,136 次。原始标注和训练样本保持不变。

命令行示例使用单独构造的短轨迹，方便逐帧检查哪些事实进入了训练样本。运行 `python examples/trace_memory.py` 可以逐条查看采样结果。检查真实轨迹时，先对照三路相机画面确定动作起点、完成时刻和交接时刻，再把英文记忆中的每句话对应到具体证据帧。

## References and license

[RMBench](https://github.com/RoboTwin-Platform/RMBench) · [Official HDF5 data](https://huggingface.co/datasets/TianxingChen/RMBench) · [Multi-Scale Embodied Memory](https://arxiv.org/abs/2603.03596v2)

The skill and scripts are available under the [MIT License](LICENSE). Use the upstream dataset under its published terms.

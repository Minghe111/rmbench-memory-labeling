# RMBench Memory Labeling

**Which observations actually reach a robot's training targets?** This Codex skill and Python toolkit connect each sentence in a robot's memory to the camera frames that support it. You can inspect a single handoff or follow a full trajectory.

![Annotated button press and block return, with the six facts tracked across seven frames](assets/memory-timeline.gif)

*Illustration of the synthetic button example.* [Download the 10-second MP4](https://github.com/Minghe111/rmbench-memory-labeling/raw/refs/heads/main/assets/memory-timeline.mp4) · [Inspect the source annotations](examples/semantic-review.json)

## Try it locally

With Python 3.11 or newer, run the included examples using only the standard library.

```bash
git clone https://github.com/Minghe111/rmbench-memory-labeling.git
cd rmbench-memory-labeling
python scripts/validate_annotation.py examples/semantic-review.json
python examples/trace_memory.py
```

The validator checks 22 facts across three synthetic tasks. **19 appear in supervised memory targets.** The trace shows which three are missing and which memory snapshot each decision reads.

```text
decision 0 <- memory 0   origin
decision 2 <- memory 2   origin, pressed, retreat
decision 5 <- memory 4   origin, pressed, return_in_progress
decision 6 <- memory 6   origin, pressed, returned
```

The left gripper starts pressing at frame 1. The button is down at frame 2, and the right gripper takes over at frame 4. The brief action `press_in_progress` falls between samples. The outcome `pressed` persists. This is why the tool tracks the first visible motion, the outcome and the handoff separately.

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

这个工具用来检查机器人在每一步能看到什么、应该记住什么，以及哪些事实最终进入了训练样本。以上面的示例为例，第 1 帧左手正在按按钮，第 2 帧按钮已经按下，第 4 帧右手才开始把积木放回原位。第 5 帧做决策时，读取的是第 4 帧的记忆。

运行 `python examples/trace_memory.py` 可以逐条查看采样结果。检查真实轨迹时，先对照三路相机画面确定动作起点、完成时刻和交接时刻，再把英文记忆中的每句话对应到具体证据帧。

## References and license

[RMBench](https://github.com/RoboTwin-Platform/RMBench) · [Official HDF5 data](https://huggingface.co/datasets/TianxingChen/RMBench) · [Multi-Scale Embodied Memory](https://arxiv.org/abs/2603.03596v2)

The skill and scripts are available under the [MIT License](LICENSE). Use the upstream dataset under its published terms.

# RMBench Memory Labeling

**Which observations actually reach a robot's training targets?** This Codex skill and Python toolkit connect each sentence in a robot's memory to the camera frames that support it. You can inspect a single handoff or follow a full trajectory.

## Rollout · Which mat was the block on?

The robot moves a red block to the center of the table, presses a button and returns the block to its original mat. At the button press, all three cameras show the current scene. The robot still needs to remember where the block started.

[![RMBench simulation, seed 4. The head and wrist cameras follow the block from the front mat and back.](assets/rmbench-rollout.gif)](https://github.com/Minghe111/rmbench-memory-labeling/raw/refs/heads/main/assets/rmbench-rollout.mp4)

[Watch or download the full MP4](https://github.com/Minghe111/rmbench-memory-labeling/raw/refs/heads/main/assets/rmbench-rollout.mp4) · 21.72 s · RMBench simulation · Front mat · Seed 4

By step **209**, the environment has registered one press. At step **350**, it confirms a successful return. The toolkit lets you trace the starting location, the press and the return as separate facts.

## Try it locally

With Python 3.11 or newer, run the included examples using only the standard library.

```bash
git clone https://github.com/Minghe111/rmbench-memory-labeling.git
cd rmbench-memory-labeling
python scripts/validate_annotation.py examples/semantic-review.json
python examples/trace_memory.py
```

The validator checks 22 facts across [three synthetic tasks](examples/semantic-review.json). **19 appear in supervised memory targets.** The trace shows which three are missing and which memory snapshot each decision reads.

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

上面是 RMBench 仿真中一次完整的三视角回放。机器人把红色方块移到桌面中央，按下按钮，再把方块送回最初的前垫。第 209 步，环境已记录一次按键。第 350 步，环境判定归位成功。标注时要分开记录方块的初始位置、按键结果和归位结果。

命令行示例使用单独构造的短轨迹，方便逐帧检查哪些事实进入了训练样本。运行 `python examples/trace_memory.py` 可以逐条查看采样结果。检查真实轨迹时，先对照三路相机画面确定动作起点、完成时刻和交接时刻，再把英文记忆中的每句话对应到具体证据帧。

## References and license

[RMBench](https://github.com/RoboTwin-Platform/RMBench) · [Official HDF5 data](https://huggingface.co/datasets/TianxingChen/RMBench) · [Multi-Scale Embodied Memory](https://arxiv.org/abs/2603.03596v2)

The skill and scripts are available under the [MIT License](LICENSE). Use the upstream dataset under its published terms.

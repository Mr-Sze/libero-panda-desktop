# SmolVLA 自动演示

在 Windows 桌面双击 **SmolVLA 自动演示**。橙色图标启动单臂 VLA，原有青色图标 **LIBERO Panda 双臂仿真** 仍用于手动控制。首次加载可能需要十几秒。如果窗口已经显示“任务成功”，点击 **重跑** 就能从头看一次。应用运行时保持模型驻留显存，关闭窗口即可释放。

## 自由输入指令

启动后应用等待输入。点击底部 **输入指令** 或按 **T**，输入中文或英文。第二栏是实际发送给模型的英文，可以直接修改。请先核对译文，指令过长时请缩短到 48 个词元以内。建议一次只要求完成一个动作。

- **从当前状态执行** 保留机械臂姿态和物体位置，丢弃上一条指令尚未执行的动作，按新指令重新推理。
- **复位后执行** 把桌面和机械臂恢复到当前场景的初始状态后执行。**重跑** 也会复位。
- 可以试试“把盘子向左推一点”、`pick up the wine bottle`。模型会尝试执行。自由文本不会添加物体，陌生动作、复杂空间关系或多步要求可能失败。
- 当英文与某个 LIBERO-Goal 目标匹配时，应用检查该目标是否完成。其他指令显示“手动判断结果”，请观察画面并适时暂停。300 步后自动停止。即使模型恰好达成旧任务目标，也不会用它给自由指令打分。
- 常用中文表达使用本地术语对照，其余中文由 [OPUS-MT 中文到英文模型](https://huggingface.co/Sams200/opus-mt-zh-en) 离线翻译。原模型来自 [Helsinki-NLP](https://huggingface.co/Helsinki-NLP/opus-mt-zh-en)，由 Sams200 转为 CTranslate2 格式，许可为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。英文原文可直接输入。应用不把指令上传到网络。

## 操作

- **开始** 运行当前显示的指令。**上一项 / 下一项**（B / N）切回 LIBERO-Goal 的 10 条预设指令，切换后自动开始。
- **换场景**（V）保留指令并切换桌面的初始状态。每个任务有 50 个，界面从 01 开始编号。
- **暂停 / 继续**（空格）暂停或恢复执行。**重跑**（R）保留当前场景编号，再调用模型。Esc 退出。
- 左侧为观察全景，右侧为模型使用的主相机和腕部相机。模型还读取末端位置、轴角姿态和夹爪关节位置。每次预测 50 步，执行前 10 步后重新观察。单臂使用 7 维相对动作，最后一维控制夹爪。没有录制用户桌面或训练模型。

## 这台电脑上的演示结果

[打开本机录像](SmolVLA-LIBERO.mp4) · 约 42 秒 · 12 帧/秒。视频保留每个仿真动作，省略模型推理等待时间，并在开头与结尾短暂停留。桌面应用每次都重新推理。

| 视频位置 | 任务 | 初始场景 | 动作步数 | 模型调用 | LIBERO 判定 |
| --- | --- | --- | ---: | ---: | --- |
| 00:00 | 奶油奶酪放入碗中 | 02 | 88 | 9 | 成功 |
| 00:10 | 把碗放到盘子上 | 01 | 80 | 8 | 成功 |
| 00:19 | 打开中间抽屉 | 01 | 118 | 12 | 成功 |
| 00:32 | 打开炉灶 | 01 | 87 | 9 | 成功 |

这些是挑选的演示片段。奶酪任务在场景 01 首测时达到 300 步上限，换到 02 才成功，因此启动默认选择 02。另测“把碗放到炉灶上”场景 01 在 84 步完成。其余任务未逐项验证。部分动作在 LIBERO 首次判定成功时会立刻停止。以上结果不能用于估算整个基准的成功率。

## 安装与复现

- 模型为 [LeRobot 的 SmolVLA-LIBERO](https://huggingface.co/lerobot/smolvla_libero)，Apache-2.0。[ModelScope 镜像](https://modelscope.cn/models/lerobot/smolvla_libero) 提供权重，已按仓库 SHA-256 校验。主文件哈希为 `9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8`。使用 [SmolVLM2-500M](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct) 的本地配置和分词器。模型全部 500 个权重条目通过严格加载。
- 推理代码提取自 [LeRobot 0.4.4](https://github.com/huggingface/lerobot/tree/v0.4.4/src/lerobot/policies/smolvla)，保留其流匹配采样和视觉语言模型实现，去掉训练和硬件接口依赖。按 [LeRobot 设置](https://huggingface.co/lerobot/smolvla_libero/discussions/2) 每 10 步重新规划。任务使用 [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) 的单臂 Panda 和官方初始状态。随机种子为 42，输入为两路 256 × 256 RGB 画面。GPU 输出可能有小幅差异。
- 本地环境为 Python 3.12、PyTorch 2.7.1+cu126、Transformers 4.57.3，仿真仍使用项目的 Python 3.11。两者通过本机管道通信，模型无需联网。GPU 为 NVIDIA GeForce RTX 3060 Laptop。运行时请保留原项目的 outputs 和 work 目录及位置。
- 应用入口为 `outputs/SmolVLA.exe`。推理模型和环境在 `work/vla` 下。最近一次运行的状态在 `work/vla/last-run.json`。启动异常可查看 `work/SmolVLA-error.log` 与 `work/vla/inference.log`。无需修改原来的手动仿真应用。


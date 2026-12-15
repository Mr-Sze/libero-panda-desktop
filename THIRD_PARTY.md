# 组件来源与版本

本仓库保存 Windows x64 上用于研究和仿真的私有快照。第三方模型、场景、网格、代码、字体和二进制依赖各自保留原作者声明。运行包内保留 Python 软件包提供的许可证和元数据。本机已有的操作系统、驱动和系统字体不包含在内。

| 组件 | 快照内容与来源 |
|---|---|
| LIBERO | [Hugging Face LIBERO](https://github.com/huggingface/LIBERO) 的 hf_libero 0.1.6。[随包许可](notices/LICENSE-hf_libero.txt) |
| 机器人和物理仿真 | [robosuite](https://github.com/ARISE-Initiative/robosuite) 1.4.0、[MuJoCo](https://github.com/google-deepmind/mujoco) 3.3.7。保留本机 robosuite 配置，关闭 Numba 和 robosuite 内置 GPU 画面，应用使用独立 MuJoCo 渲染器。 |
| RRT-Connect | [motion-planners](https://github.com/caelan/motion-planners/tree/dba9aac6c5204b303c8d36b6a8291d1bbb6ba678)，提交 dba9aac6c5204b303c8d36b6a8291d1bbb6ba678。[许可](work/semantic/motion-v3/vendor/motion-planners-dba9aac6c5204b303c8d36b6a8291d1bbb6ba678/LICENSE) |
| 语义模型 | [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B)，[Unsloth GGUF](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) 的 Q4_K_M 权重及 mmproj-F16。文件级 SHA-256 见版本清单。 |
| 推理后端 | [llama.cpp b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) Windows Vulkan x64。[许可](notices/LICENSE-llama.cpp.txt) 和 [LLVM OpenMP 声明](notices/LICENSE-LLVM-OpenMP.txt) |
| SmolVLA | [lerobot/smolvla_libero](https://huggingface.co/lerobot/smolvla_libero) 的权重及归一化参数。[模型说明](notices/SmolVLA.md)。另含 [SmolVLM2-500M-Video-Instruct](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct) 配置和分词器。 |
| 策略代码 | 从 [LeRobot 0.4.4](https://github.com/huggingface/lerobot/tree/v0.4.4/src/lerobot/policies/smolvla) 提取推理模块，移除训练与实体机器人接口，保留原文件署名。[随附许可证](work/vla/LICENSE-LeRobot.txt) |
| 中文翻译 | [Sams200/opus-mt-zh-en](https://huggingface.co/Sams200/opus-mt-zh-en)，来自 Helsinki-NLP 的 [OPUS-MT](https://huggingface.co/Helsinki-NLP/opus-mt-zh-en)，Sams200 转为 CTranslate2 格式。[署名](notices/OPUS-MT.md) 和 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| 运行时 | Python 3.11、Python 3.12、PyTorch 2.7.1+cu126、Transformers 4.57.3 等。详见 [packages.json](packages.json) 和各目录下的 LICENSE 及 dist-info。 |

Release 用于恢复同一版程序。主程序、依赖与模型是分开的，版本识别以 [release-lock.json](release-lock.json) 和 [runtime.sha256](runtime.sha256) 列出的文件为准。

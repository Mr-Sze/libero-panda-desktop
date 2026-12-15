# Panda Desktop · LIBERO + Franka Panda

Windows x64 本地仿真快照，版本 **v7.0.0**。包含 Qwen3.5-9B 语义控制、手动单臂和双臂、SmolVLA-LIBERO。运行时无需外部模型服务。使用仿真物体状态与相机画面，未连接实体机器人。

[完整版本和附件](https://github.com/Mr-Sze/libero-panda-desktop/releases/tag/v7.0.0) · [语义控制说明](outputs/Panda-语义控制说明.md) · [示例录像](outputs/Panda-primitives.mp4) · [元操作目录](outputs/Panda-operations.json) · [实测任务数据](outputs/Panda-Goal-tests.json)

## Windows复现
建议使用 Windows 11 x64、16 GB 或更多内存、支持 OpenGL 的显卡、短且可写的 NTFS 路径，例如 `D:\Panda`。完整恢复预留 **35 GB** 磁盘空间，包含下载缓存、拼接临时文件和解压后的程序。请安装对应显卡驱动。原机为 NVIDIA RTX 3060 Laptop 6 GB。语义控制使用 Vulkan 并可尝试 CPU 回退，SmolVLA 需要能运行 PyTorch cu126 的 NVIDIA CUDA 显卡。两个模型请分开运行。

### 方式一 · 从私有 GitHub 仓库恢复

安装 [Git for Windows](https://git-scm.com/download/win) 和 [GitHub CLI](https://cli.github.com/)，新开 PowerShell。用有权读取本私有仓库的 GitHub 账号登录。命令中的目标目录应为空。

```powershell
gh auth login --hostname github.com
gh repo clone Mr-Sze/libero-panda-desktop D:\Panda -- --branch v7.0.0 --single-branch
Set-Location D:\Panda
.\restore.cmd -Mode Full
.\test.cmd full
```

也可用 GitHub 页面下载 v7.0.0 的源码 ZIP，解压到短目录，登录 GitHub CLI 后双击 `restore.cmd`。源码 ZIP 只包含代码、桌面入口、录像和清单。恢复脚本会从本版本的 GitHub Release 下载所需附件，无需预装 Python、Conda、PyTorch 或另找模型。每个分片最大 96 MiB，下载中断后重新执行会跳过校验通过的分片。

### 方式二 · 离线迁移

如果已经拿到 `Panda-Desktop-v7.0.0-offline.zip`，完整解压后进入含 `restore.cmd` 及 `payload` 的目录。无需登录 GitHub。

```powershell
.\restore.cmd -Mode Full -Offline
.\test.cmd full
```

也可以在已登录的电脑上运行 `.\restore.cmd -Mode Full -DownloadOnly`，把项目目录连同 `payload` 一起复制到另一台电脑。若只移动已安装的目录，关闭应用后在新位置执行 `.\restore.cmd -Mode Full -VerifyOnly`，它会重新校验文件并按当前位置生成 LIBERO 配置。若提示缺少文件，请用完整缓存重新恢复。

## 选择安装范围

| 命令 | 下载量约 | 可用入口 | 实际仿真测试 |
|---|---:|---|---|
| `.\restore.cmd -Mode Core` | 0.51 GB | `outputs\Panda.exe` 双臂，`outputs\run.cmd` 单臂 | `.\test.cmd core` |
| `.\restore.cmd -Mode Qwen` | 7.15 GB | Core 和 `outputs\Semantic.exe` | `.\test.cmd qwen` |
| `.\restore.cmd -Mode Smol` | 4.52 GB | Core 和 `outputs\SmolVLA.exe` | `.\test.cmd smol` |
| `.\restore.cmd -Mode Full` | 11.16 GB | 全部入口 | `.\test.cmd full` |

运行前请关闭已打开的同类应用。首次启动可能花费数分钟。可以将 EXE 的快捷方式放到桌面，请保留 EXE 与源码的相对位置。

## 试一条自由指令

打开 `outputs\Semantic.exe`，输入「把酒瓶放进第一层抽屉，等两秒，检查酒瓶是否在第一层」。按回车后点「元操作」核对模型翻译与实际顺序。程序应补上拉开抽屉的步骤。点击「执行」连续运行，或用「逐项执行」观察每项操作。酒瓶直立时高于抽屉，放入后抽屉保持打开。

[手动仿真指南](outputs/操作指南.md) · [SmolVLA 使用说明](outputs/SmolVLA使用说明.md) · [任务编译](outputs/semantic_plan.py) · [任务搜索](outputs/panda_goals.py) · [元操作调度](outputs/panda_ops.py) · [运动控制](outputs/semantic_motion.py)

## 版本一致性与测试

- [release-lock.json](release-lock.json) 固定版本、117 个附件分片、完整包的大小和 SHA-256。脚本先逐片校验，再拼接和校验整包。保留下载缓存可离线重装。恢复用 Windows 自带的 PowerShell 和 tar.exe，只覆盖本项目的运行文件及生成的配置。
- [application.sha256](application.sha256) 固定应用文件。[runtime.sha256](runtime.sha256) 记录解压后的运行文件。[packages.json](packages.json) 记录实际依赖版本。运行环境来自本机快照，包含 LIBERO 场景、初始状态、修改过的 robosuite 配置和必要 DLL，避免重新用 pip 安装时出现差异。
- 恢复时自动检查依赖、10 组任务文件和 72 条规划测试。完整性检查需要读取数万个文件，磁盘慢时请等待。随后用 `test.cmd full` 分别运行双臂物理步进、SmolVLA 双相机推理和 Qwen 指令到抽屉放瓶的完整任务。查看终端输出的 PASS 与进程返回码。[独立目录中的实际运行记录](notices/restore-smoke.txt)。
- [分任务记录](outputs/Panda-Goal-tests.json) 来自复用 Qwen 生成的指令，在 LIBERO-Goal 每项任务各自第 2 个初始状态执行并检查原始目标。只覆盖每项任务的一个初态。显卡、驱动及数值差异会影响结果，模型也可能误解指令。
- 若要重新运行上述十项测试，可在仓库根目录执行下面命令。测试会刷新 `outputs/Panda-Goal-tests.json`，请先保留自己的记录。全量语言与元操作的示例记录见 [combo9.log](work/semantic/ops-v7/combo9.log)。

```powershell
Set-Location outputs
..\work\env\python.exe -B -s -X utf8 -u -c "import runpy; runpy.run_path('../work/semantic/ops-v7/benchmark.py')"
Set-Location ..
```

## 故障排查

- 提示找不到附件或 404 时，用 `gh auth status` 确认当前账号有仓库读取权限。网络异常可重新运行，或改用离线包。
- 解压失败时检查可写空间及路径长度，建议直接使用 `D:\Panda`。不要从压缩包预览窗口启动。
- 显卡加载异常时检查 OpenGL、Vulkan 或 NVIDIA 驱动，关闭其他占用显存的应用。若需要重新探测设备，可关闭应用后移走自动生成的 `work\semantic\q9\devices.json`。
- 应用错误记录在 `work\semantic\app.log`、`work\semantic\q9\server.log` 或 `work\vla\inference.log`。不要把含本机路径的运行日志或 GitHub 凭据提交到仓库。

## 快照范围

保留当前可运行版本、源码、构建入口、使用手册、关键测试与录像、全部推理模型和运行依赖。原版说明中的旧模型、开发试验目录及历次回滚路径只适用于开发机。该快照排除了旧 2B 模型、废弃开发备份、包管理缓存、非运行所需的编译与调试文件、个人设置及登录凭据。请按[第三方组件说明](THIRD_PARTY.md)保留原有授权及署名。

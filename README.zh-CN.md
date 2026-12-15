# Anyone3D

[English](README.md) · **简体中文**

**我搞定了数字人，从一张脸开始。**

我用 **GPT-6.3 Astra + Blender** 搭了一套流程，把一张人像变成带表情控制的 3D 头模。

**真实几何。可编辑的形态键。连续可调的表情。** 成品的表情调节和渲染都在 Blender 内完成。

[![Sam 的 Blender 头模在白底下旋转 360°，展示微笑、张口和其他表情](media/sam-360.webp)](https://raw.githubusercontent.com/CharlieDreemur/Anyone3D/main/media/sam-360.mp4)

**Sam · 360° 表情演示** · [原始 MP4 · 5 秒 · 1728 × 972 · 48 fps](https://raw.githubusercontent.com/CharlieDreemur/Anyone3D/main/media/sam-360.mp4) · [查看 Sam 的制作参数](examples/sam/README.md)

视频里的 Sam 还带有单独制作的表情。公开版技能以闭嘴为基形，提供 `smile` 和 `jawOpen` 两个滑杆。在 Blender 的「物体数据属性 → 形态键」中，把两者分别设为 `0.4` 和 `0.2`，就能看到微微张嘴的笑容。

## 安装

以下命令适用于 Codex 默认技能目录。已有自定义 `CODEX_HOME` 时将下方目录换成其 `skills` 子目录。其他 Agent 可直接把仓库根目录放到各自的技能路径下。

```sh
git clone https://github.com/CharlieDreemur/Anyone3D.git "$HOME/.codex/skills/anyone3d"
cd "$HOME/.codex/skills/anyone3d"
python -m pip install -r requirements.txt
```

需要 Python 3.10+ 和 Blender。实测 Python 3.13、Pillow 12.2、Blender 5.2.5。若系统 Python 限制安装，可先创建并激活虚拟环境。Blender 使用自带的 Python 和 NumPy。将 `blender` 加入 PATH，或在运行 Agent 的环境设置 `BLENDER` 指向可执行文件。例如 PowerShell 中可用 `$env:BLENDER = 'D:\Apps\Blender\blender.exe'`，Linux 或 macOS 可用 `export BLENDER=/path/to/blender`。

## 从一张照片开始

在新会话里附上照片，发送下方指令。

```text
$anyone3d 按这张照片做一个 Blender 头模。先给我看微笑、闭嘴、张口三张白底正面图，等我确认。确认后用闭嘴图作为默认表情，和我确定起始模型。最后交付可调表情的 .blend 和五张验收图。
```

每张新照片都要先用[指定提示词](references/prompt.md)生成一张三联图。Agent 将它拆成三张独立图片，等你审核通过后，才用中间的闭嘴图作为初模参考。如果 Agent 没有出图工具，可将它提供的提示词和原照交给自己的图像工具，再把生成的三联图交回审核。

审核通过后，选择起始模型。

- **自备 GLB**。Sam 使用这条路线。提供带纹理、嘴唇自然合拢的静态头模，尽量保留唇部网格密度。
- **[Tripo](references/tripo.md)**。可将闭嘴图交给 Tripo 生成起始模型。上传及可能产生的费用需要另行确认。
- **本地粗模**。只有一张照片时，可先用 `--local` 估算头部体积，离线预演表情。

## 快速自测

在仓库根目录运行。无需私人素材、API 密钥、网络或 Node.js。用一个全新的目录存放模拟结果。

```sh
python tests/smoke.py --scan --keep ../head-demo
```

测试使用程序画出的几何头像，检查未批准任务被拦截、三格切割、本地头壳、带纹理 GLB 的导出与重新导入、表情拟合、口腔联动、五张渲染、三角形翻面与保存后重新打开。只有测试刚创建的合成样本会自动通过审核。打开 `../head-demo/test job/scanDemo/compare.html` 查看对照，或打开同目录的 `Head.blend` 试滑杆。去掉 `--keep ../head-demo` 可在临时目录运行。

## 工作方式

| 阶段 | 由谁完成 | 产物 |
| --- | --- | --- |
| 参考图 | Agent 用宿主图像工具生成，脚本纠正 EXIF、按像素分格 | `prompt.txt`、`sheet.png`、`references/*.png` |
| 审核 | 用户确认身份、表情与默认图，Agent 记录本次摘要 | `review.html`、`approval.json` |
| 起始几何 | 自备静态头部 GLB、经用户另行同意的 Tripo，或本地估算 | GLB 路径会得到 `scan.png` 和 `scan.blend` |
| 标定 | Agent 看图写像素标点，按眼线对齐，再局部修正轮廓、鼻、嘴和下巴 | `points.json`、`landmarks.html` |
| 表情 | 沿网格边分开唇缝，建立内衬、牙弓、牙龈和舌的联动 | 闭嘴基形、`smile`、`jawOpen` |
| 复核 | 比对三张正面图、35° 和 90° 侧视，调整参数后以新版本输出 | `Head.blend`、`compare.html`、`metrics.json`、`reopened.json` |

建议使用带底色、法线和粗糙度数据的 GLB。参阅[拟合指南](references/fitting.md)检查模型朝向、唇线和标点。对于数百万面的**单网格** Tripo 模型，可选装 Node.js 22+ 并在仓库执行 `npm ci --ignore-scripts`，再给 inspect 加 `--reduce 520000`。其余流程不依赖 Node.js。

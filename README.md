# Image to Blender Head

一张人脸参考图 → 正面三表情审核 → 初模 → 可编辑的 Blender 头模。

这是可直接安装的 [Agent Skill](SKILL.md)。Agent 使用宿主的参考图生成工具制作白底三联图，分别展示**微笑、闭嘴、张口**，等用户确认后再建模。可导入自己的 GLB、选择 Tripo，或使用完全本地的粗模。生成的 `Head.blend` 包含可调形态键、口腔、牙齿、舌头、打包纹理以及正交相机。

[快速自测](#快速自测) · [Sam 复现参数](examples/sam/README.md) · [标点及修形](references/fitting.md) · [可选 Tripo](references/tripo.md) · [English](#english)

## 安装

以 Codex 的默认用户技能目录为例。已有自定义 `CODEX_HOME` 时将下方目录换成其 `skills` 子目录。其他 Agent 可直接把仓库根目录放到各自的技能路径下。

```sh
git clone https://github.com/CharlieDreemur/image-to-blender-head.git "$HOME/.codex/skills/image-to-blender-head"
cd "$HOME/.codex/skills/image-to-blender-head"
python -m pip install -r requirements.txt
```

准备 Python 3.10+ 和 Blender。实测 Python 3.13、Pillow 12.2、Blender 5.2.5。若系统 Python 限制安装，可先创建并激活虚拟环境。Blender 使用自带的 Python 和 NumPy。将 `blender` 加入 PATH，或在运行 Agent 的环境设置 `BLENDER` 指向可执行文件。例如 PowerShell 中可用 `$env:BLENDER = 'D:\Apps\Blender\blender.exe'`，Linux 或 macOS 可用 `export BLENDER=/path/to/blender`。

在新会话里附上照片并发送

> $image-to-blender-head 按这张图做三维头模。先给我看微笑、闭嘴和张口三张正面图，等我确认。用我附带的 GLB，保留原始纹理。最后交付可调表情的 .blend 和五张验收图。

也可以说「不用 Tripo，先做本地粗模」或「审核通过后先帮我准备 Tripo 方案」。如果没有参考图生成工具，可直接使用[提示词](references/prompt.md)在自己的生成工具中出图，再交给 Agent。已有表情图时跳过生成步骤。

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

高质量路线需要嘴唇自然合拢、唇部网格足够密且方向正确的扫描件。推荐与 [Sam 示例](examples/sam/README.md)一样使用带底色、法线和粗糙度数据的 GLB。对于数百万面的**单网格** Tripo 模型，可选装 Node.js 22+ 并在仓库执行 `npm ci --ignore-scripts`，再给 inspect 加 `--reduce 520000`。其余流程不依赖 Node.js。

本地粗模只估计单视图缺失的深度、后脑、发型与耳廓，适合预演。单张照片无法确定全部三维细节，生成图也会有身份漂移。标点由视觉 Agent 或操作者判断。这里的“视觉真值”指经审核的目标外观，不能用作实测解剖数据。头发和眼睛默认随原始扫描件保留，没有独立发丝模拟或眼球绑定。主要支持人类比例的正面肖像，其他风格需检查适配程度。

## 素材与隐私

任务放在仓库外，公开仓库只含实现、测试和示例参数。只使用有权处理的图像。生成步骤使用宿主图像工具，数据处理方式取决于该工具。除明确选择的 Tripo 操作外，配套 Python 脚本均可在本地运行。不要提交任务文件、API 密钥、照片或成品。GLB 路线的 Blender 文件会打包参考图及扫描纹理，分享前请检查内容。

## English

Install this folder as an agent skill using the commands above. Attach one portrait and ask **$image-to-blender-head** to prepare a white-background smile / closed / open sheet. Review all three images before continuing. The agent uses its own image tool, or accepts an existing sheet. For best results provide a textured, closed-mouth GLB. Tripo is optional and requires separate permission for transfer and billing. A local single-view approximation also works offline. The agent marks the eyes, nose, lips and chin in pixels, fits the scan and validates the saved model in Blender. Run `python tests/smoke.py --scan` for a self-contained offline check. The output has editable smile and jawOpen keys, a modeled oral cavity and five rendered views. Single-view depth, hidden surfaces and dental anatomy are estimates.

# Anyone3D

[English](README.md) · **简体中文**

**我搞定了数字人，从一张脸开始。**

我用 **GPT-6.3 Astra + Blender** 搭了一套流程，把一张人像变成带表情控制的 3D 头模。

**真实几何。可编辑的形态键。连续可调的表情。** 成品的表情调节和渲染都在 Blender 内完成。

[![Sam V2 在白底下旋转 360°，右侧同步显示五个表情的数值](media/sam-360.webp)](https://raw.githubusercontent.com/CharlieDreemur/Anyone3D/main/media/sam-360.mp4)

**Sam V2 · 360° 表情演示** · [MP4 · 5 秒 · 1728 × 972 · 48 fps](https://raw.githubusercontent.com/CharlieDreemur/Anyone3D/main/media/sam-360.mp4) · [Sam 制作记录（英文）](examples/sam/README.md) · [安装](#安装)

## 下载 Sam 演示工程

**[Blender 4.5 LTS 版 · 237 MB](https://github.com/CharlieDreemur/Anyone3D/releases/download/sam-showcase-v2/Sam_360_ThreeView_v2_LTS45.blend)** · **[Blender 5.2 LTS 版 · 233 MB](https://github.com/CharlieDreemur/Anyone3D/releases/download/sam-showcase-v2/Sam_360_ThreeView_v2.blend)** · [V2 版本说明和 SHA-256 校验值](https://github.com/CharlieDreemur/Anyone3D/releases/tag/sam-showcase-v2)

按你的 Blender 版本下载一份即可。两版都包含相同的 240 帧动画，无需安装 Skill 或另下贴图，已分别在 Blender 4.5.13 和 5.2.5 中验证。

[![Sam V2 正面、33° 斜侧和正侧渲染，点击下载 Blender 4.5 LTS 工程](media/sam-v2-views.png)](https://github.com/CharlieDreemur/Anyone3D/releases/download/sam-showcase-v2/Sam_360_ThreeView_v2_LTS45.blend)

工程打开时停在第 **29** 帧，嘴巴自然闭合。回到第 **1** 帧按空格键即可从头播放。选中 `Sam | Face`，在 **修改器 → Sam | Expressions** 中调节微笑、张口、眨眼、皱眉和悲伤。

<details>
<summary>查看 Blender 内的表情控件</summary>

![Sam V2 第 1 帧，右侧是五个表情滑杆，下方是动画时间轴](media/sam-blender-preview.png)

</details>

## 从一张照片到 Blender 头模

![OpenAI 的 GPT Image 根据 Sam 原照生成三联图。审核后可选用 Tripo 从闭嘴图生成初模，再用 Blender 拟合五官、制作口腔和表情，输出五张验收图。](media/workflow-zh.webp)

1. **用 GPT Image 生成三联图。** Agent 把原照作为参考图，连同[指定提示词](references/prompt.md)一起交给 GPT Image，生成一张 3:1 的白底正面图。三个头部的大小、发型、视线和光照保持一致，只改变表情。接着，Agent 把 Sam 的 2172 × 724 像素三联图从左到右切成微笑、闭嘴、张口三张图，每张 724 × 724 像素，逐张展示给你。三张都确认后才进入下一步，换图需要重新审核。
2. **用闭嘴图确定初模。** 中间这张决定头模放松时的样子。[Tripo](references/tripo.md) 是可选项。如果你从一张照片开始，**为了获得更好的建模效果，我们强烈推荐使用 Tripo**。你也可以使用自己的 API 密钥选择 [Meshy](references/meshy.md)，自备 GLB，或先在本地生成粗模。上传和可能产生的费用需针对所选服务和图像另行确认。Sam 示例复用了已有的 Tripo GLB，图中的白模和带纹理的头模是同一个网格。
3. **在 Blender 中拟合五官、制作表情。** Agent 在参考图和初模上[标出眼睛、鼻尖、唇线和下巴](examples/sam/points.json)。Blender 对齐网格，沿唇缝分开上下唇，再建立牙齿、牙龈和舌头。每轮都用三张正面图核对表情，再看 35° 斜侧和 90° 正侧的轮廓，按差异继续修形。

Skill 生成的 `Head.blend` 在「物体数据属性 → 形态键」里提供两个滑杆。把 `smile` 和 `jawOpen` 分别设为 `0.4` 和 `0.2`，就能看到微微张嘴的笑容。[Sam 示例](examples/sam/README.md)重新打开该文件后，复测了两个滑杆的七种组合，均未检测到三角面翻转。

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

Agent 通过当前环境的图像工具调用 GPT Image。如果当前环境没有该工具，Agent 会给你 `prompt.txt`。把提示词和原照一起交给 GPT Image，再把生成的三联图交回切分和审核。

自备 GLB 时，建议选择带纹理、嘴唇自然合拢、唇部网格足够密的静态头模。按[拟合指南](references/fitting.md)检查方向与标点。对于面数很高的单网格扫描件，可选装 Node.js 22+，运行 `npm ci --ignore-scripts`，再给检查命令加上 `--reduce 520000`。没有 GLB 时，可以让 Agent 先在本地做粗模预演。

## 快速自测

在仓库根目录运行。无需私人素材、API 密钥、网络或 Node.js。用一个全新的目录存放模拟结果。

```sh
python tests/smoke.py --scan --keep ../head-demo
```

测试使用程序画出的几何头像，检查未批准任务被拦截、三格切割、本地头壳、带纹理 GLB 的导出与重新导入、表情拟合、口腔联动、五张渲染、三角形翻面与保存后重新打开。只有测试刚创建的合成样本会自动通过审核。打开 `../head-demo/test job/scanDemo/compare.html` 查看对照，或打开同目录的 `Head.blend` 试滑杆。去掉 `--keep ../head-demo` 可在临时目录运行。

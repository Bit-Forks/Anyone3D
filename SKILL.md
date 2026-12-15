---
name: image-to-blender-head
description: "Turn a face image into a reviewable smile, closed-mouth and open-mouth sheet, then build an editable Blender head with shape keys. Use for portrait-to-3D, Blender facial expression rigs, Sam-style Tripo head fitting, 人脸转三维头模、表情三联图、带口腔的 Blender 头模。"
---

# Image to Blender Head

用用户提供的单人脸图做可编辑的三维头模。每个角色单独建任务目录。以下命令从技能安装目录运行，`JOB` 代表项目工作区内的绝对路径。用实际路径替换命令中的大写参数，路径带空格时加引号。对话使用用户的语言。

## 先出图，等审核

用户已提供合格的三联图或三张独立表情图时，完成 init 后跳过生成，直接进入步骤 2。若只有三张独立图，用闭嘴图作 init 的输入。恢复待审核任务时重新展示当前版本，并用 `python scripts/sheet.py revision JOB` 取回摘要。

1. 看原图，确认目标人物。运行 `python scripts/sheet.py init JOB --image INPUT`。缺 Pillow 时按 [启动说明](README.md) 准备环境。读取生成的 `JOB/prompt.txt`，将 `JOB/input.png` 作为参考附件交给当前环境的图像生成或编辑工具，输出到 `JOB/candidate.png`。保持同一身份、正面、等大、纯白底，顺序固定为微笑、自然闭嘴、张口。没有可用图像工具时，交付提示词，请用户提供生成图，也可直接接收已有三联图。严禁把原图复制三次充当三个表情。
2. 运行 `python scripts/sheet.py split JOB --sheet JOB/candidate.png`。检查每格发顶、耳朵、下巴、唇形与眼位，排除侧面、换脸、串格和文字。边界偏移可加 `--cuts X1 X2`。已有三张独立图时改用 `split JOB --smile A --closed B --open C`。若候选质量有问题，先修正并重新切分。
3. 在聊天中展示三张独立图、链接 `JOB/review.html`，说明推荐闭嘴图作为初模，询问是否通过及默认图。**停在这里等用户审核**。重做任一格后要重新展示。仅在用户明确认可当前三张图之后，使用本次 split 返回的摘要运行 `python scripts/sheet.py approve JOB --default closed --revision SHA256`。按用户决定选择 closed、smile 或 open。恢复之前的任务先运行 `python scripts/sheet.py verify JOB`。

## 审核后选择起点

- 优先使用用户已有的静态带纹理头部 GLB。运行 `python scripts/run.py inspect JOB --mesh MODEL.glb`。对数百万面的原始 Tripo 扫描件，可在技能目录执行 `npm ci --ignore-scripts` 后给 inspect 添加 `--reduce 520000`。
- 用户希望用 Tripo 时，按 [Tripo 步骤](references/tripo.md) 先离线 plan。单独取得用户对发送所选人脸和可能计费的明确同意，才可上传。只交付选中的单张 PNG。收到初模后再 inspect。自动唇缝要求初模双唇相接。若选了张口图，先说明初模需要在 Blender 中闭合唇缘或另选闭嘴初模。
- 没有 GLB 且不使用 Tripo 时，走本地粗模。跳过 inspect，在 build 添加 `--local`。说明颅深、耳廓、背面和头发是估算，适合快速预演。

## 拟合、复测与交付

1. 阅读 [标点与修形](references/fitting.md)。由你看图测量，写入 `JOB/points.json`。有扫描件时同时标注 `JOB/scan.png`。按各自原始分辨率取点，不得移用 Sam 的坐标。运行 `python scripts/marks.py JOB` 并核对标点。
2. 运行 `python scripts/run.py build JOB --version v01 --size 512 --samples 4`，检查 `JOB/v01/compare.html`、五张 PNG 和 `metrics.json`。比较侧脸、发际线、眼鼻、唇缝和口腔。根据偏差增补对应点或调整参数，用新版本号重建。发现翻面、穿模或明显身份漂移时先修复。
3. 用选定参数和新版本号输出最终稿，例如 `python scripts/run.py build JOB --version final --size 1024 --samples 24`。本地粗模每次构建都加 `--local`。再次运行 `python scripts/run.py verify JOB --version final`。交付打包纹理的 `Head.blend`、三表情、斜侧与侧面图、对照页和验收记录。说明模型的数据属性 → 形态键中两个滑杆归零为闭嘴，`smile` 微笑、`jawOpen` 张口，建议两项之和不超过 1。

保留原始素材、每版参数和审核状态。不得将用户素材或密钥加入仓库。另见 [Sam 例子](examples/sam/README.md)。

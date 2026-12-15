# Sam · 带纹理的 GLB 路线

本例记录怎样将已有的三张正面图和一个 Tripo 网格交给同一套技能。目录只提供 [标定参数](points.json)。没有原始素材时，运行 `python tests/smoke.py --scan --keep ../demo` 可用合成样本验证整条本地流程。换人时请重新标点。

## 参考图与批准

本地原始样本的 01、02、03 均为 724 × 724，依次是微笑、自然闭嘴和张口。另有一张正面、斜侧、侧面图，只用于检查侧面。不可将三视图切作三种表情。以下命令从仓库根目录执行，用自己的文件路径替换输入。

```sh
python scripts/sheet.py init JOB --image 02.png
python scripts/sheet.py split JOB --smile 01.png --closed 02.png --open 03.png
```

向用户展示审核页和三张 PNG，等用户确认。若用户接受当前版本并选择闭嘴图，将输出的版本摘要代入下一条命令。

```sh
python scripts/sheet.py approve JOB --default closed --revision SHA256
python scripts/sheet.py verify JOB
```

## 原有高模与标点

原始网格是正面朝前的静态单网格 GLB，约 480 万个三角形，包含底色、粗糙度与金属度、法线贴图。原件不改动。先用可选的简化步骤保留眼唇区密度，再用 Blender 导入。

```sh
npm ci --ignore-scripts
python scripts/run.py inspect JOB --mesh sam_face.glb --reduce 520000
python scripts/marks.py JOB --points examples/sam/points.json
```

打开 landmarks.html。仅在图片尺寸、朝向、唇线和构图匹配样本时使用此参数。用自己的素材时将文件复制为 `JOB/points.json`，改完后去掉下方命令的 `--points` 选项和路径。本例用 63 mm 估计瞳距。颈根裁掉 14 mm 去掉扫描残片，其他模型先从 0 开始。参考色混合为 0.65。

```sh
python scripts/run.py build JOB --points examples/sam/points.json --version v01 --size 800 --samples 12
python scripts/run.py verify JOB --version v01
```

旧样本离线回归记录如下。Blender 5.2.5 导入简化网格后按三张参考图标定，控制点平面拟合 RMS 从 1.748 mm 降到 0.085 mm。拆分 178 点唇缝，制作 28 颗牙冠和随下颌运动的舌头，张口中央约 18.77 mm。主网格最终 256,596 个顶点、518,543 个三角形。重新打开后 6 张图像已打包，7 档形态检查均无翻面。数据仅用于说明这一组输入，其他人物的形态、采样和误差都会不同。

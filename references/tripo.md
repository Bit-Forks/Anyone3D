# 可选的 Tripo 初始头模

已有对应人物的本地 GLB 时直接使用本地模型。Tripo 只负责提供初始几何与材质，后续仍需在 Blender 校正轮廓、处理唇缝并制作表情。

## 确认上传内容

先完成三张图审核，确认默认表情。通常选择正面自然闭嘴，尽量让上下唇边界清晰，并保留发顶和下巴。以下命令从技能根目录执行，用实际任务目录替换 `JOB`。

```sh
python scripts/tripo.py plan JOB
```

此命令只读本地文件。向用户展示所选单张图，说明会将该张人脸图交给 Tripo 处理并可能产生费用，按用户所用产品查看[当前 API 价格](https://developers.tripo3d.ai/en/pricing)或网页结算提示。审核图片与同意上传是两个决定。只有用户明确同意该图的第三方传输及可能费用后，才选用下面一种方式。未经同意，保持离线，使用已有 GLB 或本地粗模。

## 网页方式

在 [Tripo Studio](https://studio.tripo3d.ai/) 的单图转模型功能选择 `plan` 指明的 `JOB/references/` 下的 PNG。只发送这张图，不附带原照片、三联图或其他表情。保留纹理和 PBR，尽可能让模型朝向与原图一致。导出内嵌贴图的二进制 glTF，保存为 `JOB/initial.glb`。若已有同名文件，先确认其来源并保留现有成果。

## API 方式

在本机通过私有环境配置 `TRIPO_API_KEY`，不要把密钥写入仓库、粘贴到聊天、作为命令行参数或打印到日志。以 `plan` 输出的完整 64 位 SHA-256 替换 `IMAGE_SHA256`。摘要用于防止上传错误文件，不能代替用户授权。

```sh
python scripts/tripo.py submit JOB --consent-upload-and-charge IMAGE_SHA256
python scripts/tripo.py fetch JOB --timeout 900
```

脚本调用 Tripo V3 的[文件上传](https://developers.tripo3d.ai/en/docs/files)与[图生模型](https://developers.tripo3d.ai/en/docs/generation-image-to-model/standard)接口。默认使用 H 系列 `v3.1-20260211`，要求贴图、PBR、参考图朝向和原始颜色，关闭自动改图。上传上限为 20 MB。若文件过大，先另做较小版本并重新审核。

## 中断与恢复

- 每个任务目录仅允许一次提交尝试。保留 `JOB/tripo.json`。它记录默认图摘要、阶段和任务编号，不保存上传令牌、密钥或带签名的下载地址。
- `fetch` 只用 GET [查询原任务](https://developers.tripo3d.ai/en/docs/task-query)和下载。轮询超时或下载中断时，重跑 `fetch`。下载链接可能过期，及时备份结果。
- 若提交回复丢失，阶段为 `submitting` 且没有任务编号，先在 Tripo 任务历史核实对应的图与任务，再运行 `python scripts/tripo.py fetch JOB --task-id TASK_ID`。无法核实时停下，不要再次提交。
- 若阶段为 `uploading`，表示尚未调用生成接口。若任务失败、过期或被取消，不要删除记录自动重试。先说明原因并确认用户是否愿意另开一次任务。
- 下载仅允许 HTTPS 与受支持的存储域名，不跟随重定向。脚本会验证 GLB 封装、内嵌资源和 1 GiB 本地大小上限，校验通过后才创建 `initial.glb`，不会覆盖同名文件。若下载主机或格式不受支持，可从同一任务手动导出 GLB。

离线测试运行 `python tests/test_tripo.py -v`。测试用内存响应模拟上传、创建、轮询和下载，不会触发付费请求。

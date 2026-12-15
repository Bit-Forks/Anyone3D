# Anyone3D

**English** · [简体中文](README.zh-CN.md)

**I solved digital humans, one face at a time.**

I built a pipeline with **GPT-6.3 Astra + Blender** to turn a single portrait into a 3D head with an editable facial rig.

**Real geometry. Editable shape keys. Continuous facial expressions.** Once the head is built, you can pose and render it entirely inside Blender.

[![Sam’s 3D head turning through 360° in Blender, smiling and opening his mouth against a white background](media/sam-360.webp)](https://raw.githubusercontent.com/CharlieDreemur/Anyone3D/main/media/sam-360.mp4)

**Sam · 360° expression demo** · [Original MP4 · 5 s · 1728 × 972 · 48 fps](https://raw.githubusercontent.com/CharlieDreemur/Anyone3D/main/media/sam-360.mp4) · [Sam’s build notes and settings (中文)](examples/sam/README.md)

Sam’s demo includes extra custom expressions. The public skill builds a closed-mouth base with two sliders, `smile` and `jawOpen`. In Blender, open **Object Data Properties → Shape Keys** and set them to `0.4` and `0.2` for a slightly open smile.

## Install

These commands use the default Codex skills folder. If you set `CODEX_HOME`, install under its `skills` directory. For other agents that support [SKILL.md](SKILL.md), place the repository in their skills directory.

```sh
git clone https://github.com/CharlieDreemur/Anyone3D.git "$HOME/.codex/skills/anyone3d"
cd "$HOME/.codex/skills/anyone3d"
python -m pip install -r requirements.txt
```

Use Python 3.10+ and Blender. Tested with Python 3.13, Pillow 12.2 and Blender 5.2.5. If your system restricts Python packages, activate a virtual environment first. Blender uses its bundled Python and NumPy.

Put `blender` on your `PATH` or set `BLENDER` to the executable in the agent’s environment. In PowerShell use `$env:BLENDER = 'D:\Apps\Blender\blender.exe'`. On Linux or macOS use `export BLENDER=/path/to/blender`.

## Start with a portrait

Attach a portrait in a new session and send this prompt.

```text
$anyone3d Turn this portrait into a Blender head. Show me three front views on white
with a smile, a closed mouth and an open mouth. Wait for my approval. Use the
closed-mouth view as the default and help me choose a starting mesh. Deliver an
editable .blend and five review renders.
```

Your agent’s image tool prepares the sheet. You can also use the [reference prompt](references/prompt.md) with your own generator or supply an existing sheet for splitting and review. The skill has no dependency on a specific GPT version.

After review, choose a starting mesh.

- **Your own GLB** follows the Sam workflow. Supply a static, textured head with relaxed, closed lips and enough mesh density around the mouth.
- **[Tripo](references/tripo.md)** can generate a starting mesh from the approved closed-mouth image. Uploading the image and incurring charges require separate approval.
- **Local approximation** uses `--local` to estimate head volume from the image for an offline expression preview.

## Try it offline

Run from the repository root with a fresh output directory. No personal images, API keys, network connection or Node.js are needed.

```sh
python tests/smoke.py --scan --keep ../head-demo
```

The test draws a synthetic portrait, checks that unapproved jobs stop, splits the sheet and builds a local head. It then exports and reimports a textured GLB, fits expressions, checks the mouth geometry and triangle orientation, renders five views and reopens the saved file. Only the synthetic sample gets automatic approval.

Open `../head-demo/test job/scanDemo/compare.html` to compare the results or try the sliders in `Head.blend` in the same directory. Omit `--keep ../head-demo` for a temporary run.

## How it works

| Stage | What happens | Output |
| --- | --- | --- |
| References | The agent generates a sheet. The scripts correct EXIF orientation and split it into three images. | `prompt.txt`, `sheet.png`, `references/*.png` |
| Approval | You review likeness, expressions and the default image. The agent records your decision. | `review.html`, `approval.json` |
| Starting mesh | Import a static GLB, use an approved Tripo result or estimate the head locally. | `scan.png` and `scan.blend` for a GLB |
| Fitting | The agent marks image landmarks, aligns the eyes and adjusts the silhouette, nose, lips and chin. | `points.json`, `landmarks.html` |
| Expressions | Blender splits the lip seam along mesh edges and moves the mouth lining, teeth, gums and tongue with the jaw. | Closed-mouth base, `smile`, `jawOpen` |
| Review | Compare three front views and two side angles at 35° and 90°. Refine the fit and save a new version. | `Head.blend`, `compare.html`, `metrics.json`, `reopened.json` |

For best results use a GLB with base color, normal and roughness maps. Check orientation and lip landmarks with the [fitting guide](references/fitting.md). To simplify a **single-mesh** Tripo scan with millions of triangles, install Node.js 22+, run `npm ci --ignore-scripts` in the repository and add `--reduce 520000` to the inspection command. All other steps work without Node.js.

## What to expect

Each slider runs from `0` to `1`. Keep their sum at or below `1` when blending. The skill works best on front-facing portraits with human proportions. The scan retains its original hair and eyes, with no separate strand simulation or eye rig.

One photo leaves depth, the back of the head, ears and hidden hair uncertain. Generated expressions can drift in likeness, and landmark placement depends on the agent or artist. “Ground truth” here means the appearance you approved. Hidden surfaces and dental anatomy are estimates.

## Privacy and license

Keep jobs outside the repository. Use images you have permission to process and keep photos, models, API keys and job files out of commits. Your image tool handles reference generation under its own data policy. The Python scripts can run locally except for optional Tripo requests. The GLB workflow packs reference images and scan textures into `Head.blend`. Check the file before sharing it.

The code and documentation use the [MIT License](LICENSE). The Sam video and its WebP preview are for demonstration only and are excluded from the MIT license. The repository includes Sam’s example settings. Source portraits and character models are omitted.

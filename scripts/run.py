"""Run an approved job using the installed Blender, without modifying its preferences."""
import argparse
from html import escape
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import sheet

HERE = Path(__file__).absolute().parent


def find_blender():
    exe = os.environ.get('BLENDER') or shutil.which('blender')
    if not exe and os.name == 'nt':
        folder = Path(os.environ.get('ProgramFiles', 'C:/Program Files'))/'Blender Foundation'
        exe = next(iter(sorted(folder.glob('Blender */blender.exe'), reverse=True)), None)
    if not exe and sys.platform == 'darwin':
        exe = '/Applications/Blender.app/Contents/MacOS/Blender'
    if not exe or not shutil.which(str(exe)):
        raise ValueError('Point BLENDER to the installed Blender executable or put blender on PATH.')
    return str(exe)


def compare(out):
    metrics = json.loads((out/'metrics.json').read_bytes())
    mode = '本地粗模 · 侧后方为估算' if metrics['mode']=='approximate' else '扫描件拟合'
    rows = ''.join(f'<article><h2>{name}</h2><div><img alt="参考" src="../references/{key}.png">'
                   f'<img alt="渲染" src="{key}.png"></div></article>'
                   for key, name in [('smile','微笑'), ('closed','闭嘴'), ('open','张口')])
    info = escape(json.dumps(metrics, indent=2, ensure_ascii=False))
    (out/'compare.html').write_text(f"""<!doctype html>
<html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>头模验收</title><style>
body{{font:16px/1.5 system-ui;background:#eeeee9;color:#282a28;margin:auto;padding:3vw;max-width:1250px}}
h1,h2{{font-weight:560}}h2{{margin:2em 0 .5em}}div{{display:grid;grid-template-columns:1fr 1fr;gap:1vw}}
img{{background:white;width:100%;object-fit:contain}}pre{{overflow:auto}}
</style><h1>头模验收 / {mode}</h1>
<p>左边为参考图，右边为同一头模的 Blender 渲染。对照瞳距、鼻翼、唇缘、下巴和发际线。</p>
{rows}<h2>斜侧与侧面</h2><div><img src="turn.png" alt="35 度"><img src="profile.png" alt="90 度"></div>
<details><summary>拟合与几何检查</summary><pre>{info}</pre></details></html>""", encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('inspect','build','verify'))
    parser.add_argument('job', type=Path)
    parser.add_argument('--mesh', type=Path)
    parser.add_argument('--mesh-name')
    parser.add_argument('--yaw', type=float, default=0.)
    parser.add_argument('--reduce', type=int, metavar='TRIANGLES', help='Optional Node.js simplification for dense Tripo scans')
    parser.add_argument('--local', action='store_true', help='Build approximate geometry without a GLB')
    parser.add_argument('--points', type=Path)
    parser.add_argument('--version', default='v01')
    parser.add_argument('--size', type=int, default=768)
    parser.add_argument('--samples', type=int, default=8)
    args = parser.parse_args()
    job = args.job.absolute()
    try:
        sheet.require_approval(job)
        if not args.version.isalnum():
            parser.error('Use an alphanumeric version label')
        if args.action != 'inspect' and (args.mesh or args.reduce or args.yaw or args.mesh_name):
            parser.error('Specify the GLB and orientation during inspect')
        if args.local and args.action != 'build':
            parser.error('--local only applies to build')
        cmd = [find_blender(), '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
               '-P', str(HERE/'head.py'), '--', args.action, str(job), '--version', args.version]
        if args.action == 'inspect':
            source = (args.mesh or job/'initial.glb').absolute()
            if not source.is_file() or source.suffix.lower() != '.glb':
                parser.error('Provide a head GLB with --mesh or use build --local')
            with tempfile.TemporaryDirectory(dir=job) as tmp:
                if args.reduce:
                    copy = Path(tmp)/'simplified.glb'
                    subprocess.run(['node', str(HERE/'reduce.mjs'), str(source), str(copy), str(args.reduce)], check=True)
                    source = copy
                cmd += ['--mesh', str(source), '--yaw', str(args.yaw)]
                if args.mesh_name:
                    cmd += ['--mesh-name', args.mesh_name]
                subprocess.run(cmd, check=True)
            print(job/'scan.png')
            return
        if args.action == 'build':
            cmd += ['--size', str(args.size), '--samples', str(args.samples)]
            if args.local:
                cmd += ['--local']
            if args.points:
                cmd += ['--points', str(args.points.absolute())]
        subprocess.run(cmd, check=True)
        if args.action == 'build':
            compare(job/args.version)
            print(job/args.version/'compare.html')
            print(job/args.version/'Head.blend')
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()

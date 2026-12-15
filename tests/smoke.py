"""Disposable synthetic run. Never approves an existing job or calls a service."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw
ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import sheet
from run import find_blender


def call(script, *args, success=True):
    result = subprocess.run([sys.executable, str(ROOT/'scripts'/script), *map(str, args)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
    if (result.returncode == 0) != success:
        raise RuntimeError(result.stdout[-3500:])
    if not success and 'approval' not in result.stdout:
        raise RuntimeError('Expected rejection for missing approval')
    return result.stdout


def run(folder, scan):
    find_blender()
    path = folder/'fixture.png'
    strip = Image.new('RGB', (3*512, 512), 'white')
    points = {}
    for i, pose in enumerate(sheet.POSES):
        tile = Image.new('RGB', (512, 512), 'white')
        pen = ImageDraw.Draw(tile)
        pen.ellipse((120, 35, 392, 455), fill='#d6a485')
        pen.chord((120, 35, 392, 260), 180, 360, fill='#48362e')
        for x in (203, 309):
            pen.ellipse((x-8, 232, x+8, 248), fill='#262223')
        mouth = [[211, 357], [232, 361], [256, 362], [280, 361], [301, 357]]
        if pose == 'smile':
            mouth = [[203, 345], [229, 355], [256, 358], [283, 355], [309, 345]]
        data = {'eyes': [[203, 240], [309, 240]], 'nose': [256, 304], 'mouth': mouth, 'chin': [256, 455]}
        if pose == 'open':
            data['gap'] = [[256, 354], [256, 382]]
            pen.ellipse((217, 354, 295, 382), fill='#52242c')
        else:
            pen.line(list(map(tuple, mouth)), fill='#852f34', width=4)
        if pose == 'closed':
            tile.save(path)
        strip.paste(tile, (i*512, 0))
        points[pose] = data
    strip.save(folder/'test-sheet.png')
    job = folder/'test job'
    call('sheet.py', 'init', job, '--image', path)
    rev = call('sheet.py', 'split', job, '--sheet', folder/'test-sheet.png').split()[-1]
    assert call('sheet.py', 'revision', job).strip().endswith(rev)
    call('run.py', 'build', job, '--local', success=False)
    call('tripo.py', 'plan', job, success=False)
    # ONLY this synthetic test fixture is approved here.
    call('sheet.py', 'approve', job, '--default', 'closed', '--revision', rev)
    call('tripo.py', 'plan', job)
    (job/'points.json').write_text(json.dumps(points), encoding='utf-8')
    call('marks.py', job)
    call('run.py', 'build', job, '--version', 'demo', '--local', '--size', '256', '--samples', '2')
    call('run.py', 'verify', job, '--version', 'demo')
    out = job/'demo'
    for name in ('Head.blend', 'closed.png', 'smile.png', 'open.png', 'turn.png', 'profile.png', 'compare.html'):
        assert (out/name).stat().st_size > 256, name
    report = json.loads((out/'reopened.json').read_bytes())
    assert not any(report['flips_smile_jaw'].values())
    assert report['packed_images'] and len(report['oral_objects']) >= 5
    assert len({(out/(k+'.png')).read_bytes() for k in sheet.POSES}) == 3
    print('PASS • approval, offline plan, marks, mesh, 5 renders, packed file, drivers and reopen')
    print(json.dumps(report, indent=2))
    if scan:
        subprocess.run([find_blender(), '-b', '--factory-startup', '--disable-autoexec',
                        '--python-exit-code', '1', '-P', str(ROOT/'tests'/'synthetic_scan.py'), '--', str(job)], check=True)
        call('run.py', 'inspect', job)
        call('marks.py', job)
        call('run.py', 'build', job, '--version', 'scanDemo', '--size', '256', '--samples', '2')
        call('run.py', 'verify', job, '--version', 'scanDemo')
        scanned = json.loads((job/'scanDemo'/'reopened.json').read_bytes())
        assert scanned['packed_images'] >= 3
        assert not any(scanned['flips_smile_jaw'].values())
        print('PASS • textured GLB, calibrated landmarks, three UVs, shape keys and reopen')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--keep', type=Path, help='Write the synthetic demo in a NEW directory')
    parser.add_argument('--scan', action='store_true', help='Also test the textured GLB path offline')
    args = parser.parse_args()
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=False)
        run(args.keep.absolute(), args.scan)
        print(args.keep.absolute()/'test job'/'demo'/'compare.html')
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp), args.scan)

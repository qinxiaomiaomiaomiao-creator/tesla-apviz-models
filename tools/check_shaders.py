#!/usr/bin/env python3
"""Compile each catalog shader on a test cube, without any factory assets."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--godot', required=True, type=Path)
    parser.add_argument('repo', type=Path, default=Path('.'), nargs='?')
    args = parser.parse_args()
    godot = str(args.godot.resolve())
    total = 0
    for model in json.loads((args.repo/'apviz.json').read_text())['models']:
        root = args.repo / model['root']
        with tempfile.TemporaryDirectory() as scratch:
            work = Path(scratch)
            paths = []
            for src in sorted(root.rglob('*')):
                if src.suffix not in {'.tres', '.shader', '.stex'}:
                    continue
                rel = src.relative_to(root)
                dest = work / rel
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(src, dest)
                if src.suffix == '.shader':
                    paths.append('res://' + rel.with_suffix('').as_posix())
            (work/'materials.txt').write_text('\n'.join(paths) + '\n')
            (work/'project.godot').write_text('config_version=4\n[application]\nconfig/name="GLES2 checks"\n')
            shutil.copyfile(Path(__file__).with_suffix('.gd'), work/'check.gd')
            cmd = [godot, '--path', scratch, '--video-driver', 'GLES2', '--audio-driver',
                   'Dummy', '--no-window', '--resolution', '256x256', '-s', 'check.gd']
            proc = subprocess.run(cmd, cwd=scratch, env=dict(os.environ, LANG='en_US.UTF-8'),
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
            log = proc.stdout
            draws = [s[5:] for s in log.splitlines() if s.startswith('DRAW ')]
            if (not paths or proc.returncode or 'ERROR:' in log or 'Godot Engine v3.2.2.' not in log
                    or 'OpenGL ES 2.0 Renderer:' not in log or draws != paths
                    or f'SHADERS_OK {len(paths)}' not in log):
                raise SystemExit(f"{model['id']} GLES2 failed\n{log}")
            total += len(draws)
            print(model['id'], len(draws), 'materials rendered')
    if not total:
        raise SystemExit('No materials found')
    print(f'GLES2 OK: {total} shaders')


if __name__ == '__main__':
    main()

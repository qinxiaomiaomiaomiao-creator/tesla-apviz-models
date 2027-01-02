#!/usr/bin/env python3
"""Make two disposable Mission S shader comparisons outside the catalog."""
import argparse
from pathlib import Path
import shutil

SIMPLE = """shader_type spatial;
render_mode unshaded, cull_disabled;
uniform float night_mix : hint_range(0.0, 1.0) = 0.0;
void fragment() {
    float light = 0.55 + 0.45 * abs(normalize(NORMAL).z);
    ALBEDO = COLOR.rgb * light * COLOR.a * mix(1.0, 0.65, night_mix);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    out, repo = args.output.resolve(), args.repo.resolve()
    if out.exists() or out == repo or repo in out.parents:
        parser.error('Choose a new directory outside the repository')
    source = repo/'models/missionshq4/resources'
    shader = Path('Ego/MissionS/MS_Body.shader')
    code = (source/shader).read_text()
    if code.count('cull_disabled') != 1:
        parser.error('Expected the double-sided Mission S paint shader')
    for suffix, content in [('simple', SIMPLE), ('cull', code.replace('cull_disabled', 'cull_back'))]:
        target = out / ('missionshq4-' + suffix) / 'resources'
        shutil.copytree(source, target)
        (target/shader).write_text(content)
        print(target)


if __name__ == '__main__':
    main()

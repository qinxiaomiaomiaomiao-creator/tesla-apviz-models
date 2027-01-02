#!/usr/bin/env python3
"""Prepare or validate a local, manual 60-second parked renderer comparison.

No vehicle access. Static geometry is recalculated on each invocation. Missing
measurements remain null. See docs/capabilities.md for the recording protocol.
"""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

if __package__:
    from . import audit
else:
    import audit

MISSION = 'missionshq4'
VARIANTS = {MISSION + '-simple': 'simple / cull_disabled', MISSION + '-cull': 'paint / cull_back'}
SESSION = ('firmware', 'renderer', 'view', 'base_sha256')
FIELDS = ('gear', 'seconds', 'mean_fps', 'first_frame_ms', 'errors', 'log', 'photo')
METRICS = ('drawn_triangles', 'visible_instances', 'texture_bytes')


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def reference(repo, item, stats=None):
    """Identify exact overlay contents, independent of preview-only revisions."""
    root = repo / 'models' / item['id'] / 'resources'
    digest = hashlib.sha256()
    files = sorted(p for p in root.rglob('*') if p.is_file())
    for p in files:
        digest.update(p.relative_to(root).as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(p.read_bytes()).digest())
    if stats is None:  # Optional archived F1. Some .stex files contain PNG data.
        meshes = {p.relative_to(root).as_posix(): audit.mesh(p.read_bytes())
                  for p in files if p.suffix == '.mesh'}
        scenes = {p.relative_to(root).as_posix(): p.read_text(encoding='utf-8')
                  for p in files if p.suffix == '.tscn'}
        stats = audit.scene_counts(scenes, meshes)
        stats['stored_triangles'] = sum(m['triangles'] for m in meshes.values())
    return dict(version=item['version'], source_sha256=digest.hexdigest(),
                static={k: stats.get(k) for k in (*METRICS, 'stored_triangles', 'wheel_triangles')})


def plan(repo, f1_repo=None):
    probes = {'factory': dict(version=None, source_sha256=None, static=None)}
    models = audit.audit(repo, baseline=True)['models']
    for item in load(repo / 'apviz.json')['models']:
        ident = item['id']
        probes[ident] = reference(repo, item, models[ident])
    if f1_repo:
        audit.check_paths(f1_repo)
        for item in load(f1_repo / 'apviz.json')['models']:
            if item['id'] in ('rb22', 'sf26'):
                probes[item['id']] = reference(f1_repo, item)
        audit.check({'rb22', 'sf26'} & probes.keys(), 'no RB22 or SF-26 in --f1-repo')
    probes[MISSION]['variant'] = 'paint / cull_disabled'
    for ident, label in VARIANTS.items():
        probes[ident] = dict(probes[MISSION], variant=label)
    for probe in probes.values():
        probe['run'] = dict.fromkeys(FIELDS)
    return dict(session=dict.fromkeys(SESSION), probes=probes, budget_guidance={})


def text(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def validate_run(ident, run):
    audit.check(set(run) == set(FIELDS), f'{ident}: invalid run fields')
    if all(v is None for v in run.values()):
        return False
    audit.check(run['gear'] == 'P' and number(run['seconds']) and run['seconds'] >= 60,
                f'{ident}: requires at least 60 seconds in P')
    audit.check(text(run['log']) and (run['photo'] is None or text(run['photo'])),
                f'{ident}: give a local log reference and optionally a photo')
    errors = run['errors']
    audit.check(isinstance(errors, list) and all(text(e) for e in errors),
                f'{ident}: errors must be a list of messages')
    for key in ('mean_fps', 'first_frame_ms'):
        audit.check((run[key] is None and errors) or number(run[key]), f'{ident}: invalid {key}')
    return True


def record(report, records):
    session = records['session']
    audit.check(set(session) == set(SESSION), 'invalid session fields')
    sha = session['base_sha256']
    audit.check(sha is None or (text(sha) and re.fullmatch('[0-9a-fA-F]{64}', sha)), 'invalid base_sha256')
    report['session'] = session
    report['budget_guidance'] = records['budget_guidance']
    for ident, row in records['probes'].items():
        if not validate_run(ident, row['run']):
            continue
        audit.check(all(text(session[k]) for k in ('firmware', 'renderer', 'view')),
                    'record firmware, renderer and view for this session')
        probe = report['probes'][ident]
        audit.check(all(row.get(k) == probe.get(k) for k in ('version', 'source_sha256', 'variant')),
                    f'{ident}: source or variant changed, start a separate recording')
        probe['run'] = row['run']


def compare(report):
    for ident, probe in report['probes'].items():
        if ident == 'factory':
            continue
        base = MISSION if ident in VARIANTS else 'factory'
        a, b = report['probes'][base]['run'], probe['run']
        delta = dict.fromkeys(('mean_fps', 'first_frame_ms'))
        if a['errors'] == [] and b['errors'] == []:
            delta = {k: round(b[k] - a[k], 3) for k in delta}
        probe['difference'] = dict(reference=base, **delta)


def proposal(report, budgets):
    """Only copy a human-selected limit supported by a successful stock and model pair."""
    guidance = report['budget_guidance']
    audit.check(isinstance(guidance, dict) and guidance, 'explicit budget_guidance required')
    for key, decision in guidance.items():
        name, limit = decision['probe'], decision['limit']
        audit.check(key in METRICS and text(decision['reason']), 'specify a render metric and reason')
        audit.check(name in report['probes'] and name != 'factory' and name not in VARIANTS,
                    'select a measured full model')
        for ident in ('factory', name):
            run = report['probes'][ident]['run']
            audit.check(validate_run(ident, run) and run['errors'] == [] and run['mean_fps'] > 0,
                        f'{ident}: successful run required')
        bound = report['probes'][name]['static'][key]
        audit.check(bound and type(limit) is int and 0 < limit <= bound, f'{key}: exceeds tested workload')
        budgets['limits'][key] = limit
    return budgets


def save(path, data, repo):
    body = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if path is None:
        print(body, end='')
    else:
        audit.check(repo.resolve() not in path.resolve().parents, 'choose an output outside the live repo')
        with path.open('x', encoding='utf-8') as out:
            out.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', type=Path, default=Path('.'), nargs='?')
    parser.add_argument('--f1-repo', type=Path, help='optional local checkout with RB22 or SF-26')
    parser.add_argument('--records', type=Path, help='filled capabilities JSON')
    parser.add_argument('--output', type=Path, help='new file outside the repository (default stdout)')
    parser.add_argument('--propose-budgets', type=Path, help='new file for explicitly guided limits only')
    args = parser.parse_args()
    try:
        report = plan(args.repo, args.f1_repo)
        if args.records:
            record(report, load(args.records))
        compare(report)
        if args.propose_budgets:
            budgets = proposal(report, load(args.repo / 'budgets.json'))
            save(args.propose_budgets, budgets, args.repo)
        save(args.output, report, args.repo)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, OverflowError) as e:
        parser.error(str(e))


if __name__ == '__main__':
    main()

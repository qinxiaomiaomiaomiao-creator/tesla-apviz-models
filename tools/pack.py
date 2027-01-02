#!/usr/bin/env python3
"""Fills in and checks the apviz.json of a model repository.

  pack.py REPO           reads REPO/apviz.json, writes sizes and SHA-256 of all files and pictures into it,
                         and which of the car's own files the model uses ("needs")
  pack.py --check REPO   changes nothing, fails if it is not up to date

You write name, version, texts and "requires"; "root" is the folder whose content has the paths of
ap_visualization.zip, "pictures" the folder with spin_*.jpg and shot_*.jpg, "shot_titles" their captions.
"""
import hashlib, json, os, re, sys, zlib

TITLES = {'shot_lights': '大灯', 'shot_brake': '刹车', 'shot_turn': '转向', 'shot_reverse': '倒车', 'shot_doors': '车门', 'shot_flaps': '前后备箱'}


def entry(repo, path, name=None):
    data = open(os.path.join(repo, path), 'rb').read()
    return {'path': name or path, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def needs(root, files):
    """What scenes, materials and scripts of the model load that it does not bring itself."""
    have, out = set(files), set()
    for f in files:
        if f.endswith(('.import', '.stex')):
            continue
        for r in re.findall(rb'res://([\w./ -]+\.\w+)', open(os.path.join(root, f), 'rb').read()):
            r = r.decode()
            if r not in have and r + '.import' not in have:
                out.add(r)
    return sorted(out)


def fill(repo, m):
    for k in ('id', 'name', 'version', 'root'):
        if not m.get(k):
            sys.exit(f'"{k}" is missing')
    if not m.get('requires', {}).get('base_sha256'):
        sys.exit('"requires"."base_sha256" is missing: the SHA-256 of the car\'s own packages it was tested with')
    root = os.path.join(repo, m['root'])
    files = sorted(os.path.relpath(os.path.join(d, f), root) for d, _, fs in os.walk(root) for f in fs)
    bad = [f for f in files if not f.startswith(('Ego/', '.import/'))]
    if bad or not files:
        sys.exit(f'only files below Ego/ and .import/ are allowed: {bad or "there are none"}')
    m['files'] = [entry(repo, os.path.join(m['root'], f), f) for f in files]
    m['needs'] = needs(root, files)
    pics = m.get('pictures', 'preview')
    names = sorted(os.listdir(os.path.join(repo, pics))) if os.path.isdir(os.path.join(repo, pics)) else []
    titles = {**TITLES, **m.get('shot_titles', {})}
    m['preview'] = {
        'spin': [entry(repo, f'{pics}/{n}') for n in names if n.startswith('spin_') and n.endswith('.jpg')],
        'shots': [{'title': t, **entry(repo, f'{pics}/{k}.jpg')} for k, t in titles.items() if f'{k}.jpg' in names],
    }
    if 'tire.png' in names:  # the car in the tire pressure card, 600 x 500 with transparency
        m['preview']['tire'] = {light: entry(repo, f'{pics}/tire.png') for light in ('day', 'night')}
    shown = [f['path'] for f in m['preview']['spin'] + m['preview']['shots']]
    if 'tire' in m['preview']:
        shown.append(f'{pics}/tire.png')  # Day and night share a single physical file.
    m['download_size'] = sum(len(zlib.compress(open(os.path.join(repo, p), 'rb').read())) for p in shown + [os.path.join(m['root'], f) for f in files])


def main():
    args = sys.argv[1:]
    check = '--check' in args
    args = [a for a in args if a != '--check']
    if len(args) != 1:
        sys.exit(__doc__)
    path = os.path.join(args[0], 'apviz.json')
    old = open(path, encoding='utf-8').read()
    j = json.loads(old)
    j['format'] = 1
    for m in j['models']:
        fill(args[0], m)
    new = json.dumps(j, ensure_ascii=False, indent=1) + '\n'
    if check and new != old:
        sys.exit('apviz.json is not up to date, run pack.py without --check')
    if not check:
        open(path, 'w', encoding='utf-8').write(new)
    for m in j['models']:
        print(f"{m['name']} {m['version']}: {len(m['files'])} files, {sum(f['size'] for f in m['files']) / 1048576:.1f} MB, "
              f"{len(m['preview']['spin'])} + {len(m['preview']['shots'])} pictures")


main()

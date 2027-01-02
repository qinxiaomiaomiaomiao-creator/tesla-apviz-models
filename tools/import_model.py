#!/usr/bin/env python3
"""Puts a finished ap_visualization.zip into a model repository, as models/<id>/.

  import_model.py REPO ID PACKAGE.zip [--no-pictures]

BASE is the car's own ap_visualization.zip, GODOT its /usr/bin/godot (both environment variables).
Takes what differs from the car's own package, renders the preview pictures and brings apviz.json up to date. The entry for ID must be in apviz.json already: name, version, texts.
"""
import hashlib, json, os, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get('BASE')

args = [a for a in sys.argv[1:] if a != '--no-pictures']
if len(args) != 3 or not BASE:
    sys.exit(__doc__)
repo, name, package = args
manifest = os.path.join(repo, 'apviz.json')
entry = next((m for m in json.load(open(manifest, encoding='utf-8'))['models'] if m['id'] == name), None)
if not entry:
    sys.exit(f'write the entry "{name}" in {manifest} first')
home = f'models/{name}'
if entry.get('root') != f'{home}/resources' or entry.get('pictures') != f'{home}/preview':
    sys.exit(f'"root" has to be "{home}/resources", "pictures" "{home}/preview"')
base_sha = hashlib.sha256(open(BASE, 'rb').read()).hexdigest()
if base_sha not in entry['requires']['base_sha256']:
    sys.exit(f'"base_sha256" does not have {base_sha}')

base, new = zipfile.ZipFile(BASE), zipfile.ZipFile(package)
old = {i.filename: (i.CRC, i.file_size) for i in base.infolist()}
now = {i.filename: (i.CRC, i.file_size) for i in new.infolist()}
gone = [n for n in old if n not in now]
changed = sorted(n for n, v in now.items() if old.get(n) != v and not n.endswith('/'))
bad = [n for n in changed if not n.startswith(('Ego/', '.import/')) or '..' in n.split('/')]
if gone or bad or not changed:
    sys.exit(f'not possible: files missing {gone[:5]}, files outside Ego/ and .import/ {bad[:5]}, {len(changed)} changed')
if not any(n in old for n in changed):
    sys.exit('not possible: nothing of the car\'s own is replaced, so the model would never be shown')
root = os.path.join(repo, home, 'resources')
shutil.rmtree(root, ignore_errors=True)
for n in changed:
    p = os.path.join(root, n)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'wb').write(new.read(n))
print(f'{len(changed)} files, {sum(n in old for n in changed)} of them in place of the car\'s own')
if '--no-pictures' not in sys.argv:
    subprocess.run([os.path.join(HERE, 'render_preview.sh'), package, os.path.join(repo, home, 'preview')], check=True)
subprocess.run([sys.executable, os.path.join(HERE, 'pack.py'), repo], check=True)

#!/usr/bin/env bash
# ./tools/render_preview.sh <ap_visualization.zip> <out dir> [spin frames]
# Pictures of the Model 3 ego in that package: spin_00.jpg... all around it, and one per state in shots/.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ZIP=$(realpath "$1"); OUT=$2; N=${3:-36}
GODOT=${GODOT:?set it to the /usr/bin/godot of the car}
T=$(mktemp -d); XPID=
trap '[ -z "$XPID" ] || kill $XPID; rm -rf "$T"' EXIT
D=$((90 + RANDOM % 800))
Xvfb :$D -noreset -screen 0 1920x1200x24 >/dev/null 2>&1 & XPID=$!
export DISPLAY=:$D LIBGL_ALWAYS_SOFTWARE=1 HOME=$T
sleep 1
# The engine expects a window manager to have created these.
python3 - <<'PY'
import ctypes, os
x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p
d = ctypes.c_void_p(x.XOpenDisplay(None))
for a in ('_MOTIF_WM_HINTS _NET_ACTIVE_WINDOW _NET_CLIENT_LIST _NET_CURRENT_DESKTOP _NET_FRAME_EXTENTS _NET_SUPPORTED _NET_WM_BYPASS_COMPOSITOR '
          '_NET_WM_ICON _NET_WM_NAME _NET_WM_PID _NET_WM_STATE _NET_WM_STATE_ABOVE _NET_WM_STATE_DEMANDS_ATTENTION _NET_WM_STATE_FULLSCREEN '
          '_NET_WM_STATE_HIDDEN _NET_WM_STATE_MAXIMIZED_HORZ _NET_WM_STATE_MAXIMIZED_VERT _NET_WM_WINDOW_TYPE _NET_WM_WINDOW_TYPE_NORMAL '
          '_NET_WORKAREA UTF8_STRING WM_CHANGE_STATE WM_DELETE_WINDOW WM_PROTOCOLS WM_STATE XdndAware').split():
    x.XInternAtom(d, a.encode(), 0)
x.XSync(d, 0)
PY
SPIN=$(for i in $(seq 0 $((N - 1))); do printf 'spin_%02d:%s:,' "$i" "$((i * 360 / N + 35))"; done)
SHOTS="shot_lights:40:lights,shot_brake:215:brake,shot_turn:145:left,shot_reverse:200:reverse,shot_doors:35:doors,shot_flaps:215:hood+trunk"
timeout 400 "$GODOT" --main-pack "$ZIP" --video-driver GLES2 --audio-driver Dummy --resolution 1920x1200 \
    -s "$HERE/render_preview.gd" --out "$T" --jobs "$SPIN$SHOTS" > "$T/log" 2>&1 || { tail -20 "$T/log"; exit 1; }
grep RENDERED "$T/log"
mkdir -p "$OUT"
python3 - "$T" "$OUT" <<'PY'
import glob, os, sys
from PIL import Image
for f in sorted(glob.glob(sys.argv[1] + '/*.png')):
    im = Image.open(f).convert('RGB').resize((960, 600), Image.LANCZOS)
    im.save(os.path.join(sys.argv[2], os.path.basename(f)[:-3] + 'jpg'), quality=84, optimize=True)
PY
du -sh "$OUT"

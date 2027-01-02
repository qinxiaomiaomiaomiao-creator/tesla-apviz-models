"""Test actual UV2 sidecar coordinates against a desktop Godot 3.2.2 GLES2 framebuffer."""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from bake import bilinear


def verify(folder, godot):
    report = json.loads((folder / "stats.json").read_text())
    atlas = report["uv2"]
    with Image.open(folder / "AOMetalRough.png") as image:
        pixels = np.asarray(image.convert("RGBA"))
    if pixels.shape[:2] != (atlas["height"], atlas["width"]):
        raise ValueError("Unexpected texture dimensions")
    name = next(iter(atlas["meshes"]))
    with np.load(folder / atlas["meshes"][name]["chunks"][0]["file"], allow_pickle=False) as part:
        coords = part["uv2"]
    actual = bilinear(pixels, coords)
    eligible = (actual[:, 2] > 0.999) & (actual[:, 3] < 0.94)
    ramp = coords[:, 1] > 1.0 - atlas["reserved_rows"] / atlas["height"]
    positions = []
    for count, mask in (
        ((5, eligible & ~ramp), (2, eligible & ramp)) if atlas["reserved_rows"] else [(7, eligible)]
    ):
        ids = np.flatnonzero(mask)
        if len(ids) < count:
            raise ValueError("Not enough UV2 readback points")
        positions.extend(ids[np.linspace(0, len(ids) - 1, count, dtype=int)])
    fields = actual[positions][:, [0, 1, 3]]
    # Offset the fallback AO by about four levels. Reading vertex data alone
    # must not pass the texture probe; the last slot checks the opposite path.
    vertex = fields.copy()
    vertex[:, 2] += 0.017
    probes = np.column_stack([vertex, coords[positions]]).tolist() + [[0.27, 0.62, 0.83, 0.0, 0.0]]
    expected = np.rint(255 * np.vstack([fields, [0.27, 0.62, 0.83]])).astype(int)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        project = Path(tmp)
        for file in ("readback.gd", "uv2_example.shader"):
            shutil.copyfile(Path(__file__).with_name(file), project / file)
        shutil.copyfile(folder / "AOMetalRough.png", project / "AOMetalRough.png")
        (project / "samples.json").write_text(json.dumps(probes))
        (project / "project.godot").write_text(
            'config_version=4\n[application]\nconfig/name="UV2 readback"\n'
        )
        run = subprocess.run(
            [
                str(godot.resolve()),
                "--path",
                tmp,
                "--video-driver",
                "GLES2",
                "--audio-driver",
                "Dummy",
                "--no-window",
                "--resolution",
                "256x128",
                "-s",
                "readback.gd",
            ],
            env=dict(os.environ, LANG="en_US.UTF-8"),
            check=False,
            cwd=tmp,
            capture_output=True,
            text=True,
            timeout=60,
        )
    text = run.stdout + "\n" + run.stderr
    rows = re.findall(r"^FIELD (\d+) (\d+) (\d+) (\d+)", text, re.MULTILINE)
    if (
        run.returncode
        or "ERROR:" in text
        or "Godot Engine v3.2.2." not in text
        or "OpenGL ES 2.0 Renderer:" not in text
        or [int(r[0]) for r in rows] != list(range(len(probes)))
    ):
        raise RuntimeError(text)
    got = np.asarray(rows, dtype=int)[:, 1:]
    error = int(abs(got - expected).max())
    if error > 2:
        raise ValueError(f"Expected {expected.tolist()}, got {got.tolist()}")
    result = {
        "model": report["model"],
        "expected": expected.tolist(),
        "actual": got.tolist(),
        "max_channel_error_255": error,
    }
    (folder / "gles2-readback.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        report["model"],
        "GLES2 readback OK: 7 texture samples + 1 vertex fallback, max error",
        error,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", type=Path, required=True)
    parser.add_argument("outputs", nargs="+", type=Path)
    args = parser.parse_args()
    for target in args.outputs:
        verify(target.resolve(), args.godot)

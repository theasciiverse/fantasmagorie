#!/usr/bin/env python3
"""screenshots.py PROGRAM FOLDER [COLOURS] [NAME=FRAME ...]: stills as PNG at three sizes."""
import pathlib, subprocess, sys
import picture

SHOTS = {}
args = sys.argv[1:]
program, folder = args[0], pathlib.Path(args[1])
colours = args[2] if len(args) > 2 and "=" not in args[2] else "true"
for a in args[2:]:
    if "=" in a:
        k, v = a.split("="); SHOTS[k] = v
folder.mkdir(exist_ok=True, parents=True)
for name, what in SHOTS.items():
    for size in ("80x24", "100x30", "200x60"):
        text = subprocess.run([program, "--colours", colours, "--still", what, size],
                              capture_output=True, text=True, check=True).stdout
        picture.draw(picture.screen(text, *map(int, size.split("x")))).save(folder / f"{name}-{size}.png")

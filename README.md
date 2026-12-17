# One Image: A Friendly Robot Trying to Bake Bread

[![make.fun](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) [![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/muherilobak-web/robot-bake-bread-20261217/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) [![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/muherilobak-web/robot-bake-bread-20261217/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)


A tiny, earnest teal kitchen robot — chef hat askew, dusted in flour,
one sweat-drop of effort — proudly hoists a hilariously lopsided
sourdough overhead on a tilted board: one side ballooned huge, the
other deflated and drooping over the edge. A mixing bowl and a flour
sack keep it company on the counter. No text, one clear comic idea.

## How it works

`main.py` is pure Python standard library (no Pillow/numpy needed).
It rasterises the scene procedurally at 2048x2048 with hand-written
primitives (scanline polygon/ellipse fills, Catmull-Rom blobs, thick
bezier strokes, vertical gradients), box-downscales to 1024x1024 for
anti-aliasing, and writes the PNG itself (zlib + struct, IHDR/IDAT/IEND).

## Run

```sh
python3 main.py            # writes /output/entry.png
MAKEFUN_OUTPUT_DIR=. python3 main.py   # writes ./entry.png
```

Output: `entry.png`, exactly 1024x1024 pixels, well under 1 MiB,
mode 0644. Runtime is a few seconds on one CPU.

# One Image: Santa's Reindeer Caught Napping on the Job

A single wordless scene rendered by a program: Santa's plump reindeer fast
asleep on a pile of presents on a snowy rooftop on Christmas night, harness
half on and one strap slipped loose into the snow, the glossy red sleigh
waiting behind him under a crescent moon. Dream bubbles (a flying sleigh, a
sunny beach, a carrot), floating Z shapes, an alarm clock a breath before
midnight and an abandoned mug of hot cocoa tell the gag with no words.

## Run

```sh
python3 main.py
```

- Pure Python standard library only (`math`, `os`, `struct`, `zlib`) — no
  Pillow or any third-party package. The PNG encoder and the rasterizer
  (alpha-blended ellipses, polygons, thick beziers, gradients, soft shadows
  and specular highlights) are written by hand in `main.py`.
- Output is a deterministic 1200x900 RGB PNG written to the path in the
  `ENTRY_OUT` environment variable, defaulting to `/output/entry.png`.
  Parent directories are created as needed.
- No randomness state: stars, snow and fur texture come from a fixed
  deterministic hash, so every run produces the identical image.

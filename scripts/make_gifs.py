"""Puts the recorded pictures of ``make media`` together. Every picture is shown for as long as it
was on screen, so nothing looks faster than it is."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / ".cache" / "media", ROOT / "docs" / "media"
WIDTH = 960
SHORTEST = 0.08  # seconds; viewers show faster pictures more slowly
LIMIT = 5_000_000


def common_palette(pictures: list[Image.Image]) -> Image.Image:
    """One palette for all, so colours do not flicker. The pages are grey with a few thin lines in
    the colours that matter, so half of the palette is made from coloured points alone."""
    points = np.concatenate([np.asarray(picture).reshape(-1, 3) for picture in pictures])
    spread = points.max(axis=1).astype(int) - points.min(axis=1)
    coloured = points[spread > 40]
    halves = []
    for chosen in (points, coloured if len(coloured) else points):
        side = chosen[np.linspace(0, len(chosen) - 1, 250_000).astype(int)].reshape(500, 500, 3)
        colours = Image.fromarray(side).quantize(120, method=Image.Quantize.MEDIANCUT).getpalette()
        halves += (colours or [])[:360]
    palette = Image.new("P", (1, 1))
    palette.putpalette(halves + [0] * (768 - len(halves)))
    return palette


def build(folder: Path) -> Path:
    times = json.loads((folder / "times.json").read_text())
    files = sorted(folder.glob("*.png"))
    kept: list[tuple[Path, float]] = []
    for number, file in enumerate(files):
        # A picture that is replaced at once is left out, and its time goes to the next one.
        if number + 1 < len(files) and times[number + 1] - (kept[-1][1] if kept else 0) < SHORTEST:
            continue
        kept.append((file, times[number]))
    ends = [start for _, start in kept[1:]] + [times[-1]]
    start = times[0]
    marks = [round((end - start) * 100) for end in ends]  # a GIF counts in hundredths of a second
    durations = [
        max(2, after - before) * 10 for before, after in zip([0, *marks], marks, strict=False)
    ]

    pictures = []
    for file, _ in kept:
        with Image.open(file) as picture:
            height = round(picture.height * WIDTH / picture.width)
            pictures.append(
                picture.convert("RGB").resize((WIDTH, height), Image.Resampling.LANCZOS)
            )
    palette = common_palette([pictures[0], pictures[len(pictures) // 2], pictures[-1]])
    frames = [p.quantize(palette=palette, dither=Image.Dither.NONE) for p in pictures]
    target = OUT / f"{folder.name}.gif"
    frames[0].save(
        target, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True
    )
    print(f"{target.relative_to(ROOT)}: {len(frames)} pictures, {sum(durations) / 1000:.1f} s, "
          f"{target.stat().st_size / 1e6:.1f} MB")  # fmt: skip
    return target


def main() -> None:
    too_large = [t for f in sorted(RAW.iterdir()) if build(f).stat().st_size > LIMIT for t in [f]]
    for file in OUT.glob("*.png"):  # smaller without a visible difference
        with Image.open(file) as picture:
            picture.convert("RGB").quantize(256, dither=Image.Dither.NONE).save(file, optimize=True)
    if too_large:
        sys.exit("Too large for a page: " + ", ".join(folder.name for folder in too_large))


if __name__ == "__main__":
    main()

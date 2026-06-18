# /process — how it started

CodeQuest didn't begin as a game. It began as a dumb question: *"can you make
music with code?"* These are the experiments that led there, roughly in order.
Every one of them produces its output **from a short recipe, with zero
dependencies** — no samples, no image files, no libraries.

| File | What it makes | Run it |
|------|---------------|--------|
| `lofi.py` | A chill lo-fi loop, synthesized sample-by-sample | `python3 lofi.py out.wav` |
| `lofi_drop.py` | Same engine, but with a full intro → build → drop → outro structure | `python3 lofi_drop.py out.wav` |
| `chiptune.py` | An 8-bit NES-style track (pulse/triangle/noise channels + arpeggios) | `python3 chiptune.py out.wav` |
| `chiptune_boss.py` | A boss-fight theme: A harmonic minor, 170 BPM, driving bass | `python3 chiptune_boss.py out.wav` |
| `sprites.py` | A pixel-art hero drawn from a character grid, output as PNG (hand-written PNG encoder) | `python3 sprites.py` |
| `fractal.py` | A 1920×1080 Mandelbrot — proof that "1080p" is no problem when the detail is *computed* | `python3 fractal.py out.png` |
| `game-basic.html` | The first playable version: collect gems, dodge slimes | open in a browser |

Audio previews live in `audio/`. The fractal and sprite outputs (`mandelbrot.png`,
`hero.png`, `hero_walk.gif`) are committed so you can see the results without
running anything.

The Python scripts were the prototypes. The final game (`../index.html`) ports
the same ideas to the browser: sprites become character grids drawn on a
`<canvas>`, and the chiptune becomes a Web Audio synth filling an `AudioBuffer`
in real time.

The throughline: **store the recipe, not the result.** It only works when the
content is describable by rules (pixel art, chiptune, fractals) — which is
exactly why a tiny file can hold a whole game.

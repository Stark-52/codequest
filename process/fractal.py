#!/usr/bin/env python3
"""
fractal.py — une image 1920x1080 ULTRA-detaillee, generee depuis une formule.

Le but : prouver que "1080p" n'est pas un probleme. Ce qui compte, c'est si le
contenu est CALCULABLE. L'ensemble de Mandelbrot a un detail litteralement infini
(on peut zoomer sans fin) et tient pourtant dans une formule de 2 lignes :

        z(0) = 0 ; z(n+1) = z(n)^2 + c   ->  c appartient-il a l'ensemble ?

Aucune dependance : l'encodeur PNG (RGB) est ecrit a la main avec zlib.

Usage : python3 fractal.py [sortie.png]
"""

import math
import zlib
import struct
import sys

W, H = 1920, 1080            # vrai 1080p
MAX_IT = 256                 # profondeur d'iteration (= niveau de detail)

# Fenetre dans le plan complexe (vue classique de l'ensemble complet)
CX, CY = -0.75, 0.0
SPAN_X = 3.5
SPAN_Y = SPAN_X * H / W
X0, X1 = CX - SPAN_X / 2, CX + SPAN_X / 2
Y0, Y1 = CY - SPAN_Y / 2, CY + SPAN_Y / 2

LOG2 = math.log(2.0)


def color(mu):
    """Coloration douce : t in [0,1] -> palette polynomiale bleu/orange/blanc."""
    t = max(0.0, min(1.0, mu / MAX_IT))
    r = 9 * (1 - t) * t * t * t
    g = 15 * (1 - t) * (1 - t) * t * t
    b = 8.5 * (1 - t) * (1 - t) * (1 - t) * t
    return (int(255 * r), int(255 * g), int(255 * b))


def write_png_rgb(path, raw, w, h):
    """raw : scanlines deja prefixees du byte de filtre 0. Couleur type 2 (RGB)."""
    comp = zlib.compress(bytes(raw), 6)

    def chunk(typ, data):
        out = struct.pack(">I", len(data)) + typ + data
        return out + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", comp))
        f.write(chunk(b"IEND", b""))


print(f"Calcul de l'ensemble de Mandelbrot en {W}x{H} ({W*H:,} pixels)...")

raw = bytearray()
dx = (X1 - X0) / W
dy = (Y1 - Y0) / H

for py in range(H):
    raw.append(0)                          # byte de filtre de la scanline
    y0 = Y0 + dy * py
    for px in range(W):
        x0 = X0 + dx * px

        # Rejet rapide des points INTERIEURS connus (cardioide + bulbe periode-2)
        # -> evite d'iterer les pixels les plus couteux, gros gain de vitesse.
        q = (x0 - 0.25) ** 2 + y0 * y0
        if q * (q + (x0 - 0.25)) <= 0.25 * y0 * y0 or (x0 + 1) ** 2 + y0 * y0 <= 0.0625:
            raw += b"\x00\x00\x00"
            continue

        # Iteration z = z^2 + c (en flottants reels, sans objet complexe)
        zr = zi = 0.0
        it = 0
        zr2 = zi2 = 0.0
        while zr2 + zi2 <= 16.0 and it < MAX_IT:
            zi = 2 * zr * zi + y0
            zr = zr2 - zi2 + x0
            zr2 = zr * zr
            zi2 = zi * zi
            it += 1

        if it >= MAX_IT:
            raw += b"\x00\x00\x00"          # interieur = noir
        else:
            # comptage "lisse" pour des degrades sans bandes
            mod2 = zr2 + zi2
            nu = math.log(math.log(mod2) / 2 / LOG2) / LOG2
            r, g, b = color(it + 1 - nu)
            raw += bytes((r, g, b))

    if py % 120 == 0:
        print(f"  ligne {py}/{H}")

out_path = sys.argv[1] if len(sys.argv) > 1 else "mandelbrot.png"
write_png_rgb(out_path, raw, W, H)
print(f"OK -> {out_path}  ({W}x{H}, detail infini, depuis une formule de 2 lignes)")

#!/usr/bin/env python3
"""
sprites.py — un personnage pixel-art genere 100% en code (zero dependance).

Meme philosophie que la musique : on ne stocke pas une image, on stocke la
RECETTE. Ici, le sprite est une grille de caracteres ("..KhhK..") + une palette
qui associe chaque caractere a une couleur RGBA. Un perso 16x16 = ~256 octets de
texte. Parfait pour un jeu minimaliste qui ne pese rien.

Et comme c'est du code, on l'anime gratuitement : il suffit d'echanger les
lignes des jambes entre deux poses pour obtenir un cycle de marche.

L'encodeur PNG est ecrit a la main (module zlib du stdlib) -> aucune lib externe.

Usage : python3 sprites.py
Sort : hero.png (transparent) + frames _frames/f00.png, f01.png (pour le GIF)
"""

import zlib
import struct
import os
import sys

# ---------------------------------------------------------------------------
# Encodeur PNG minimal (RGBA 8 bits), 100% stdlib
# ---------------------------------------------------------------------------

def write_png(path, pixels, w, h):
    """pixels : liste de (r,g,b,a) en row-major (longueur w*h)."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)                       # type de filtre 0 (aucun) pour chaque ligne
        for x in range(w):
            raw.extend(pixels[y * w + x])
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, data):
        out = struct.pack(">I", len(data)) + typ + data
        crc = zlib.crc32(typ + data) & 0xFFFFFFFF
        return out + struct.pack(">I", crc)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")                              # signature PNG
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))  # 8 bits, RGBA
        f.write(chunk(b"IDAT", comp))
        f.write(chunk(b"IEND", b""))


# ---------------------------------------------------------------------------
# Palette : un caractere -> une couleur RGBA. '.' = transparent.
# ---------------------------------------------------------------------------

PALETTE = {
    '.': (0, 0, 0, 0),          # transparent
    'K': (35, 30, 45, 255),     # contour sombre
    'h': (150, 160, 185, 255),  # casque acier (clair)
    'H': (105, 115, 140, 255),  # casque acier (ombre)
    's': (240, 205, 165, 255),  # peau
    'e': (40, 40, 65, 255),     # yeux
    'c': (235, 195, 80, 255),   # col dore
    't': (70, 95, 180, 255),    # tunique bleue
    'T': (45, 65, 135, 255),    # tunique ombre
    'b': (120, 75, 40, 255),    # ceinture
    'B': (235, 195, 80, 255),   # boucle doree
    'p': (55, 70, 120, 255),    # jambes
    'o': (95, 60, 35, 255),     # bottes
}

# ---------------------------------------------------------------------------
# Le personnage. Chaque ligne est construite par "char * compte" : impossible
# de se tromper de largeur, chaque ligne fait exactement 16 colonnes.
# ---------------------------------------------------------------------------

HERO_BODY = [
    "." * 16,                                              # 0  vide
    "." * 5 + "K" * 6 + "." * 5,                           # 1  haut du casque
    "." * 3 + "K" + "h" * 6 + "H" * 2 + "K" + "." * 3,     # 2  casque (lumiere/ombre)
    "." * 3 + "K" + "h" * 2 + "s" * 4 + "h" * 2 + "K" + "." * 3,  # 3  front
    "." * 3 + "K" + "h" + "s" + "e" + "s" * 2 + "e" + "s" + "h" + "K" + "." * 3,  # 4  yeux
    "." * 3 + "K" + "h" + "s" * 6 + "h" + "K" + "." * 3,   # 5  joues
    "." * 4 + "K" + "s" * 6 + "K" + "." * 4,               # 6  menton
    "." * 5 + "K" + "s" * 4 + "K" + "." * 5,               # 7  cou
    "." * 2 + "K" + "s" + "c" * 8 + "s" + "K" + "." * 2,   # 8  epaules + col dore
    "." * 2 + "K" + "s" + "t" * 7 + "T" + "s" + "K" + "." * 2,  # 9  torse + bras
    "." * 2 + "K" + "s" * 2 + "t" * 5 + "T" + "s" * 2 + "K" + "." * 2,  # 10 torse + mains
    "." * 2 + "K" + "b" * 4 + "B" * 2 + "b" * 4 + "K" + "." * 2,        # 11 ceinture + boucle
]

# Pose 1 : jambes ecartees (appui)
LEGS_STANCE = [
    "." * 2 + "K" + "p" * 4 + "." * 2 + "p" * 4 + "K" + "." * 2,   # 12
    "." * 2 + "K" + "p" * 4 + "." * 2 + "p" * 4 + "K" + "." * 2,   # 13
    "." * 2 + "K" + "o" * 4 + "." * 2 + "o" * 4 + "K" + "." * 2,   # 14 bottes
    "." * 3 + "K" * 4 + "." * 2 + "K" * 4 + "." * 3,               # 15 semelles
]

# Pose 2 : jambes serrees (passage) -> alternee avec la pose 1 = marche
LEGS_PASS = [
    "." * 2 + "K" + "." + "p" * 8 + "." + "K" + "." * 2,           # 12
    "." * 2 + "K" + "." + "p" * 8 + "." + "K" + "." * 2,           # 13
    "." * 2 + "K" + "." + "o" * 8 + "." + "K" + "." * 2,           # 14 bottes
    "." * 3 + "K" * 8 + "." * 5,                                   # 15 semelles
]

HERO_STANCE = HERO_BODY + LEGS_STANCE
HERO_PASS = HERO_BODY + LEGS_PASS

# ---------------------------------------------------------------------------
# Rendu : grille -> pixels, avec agrandissement net (nearest neighbor)
# ---------------------------------------------------------------------------

def check_grid(grid):
    w = len(grid[0])
    for i, r in enumerate(grid):
        if len(r) != w:
            raise SystemExit(f"Ligne {i} : largeur {len(r)} != {w}  -> {r!r}")
    return w


def render(grid, scale, bg=(0, 0, 0, 0)):
    """Agrandit chaque pixel en bloc scale x scale. bg = couleur de fond."""
    h0 = len(grid)
    w0 = check_grid(grid)
    W, H = w0 * scale, h0 * scale
    px = [bg] * (W * H)
    for y in range(h0):
        for x in range(w0):
            col = PALETTE[grid[y][x]]
            if col[3] == 0:                  # transparent -> on laisse le fond
                continue
            for dy in range(scale):
                row = (y * scale + dy) * W + x * scale
                for dx in range(scale):
                    px[row + dx] = col
    return px, W, H


# ---------------------------------------------------------------------------
# Generation des fichiers
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    outdir = os.path.dirname(os.path.abspath(__file__))
    frames_dir = os.path.join(outdir, "_frames")
    os.makedirs(frames_dir, exist_ok=True)

    # 1) Le heros, fond transparent, bien gros (320x320) -> pret a poser dans un jeu
    px, W, H = render(HERO_STANCE, scale=20)
    write_png(os.path.join(outdir, "hero.png"), px, W, H)
    print(f"hero.png : {W}x{H} (sprite source 16x16, ~{16*16} caracteres)")

    # 2) Les 2 frames de marche, sur fond ardoise -> assemblees en GIF par ffmpeg
    bg = (25, 30, 45, 255)
    for i, frame in enumerate([HERO_STANCE, HERO_PASS]):
        px, W, H = render(frame, scale=12, bg=bg)
        write_png(os.path.join(frames_dir, f"f{i:02d}.png"), px, W, H)
    print(f"2 frames de marche -> {frames_dir}/f00.png, f01.png ({W}x{H})")

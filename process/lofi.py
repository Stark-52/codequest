#!/usr/bin/env python3
"""
lofi.py — un morceau de musique synthetise 100% en code, sans dependance.

Tout est calcule a la main : les frequences des notes, les oscillateurs,
les enveloppes, la batterie, un filtre passe-bas pour la chaleur lo-fi.
Sortie : un fichier WAV mono 44.1kHz.

Usage : python3 lofi.py [sortie.wav]
"""

import math
import wave
import struct
import sys
from array import array

SR = 44100               # echantillons par seconde
BPM = 82                 # tempo (lo-fi chill)
BEAT = 60.0 / BPM        # duree d'un temps en secondes
BAR = 4 * BEAT           # 4 temps par mesure

# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------

def midi_to_freq(m):
    """Numero de note MIDI -> frequence (La4 = note 69 = 440 Hz)."""
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def adsr(n, attack, decay, sustain, release):
    """Genere une enveloppe ADSR de n echantillons (liste de gains 0..1)."""
    a = int(attack * SR)
    d = int(decay * SR)
    r = int(release * SR)
    s = max(0, n - a - d - r)
    env = []
    for i in range(a):
        env.append(i / a if a else 1.0)
    for i in range(d):
        env.append(1.0 - (1.0 - sustain) * (i / d if d else 1.0))
    env.extend([sustain] * s)
    for i in range(r):
        env.append(sustain * (1.0 - i / r if r else 0.0))
    # ajuste a la longueur exacte demandee
    if len(env) < n:
        env.extend([0.0] * (n - len(env)))
    return env[:n]


def add(buf, start, samples):
    """Mixe (additionne) un petit buffer dans le buffer principal a partir de start."""
    i0 = int(start * SR)
    for i, v in enumerate(samples):
        idx = i0 + i
        if 0 <= idx < len(buf):
            buf[idx] += v


# ---------------------------------------------------------------------------
# Voix (generateurs de sons)
# ---------------------------------------------------------------------------

def pad_note(midi, dur, gain):
    """Accord/nappe : sinus + harmoniques douces, attaque lente."""
    n = int(dur * SR)
    f = midi_to_freq(midi)
    env = adsr(n, 0.08, 0.15, 0.7, 0.5)
    out = []
    w = 2 * math.pi * f / SR
    for i in range(n):
        t = w * i
        s = math.sin(t) + 0.30 * math.sin(2 * t) + 0.12 * math.sin(3 * t)
        out.append(s * env[i] * gain)
    return out


def bass_note(midi, dur, gain):
    """Basse : sinus + un peu de carre, enveloppe pluckee."""
    n = int(dur * SR)
    f = midi_to_freq(midi)
    env = adsr(n, 0.005, 0.12, 0.55, 0.15)
    out = []
    w = 2 * math.pi * f / SR
    for i in range(n):
        t = w * i
        sine = math.sin(t)
        sq = 1.0 if sine >= 0 else -1.0
        out.append((0.8 * sine + 0.2 * sq) * env[i] * gain)
    return out


def lead_note(midi, dur, gain):
    """Melodie : timbre doux (sinus + 2e harmonique), pluck court."""
    n = int(dur * SR)
    f = midi_to_freq(midi)
    env = adsr(n, 0.01, 0.10, 0.6, 0.25)
    out = []
    w = 2 * math.pi * f / SR
    # leger vibrato pour vivre un peu
    for i in range(n):
        vib = 1.0 + 0.004 * math.sin(2 * math.pi * 5.0 * i / SR)
        t = w * i * vib
        s = math.sin(t) + 0.25 * math.sin(2 * t)
        out.append(s * env[i] * gain)
    return out


def kick(gain):
    """Grosse caisse : sinus qui descend de 120Hz a 45Hz, decroissance rapide."""
    dur = 0.18
    n = int(dur * SR)
    out = []
    phase = 0.0
    for i in range(n):
        prog = i / n
        f = 120.0 * (1.0 - prog) + 45.0 * prog
        phase += 2 * math.pi * f / SR
        amp = math.exp(-prog * 6.0)
        out.append(math.sin(phase) * amp * gain)
    return out


_noise_state = 12345

def _rand():
    """Petit PRNG deterministe (pour que le morceau soit reproductible)."""
    global _noise_state
    _noise_state = (1103515245 * _noise_state + 12345) & 0x7FFFFFFF
    return (_noise_state / 0x3FFFFFFF) - 1.0


def hihat(gain):
    """Charley : bruit blanc filtre (difference) + decroissance tres rapide."""
    dur = 0.05
    n = int(dur * SR)
    out = []
    prev = 0.0
    for i in range(n):
        nz = _rand()
        hp = nz - prev          # passe-haut grossier
        prev = nz
        amp = math.exp(-i / n * 12.0)
        out.append(hp * amp * gain)
    return out


def snare(gain):
    """Caisse claire : bruit + ton a 180Hz, decroissance moyenne."""
    dur = 0.16
    n = int(dur * SR)
    out = []
    w = 2 * math.pi * 180.0 / SR
    for i in range(n):
        amp = math.exp(-i / n * 9.0)
        body = math.sin(w * i) * 0.5
        out.append((_rand() * 0.7 + body) * amp * gain)
    return out


# ---------------------------------------------------------------------------
# Composition
# ---------------------------------------------------------------------------

# Progression d'accords : Cmaj7 | Am7 | Fmaj7 | G7  (I - vi - IV - V, tres lo-fi)
CHORDS = [
    [60, 64, 67, 71],   # Cmaj7
    [57, 60, 64, 67],   # Am7
    [53, 57, 60, 64],   # Fmaj7
    [55, 59, 62, 65],   # G7
]
BASS_ROOTS = [36, 45, 41, 43]   # C2, A2, F2, G2

# Melodie : 4 noires par mesure, notes de l'accord / pentatonique de Do
MELODY = [
    [76, 72, 79, 74],   # sur Cmaj7
    [72, 76, 69, 72],   # sur Am7
    [77, 72, 69, 65],   # sur Fmaj7
    [67, 71, 74, 67],   # sur G7
]

LOOPS = 2                          # nombre de fois qu'on joue les 4 mesures
INTRO_BARS = 1                     # une mesure d'intro (nappe seule)
total_bars = INTRO_BARS + 4 * LOOPS
total_dur = total_bars * BAR + 1.0  # +1s de queue pour les releases
buf = [0.0] * int(total_dur * SR)

print(f"Composition : {total_bars} mesures, ~{total_dur:.1f}s a {BPM} BPM...")

# --- Intro : juste la nappe du premier accord ---
for note in CHORDS[0]:
    add(buf, 0.0, pad_note(note, BAR, 0.16))

# --- Boucle principale ---
for loop in range(LOOPS):
    for bar in range(4):
        bar_start = (INTRO_BARS + loop * 4 + bar) * BAR
        chord = CHORDS[bar]
        root = BASS_ROOTS[bar]

        # Nappe d'accord (toute la mesure)
        for note in chord:
            add(buf, bar_start, pad_note(note, BAR * 0.98, 0.15))

        # Basse : racine sur le temps 1 et le temps 3
        add(buf, bar_start, bass_note(root, BEAT * 2 * 0.95, 0.32))
        add(buf, bar_start + 2 * BEAT, bass_note(root, BEAT * 2 * 0.95, 0.30))

        # Melodie : 4 noires
        for b in range(4):
            m = MELODY[bar][b]
            add(buf, bar_start + b * BEAT, lead_note(m, BEAT * 0.9, 0.22))

        # Batterie
        # kick sur les temps 1 et 3
        add(buf, bar_start, kick(0.95))
        add(buf, bar_start + 2 * BEAT, kick(0.85))
        # snare sur les temps 2 et 4 (backbeat)
        add(buf, bar_start + 1 * BEAT, snare(0.42))
        add(buf, bar_start + 3 * BEAT, snare(0.42))
        # charley sur chaque croche
        for h in range(8):
            g = 0.13 if h % 2 == 0 else 0.09
            add(buf, bar_start + h * (BEAT / 2), hihat(g))

# ---------------------------------------------------------------------------
# Traitement final : souffle vinyle, filtre passe-bas, saturation douce, normalisation
# ---------------------------------------------------------------------------

print("Mixage et traitement (filtre lo-fi + normalisation)...")

# Souffle vinyle tres discret
for i in range(len(buf)):
    buf[i] += _rand() * 0.004

# Filtre passe-bas un pole (chaleur lo-fi, coupe ~3200 Hz)
cutoff = 3200.0
dt = 1.0 / SR
rc = 1.0 / (2 * math.pi * cutoff)
alpha = dt / (rc + dt)
y = 0.0
for i in range(len(buf)):
    y = y + alpha * (buf[i] - y)
    buf[i] = y

# Normalisation puis saturation douce (tanh) pour "coller" le mix
peak = max(1e-9, max(abs(v) for v in buf))
norm = 0.85 / peak
for i in range(len(buf)):
    buf[i] = math.tanh(buf[i] * norm * 1.2)

# Normalisation finale a -1 dBFS
peak = max(1e-9, max(abs(v) for v in buf))
gain = 0.89 / peak

# ---------------------------------------------------------------------------
# Ecriture WAV 16 bits
# ---------------------------------------------------------------------------

out_path = sys.argv[1] if len(sys.argv) > 1 else "lofi.wav"
samples = array('h', (int(max(-1.0, min(1.0, v * gain)) * 32767) for v in buf))

with wave.open(out_path, 'w') as wf:
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    wf.writeframes(samples.tobytes())

print(f"OK -> {out_path}  ({len(buf)/SR:.1f}s, {len(samples)} echantillons)")

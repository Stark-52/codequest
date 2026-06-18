#!/usr/bin/env python3
"""
chiptune.py — un morceau 8-bit facon NES / Game Boy, 100% synthetise en code.

On reproduit l'architecture sonore d'une vraie puce NES (2A03) :
  - 2 canaux PULSE  (ondes carrees a duty variable) -> melodie + arpeges
  - 1 canal TRIANGLE (onde triangle crantee)        -> basse
  - 1 canal NOISE   (bruit)                          -> batterie

Le truc signature du chiptune : chaque canal est MONOPHONIQUE. Pour faire
"entendre" un accord, on joue ses notes a toute vitesse (un arpege a ~50 Hz),
l'oreille fusionne ca en accord. C'est la fonction arp() ci-dessous.

Usage : python3 chiptune.py [sortie.wav]
"""

import math
import wave
import sys
from array import array

SR = 44100
BPM = 135                    # ca claque
BEAT = 60.0 / BPM
BAR = 4 * BEAT

# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------

def midi_to_freq(m):
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def gate_env(n, attack=0.001, release=0.012, sustain=1.0, decay=0.0, dlevel=1.0):
    """Enveloppe courte type 'gate' : attaque rapide, petit release anti-clic."""
    a, d, r = int(attack * SR), int(decay * SR), int(release * SR)
    s = max(0, n - a - d - r)
    env = []
    for i in range(a):
        env.append(i / a if a else 1.0)
    for i in range(d):
        env.append(1.0 - (1.0 - dlevel) * (i / d if d else 1.0))
    env.extend([sustain * dlevel] * s)
    for i in range(r):
        env.append((sustain * dlevel) * (1.0 - i / r if r else 0.0))
    if len(env) < n:
        env.extend([0.0] * (n - len(env)))
    return env[:n]


def add(buf, start, samples):
    i0 = int(start * SR)
    n = len(buf)
    for i, v in enumerate(samples):
        idx = i0 + i
        if 0 <= idx < n:
            buf[idx] += v


_noise_state = 424242

def _rand():
    """PRNG deterministe (morceau reproductible) -> [-1, 1]."""
    global _noise_state
    _noise_state = (1103515245 * _noise_state + 12345) & 0x7FFFFFFF
    return (_noise_state / 0x3FFFFFFF) - 1.0


# ---------------------------------------------------------------------------
# Canaux de la "puce"
# ---------------------------------------------------------------------------

def pulse(midi, dur, duty=0.25, gain=0.25, vib=0.003):
    """Canal PULSE : onde carree a duty cycle variable (12.5/25/50%).
    duty=0.5 -> son creux, 0.25 -> lead classique, 0.125 -> fin/nasillard."""
    if midi <= 0:
        return [0.0] * int(dur * SR)          # 0 = silence
    n = int(dur * SR)
    f = midi_to_freq(midi)
    env = gate_env(n, 0.001, 0.015, 1.0, 0.04, 0.85)
    out, phase = [], 0.0
    for i in range(n):
        # vibrato leger qui s'installe apres 50 ms
        v = 1.0 + (vib * math.sin(2*math.pi*6.0*i/SR) if i > 0.05*SR else 0.0)
        phase += (f * v) / SR
        p = phase - math.floor(phase)
        out.append((1.0 if p < duty else -1.0) * env[i] * gain)
    return out


def triangle(midi, dur, gain=0.30):
    """Canal TRIANGLE : onde triangle crantee a 16 niveaux (basse NES)."""
    if midi <= 0:
        return [0.0] * int(dur * SR)
    n = int(dur * SR)
    f = midi_to_freq(midi)
    env = gate_env(n, 0.002, 0.02, 1.0)
    out, phase = [], 0.0
    for i in range(n):
        phase += f / SR
        p = phase - math.floor(phase)
        tri = 4.0 * abs(p - 0.5) - 1.0        # triangle -1..1
        tri = round(tri * 8) / 8              # crantage 16 niveaux (saveur NES)
        out.append(tri * env[i] * gain)
    return out


def arp(chord, dur, duty=0.5, gain=0.13, tick=1/48.0):
    """Faux accord : on parcourt les notes de l'accord a ~48 Hz sur UN canal pulse.
    Phase continue, on change juste de frequence a chaque 'tick' -> shimmer chiptune."""
    n = int(dur * SR)
    step = max(1, int(tick * SR))
    env = gate_env(n, 0.002, 0.02, 1.0)
    out, phase = [], 0.0
    for i in range(n):
        note = chord[(i // step) % len(chord)]
        phase += midi_to_freq(note) / SR
        p = phase - math.floor(phase)
        out.append((1.0 if p < duty else -1.0) * env[i] * gain)
    return out


def chip_kick(gain=0.75):
    """Grosse caisse : carree dont la frequence chute 160->50 Hz, decroissance vive."""
    n = int(0.11 * SR)
    out, phase = [], 0.0
    for i in range(n):
        prog = i / n
        f = 160.0 * (1.0 - prog) + 50.0 * prog
        phase += f / SR
        p = phase - math.floor(phase)
        out.append((1.0 if p < 0.5 else -1.0) * math.exp(-prog * 7.0) * gain)
    return out


def chip_snare(gain=0.32):
    """Caisse claire : bruit du canal noise, decroissance moyenne."""
    n = int(0.12 * SR)
    return [_rand() * math.exp(-i/n*10.0) * gain for i in range(n)]


def chip_hat(gain=0.11):
    """Charley : bruit tres court."""
    n = int(0.03 * SR)
    return [_rand() * math.exp(-i/n*16.0) * gain for i in range(n)]


# ---------------------------------------------------------------------------
# Partition (Do majeur, progression pop I-V-vi-IV : C - G - Am - F)
# ---------------------------------------------------------------------------

TRIADS = {'C':[60,64,67], 'G':[55,59,62], 'Am':[57,60,64], 'F':[53,57,60]}
BASS   = {'C':36, 'G':43, 'Am':45, 'F':41}

# Melodie A : 4 mesures x 8 croches (0 = silence)
MELODY_A = [
    [76,79,84,79, 76,79,76,72],   # sur C
    [74,79,83,79, 74,71,74,67],   # sur G
    [72,76,81,76, 72,69,72,76],   # sur Am
    [69,72,77,81, 77,72,69, 0],   # sur F
]

def transpose(bar):
    """Monte d'une octave, sauf les notes deja aigues (anti-stridence)."""
    return [0 if x == 0 else (x + 12 if x + 12 <= 86 else x) for x in bar]

MELODY_B = [transpose(b) for b in MELODY_A]

# Arrangement : suite de sections
ARRANGEMENT = [
    dict(name='INTRO', bars=['C','G'],            mel=None,      duty=0.50, drums='none'),
    dict(name='A1',    bars=['C','G','Am','F'],   mel=MELODY_A,  duty=0.25, drums='basic'),
    dict(name='A2',    bars=['C','G','Am','F'],   mel=MELODY_A,  duty=0.25, drums='basic'),
    dict(name='B',     bars=['C','G','Am','F'],   mel=MELODY_B,  duty=0.125,drums='busy'),
    dict(name='A3',    bars=['C','G','Am','F'],   mel=MELODY_A,  duty=0.25, drums='basic'),
    dict(name='OUTRO', bars=['C'],                mel=None,      duty=0.50, drums='end'),
]


def render_drums(buf, bar_start, kind):
    if kind == 'none':
        return
    hats = 16 if kind == 'busy' else 8
    for h in range(hats):
        add(buf, bar_start + h * (BAR / hats), chip_hat(0.10))
    if kind in ('basic', 'busy'):
        add(buf, bar_start, chip_kick(0.75))
        add(buf, bar_start + 2*BEAT, chip_kick(0.68))
        add(buf, bar_start + 1*BEAT, chip_snare(0.32))
        add(buf, bar_start + 3*BEAT, chip_snare(0.32))
        if kind == 'busy':
            add(buf, bar_start + 2.5*BEAT, chip_kick(0.55))
    if kind == 'end':
        add(buf, bar_start, chip_kick(0.9))      # coup final


# ---------------------------------------------------------------------------
# Rendu
# ---------------------------------------------------------------------------

total_bars = sum(len(s['bars']) for s in ARRANGEMENT)
total_dur = total_bars * BAR + 1.2
N = int(total_dur * SR)
buf = [0.0] * N

print(f"Structure : {' '.join(s['name'] for s in ARRANGEMENT)}")
print(f"{total_bars} mesures, ~{total_dur:.0f}s a {BPM} BPM. Rendu chiptune...")

t = 0.0
for sec in ARRANGEMENT:
    for bi, ch in enumerate(sec['bars']):
        bar_start = t + bi * BAR
        triad = TRIADS[ch]
        root = BASS[ch]

        # Canal PULSE 2 : arpege = l'accord
        add(buf, bar_start, arp(triad, BAR, duty=0.5, gain=0.12))

        # Canal TRIANGLE : basse, rebond d'octave en croches
        for k in range(8):
            note = root if k % 2 == 0 else root + 12
            add(buf, bar_start + k*(BEAT/2), triangle(note, (BEAT/2)*0.95, 0.30))

        # Canal PULSE 1 : melodie en croches
        if sec['mel'] is not None:
            line = sec['mel'][bi % 4]
            for k, note in enumerate(line):
                if note:
                    add(buf, bar_start + k*(BEAT/2), pulse(note, (BEAT/2)*0.92,
                                                           duty=sec['duty'], gain=0.26))
        elif sec['name'] == 'OUTRO':
            add(buf, bar_start, pulse(84, BAR*0.98, duty=0.25, gain=0.26))  # note tenue finale

        # Canal NOISE : batterie
        render_drums(buf, bar_start, sec['drums'])

    t += len(sec['bars']) * BAR

# ---------------------------------------------------------------------------
# Traitement : leger passe-bas (calme l'aliasing des carrees) + bitcrush 8-bit
# ---------------------------------------------------------------------------

print("Traitement (anti-aliasing doux + bitcrush 8-bit + sample-and-hold)...")

# Passe-bas un pole a ~9 kHz (on garde la brillance)
dt = 1.0 / SR
rc = 1.0 / (2 * math.pi * 9000.0)
alpha = dt / (rc + dt)
y = 0.0
for i in range(N):
    y = y + alpha * (buf[i] - y)
    buf[i] = y

# Normalisation
peak = max(1e-9, max(abs(v) for v in buf))
g = 0.92 / peak
for i in range(N):
    buf[i] *= g

# Sample-and-hold (reduit le taux d'echantillonnage effectif -> grain retro)
H = 2
for i in range(N):
    if i % H:
        buf[i] = buf[i - (i % H)]

# Bitcrush 8 bits (256 niveaux) -> le craquement "8-bit"
LEVELS = 128
for i in range(N):
    buf[i] = round(buf[i] * LEVELS) / LEVELS

# ---------------------------------------------------------------------------
# Ecriture WAV 16 bits
# ---------------------------------------------------------------------------

out_path = sys.argv[1] if len(sys.argv) > 1 else "chiptune.wav"
samples = array('h', (int(max(-1.0, min(1.0, v)) * 32767) for v in buf))
with wave.open(out_path, 'w') as wf:
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    wf.writeframes(samples.tobytes())

print(f"OK -> {out_path}  ({N/SR:.1f}s, {len(samples)} echantillons)")

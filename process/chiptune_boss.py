#!/usr/bin/env python3
"""
chiptune_boss.py — un theme de COMBAT DE BOSS 8-bit, 100% synthetise en code.

Recette "boss fight" :
  - gamme LA mineur harmonique (le sol# = la sensible qui fait tout le menacant)
  - progression descendante Am - G - F - E (cadence andalouse, tres epique)
  - tempo rapide (170 BPM), basse martelee en doubles-croches (le moteur)
  - lead double et legerement desaccorde (epais/agressif) + slide de hauteur
  - arpege ostinato ultra-rapide sur un canal pulse (ca n'arrete jamais)
  - intro qui monte en tension (gamme qui grimpe + roulement + riser) avant la frappe
  - sting final dramatique (crash + accord de puissance La/Mi tenu)

Usage : python3 chiptune_boss.py [sortie.wav]
"""

import math
import wave
import sys
from array import array

SR = 44100
BPM = 170                    # ca court
BEAT = 60.0 / BPM
BAR = 4 * BEAT

# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------

def midi_to_freq(m):
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def gate_env(n, attack=0.001, release=0.012, sustain=1.0, decay=0.0, dlevel=1.0):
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


_noise_state = 7777777

def _rand():
    global _noise_state
    _noise_state = (1103515245 * _noise_state + 12345) & 0x7FFFFFFF
    return (_noise_state / 0x3FFFFFFF) - 1.0


# ---------------------------------------------------------------------------
# Canaux
# ---------------------------------------------------------------------------

def pulse(midi, dur, duty=0.25, gain=0.25, detune=1.0, vib=0.005, slide=0.0, slide_time=0.0):
    """Canal PULSE avec desaccord (detune), vibrato et slide de hauteur.
    slide = nb de demi-tons d'ecart au demarrage, qui glisse vers la note (scoop)."""
    if midi <= 0:
        return [0.0] * int(dur * SR)
    n = int(dur * SR)
    env = gate_env(n, 0.001, 0.015, 1.0, 0.04, 0.85)
    st = int(slide_time * SR)
    out, phase = [], 0.0
    for i in range(n):
        off = slide * (1.0 - i / st) if (slide and i < st) else 0.0
        v = 1.0 + (vib * math.sin(2*math.pi*6.5*i/SR) if i > 0.04*SR else 0.0)
        phase += (midi_to_freq(midi + off) * detune * v) / SR
        p = phase - math.floor(phase)
        out.append((1.0 if p < duty else -1.0) * env[i] * gain)
    return out


def triangle(midi, dur, gain=0.30):
    """Basse triangle crantee 16 niveaux."""
    if midi <= 0:
        return [0.0] * int(dur * SR)
    n = int(dur * SR)
    f = midi_to_freq(midi)
    env = gate_env(n, 0.002, 0.015, 1.0)
    out, phase = [], 0.0
    for i in range(n):
        phase += f / SR
        p = phase - math.floor(phase)
        tri = round((4.0 * abs(p - 0.5) - 1.0) * 8) / 8
        out.append(tri * env[i] * gain)
    return out


def arp(chord, dur, duty=0.5, gain=0.11, tick=1/40.0):
    """Arpege ostinato : notes de l'accord balancees a ~40 Hz sur un canal."""
    n = int(dur * SR)
    step = max(1, int(tick * SR))
    env = gate_env(n, 0.002, 0.02, 1.0)
    out, phase = [], 0.0
    for i in range(n):
        phase += midi_to_freq(chord[(i // step) % len(chord)]) / SR
        p = phase - math.floor(phase)
        out.append((1.0 if p < duty else -1.0) * env[i] * gain)
    return out


def chip_kick(gain=0.7):
    n = int(0.10 * SR)
    out, phase = [], 0.0
    for i in range(n):
        prog = i / n
        f = 170.0 * (1.0 - prog) + 48.0 * prog
        phase += f / SR
        p = phase - math.floor(phase)
        out.append((1.0 if p < 0.5 else -1.0) * math.exp(-prog * 7.5) * gain)
    return out


def chip_snare(gain=0.33):
    n = int(0.11 * SR)
    return [_rand() * math.exp(-i/n*11.0) * gain for i in range(n)]


def chip_hat(gain=0.09):
    n = int(0.025 * SR)
    return [_rand() * math.exp(-i/n*18.0) * gain for i in range(n)]


def crash(gain=0.4):
    """Cymbale crash : bruit longue traine (l'impact des frappes)."""
    n = int(0.7 * SR)
    out, prev = [], 0.0
    for i in range(n):
        nz = _rand()
        hp = nz - 0.5 * prev
        prev = nz
        out.append(hp * math.exp(-i/n*4.0) * gain)
    return out


def riser(dur, gain):
    """Riser de tension : bruit qui enfle + sifflement qui grimpe."""
    n = int(dur * SR)
    out = []
    for i in range(n):
        prog = i / n
        tone = math.sin(2*math.pi*(300 + 4200*prog)*i/SR) * 0.4
        out.append((_rand()*0.6 + tone) * (prog**2) * gain)
    return out


# ---------------------------------------------------------------------------
# Partition — La mineur harmonique, cadence andalouse Am - G - F - E
# ---------------------------------------------------------------------------

TRIADS = {'Am':[57,60,64], 'G':[55,59,62], 'F':[53,57,60], 'E':[52,56,59]}  # E majeur = sol#
BASS   = {'Am':45, 'G':43, 'F':41, 'E':40}                                   # A2 G2 F2 E2

# Lead A : 4 mesures x 8 croches, arpeges menacants (sol#/leading tones)
MELODY_A = [
    [69,72,76,81, 76,72,69,68],   # Am : monte l'arpege, retombe sur sol# (68)
    [67,71,74,79, 74,71,67,65],   # G
    [65,69,72,77, 72,69,65,64],   # F
    [64,68,71,76, 71,68,64,68],   # E majeur : sol# (68) appuye = tension
]

def transpose(bar):
    return [0 if x == 0 else (x + 12 if x + 12 <= 88 else x) for x in bar]

MELODY_B = [transpose(b) for b in MELODY_A]    # bridge : lead aigu qui hurle

ARRANGEMENT = [
    dict(name='INTRO', bars=['E','E'],            mel=None,     duty=0.50),
    dict(name='A1',    bars=['Am','G','F','E'],   mel=MELODY_A, duty=0.25),
    dict(name='A2',    bars=['Am','G','F','E'],   mel=MELODY_A, duty=0.25),
    dict(name='B',     bars=['Am','G','F','E'],   mel=MELODY_B, duty=0.125),
    dict(name='A3',    bars=['Am','G','F','E'],   mel=MELODY_A, duty=0.25),
    dict(name='OUTRO', bars=['E','Am'],           mel=None,     duty=0.50),
]

# Gamme La mineur harmonique ascendante (pour la montee d'intro)
AHM = [0, 2, 3, 5, 7, 8, 11]
def ahm_scale(start_midi, count):
    return [start_midi + AHM[i % 7] + 12 * (i // 7) for i in range(count)]


def render_boss_bar(buf, bar_start, ch, mel, bi, duty):
    triad = TRIADS[ch]
    root = BASS[ch]

    # PULSE 2 : arpege ostinato (le moteur)
    add(buf, bar_start, arp(triad, BAR, duty=0.5, gain=0.10, tick=1/40.0))

    # TRIANGLE : basse martelee en doubles-croches, accent d'octave
    for k in range(16):
        note = root + 12 if k % 4 == 3 else root
        add(buf, bar_start + k*(BEAT/4), triangle(note, (BEAT/4)*0.95, 0.30))

    # PULSE 1 : lead double + desaccorde, scoop sur le temps fort
    if mel is not None:
        for k, note in enumerate(mel[bi % 4]):
            if note:
                sl = -1.5 if k == 0 else 0.0       # scoop vers le haut sur le 1er temps
                pos = bar_start + k*(BEAT/2)
                add(buf, pos, pulse(note, (BEAT/2)*0.9, duty, 0.24, slide=sl, slide_time=0.04))
                add(buf, pos, pulse(note, (BEAT/2)*0.9, duty, 0.10, detune=1.006))  # couche desaccordee

    # NOISE : batterie martelee
    for k in range(8):
        add(buf, bar_start + k*(BEAT/2), chip_kick(0.62))      # kick sur chaque croche
    add(buf, bar_start + 1*BEAT, chip_snare(0.34))             # snare backbeat 2 & 4
    add(buf, bar_start + 3*BEAT, chip_snare(0.34))
    for k in range(16):
        add(buf, bar_start + k*(BEAT/4), chip_hat(0.08))       # charley en doubles-croches

    # crash sur le 1er temps de chaque section
    if bi == 0:
        add(buf, bar_start, crash(0.38))


# ---------------------------------------------------------------------------
# Rendu
# ---------------------------------------------------------------------------

total_bars = sum(len(s['bars']) for s in ARRANGEMENT)
total_dur = total_bars * BAR + 1.8
N = int(total_dur * SR)
buf = [0.0] * N

print(f"Structure : {' '.join(s['name'] for s in ARRANGEMENT)}")
print(f"{total_bars} mesures, ~{total_dur:.0f}s a {BPM} BPM. Rendu BOSS FIGHT...")

t = 0.0
for sec in ARRANGEMENT:
    name = sec['name']

    if name == 'INTRO':
        # Pedale grave de Mi (la dominante -> tension vers La)
        for bi in range(2):
            bs = t + bi * BAR
            for k in range(8):
                add(buf, bs + k*(BEAT/2), triangle(28, (BEAT/2)*0.95, 0.24))   # E1 grave
            for k in range(8):
                add(buf, bs + k*(BEAT/2), chip_hat(0.06))
        # Gamme qui grimpe sur les 2 mesures (32 doubles-croches)
        scale = ahm_scale(45, 32)
        for k in range(32):
            add(buf, t + k*(BEAT/4), pulse(scale[k], (BEAT/4)*0.9, 0.5, 0.15))
        # Roulement de caisse + riser sur la 2e mesure
        roll = t + BAR
        for k in range(16):
            add(buf, roll + k*(BEAT/4), chip_snare(0.10 + 0.32*(k/15)))
        add(buf, roll, riser(BAR, 0.30))

    elif name == 'OUTRO':
        # Mesure 1 (E) : montee de tension finale
        bs0 = t
        add(buf, bs0, arp(TRIADS['E'], BAR, 0.5, 0.12, 1/40.0))
        for k in range(8):
            add(buf, bs0 + k*(BEAT/2), triangle(40 if k % 2 == 0 else 52, (BEAT/2)*0.9, 0.28))
        for k in range(16):
            add(buf, bs0 + k*(BEAT/4), chip_snare(0.10 + 0.32*(k/15)))
        add(buf, bs0, riser(BAR, 0.28))
        # Mesure 2 (Am) : SLAM final, accord de puissance La/Mi tenu
        bs1 = t + BAR
        add(buf, bs1, crash(0.5))
        add(buf, bs1, chip_kick(1.0))
        add(buf, bs1, pulse(57, BAR*1.3, 0.25, 0.22))     # A3
        add(buf, bs1, pulse(64, BAR*1.3, 0.25, 0.17))     # E4 (quinte = accord de puissance)
        add(buf, bs1, triangle(33, BAR*1.3, 0.34))        # A1 grave
        add(buf, bs1, arp(TRIADS['Am'], BAR*1.15, 0.5, 0.10, 1/40.0))

    else:
        for bi, ch in enumerate(sec['bars']):
            render_boss_bar(buf, t + bi*BAR, ch, sec['mel'], bi, sec['duty'])

    t += len(sec['bars']) * BAR

# ---------------------------------------------------------------------------
# Traitement : passe-bas doux + bitcrush + sample-and-hold
# ---------------------------------------------------------------------------

print("Traitement (anti-aliasing doux + bitcrush + grain retro)...")

dt = 1.0 / SR
rc = 1.0 / (2 * math.pi * 9500.0)
alpha = dt / (rc + dt)
y = 0.0
for i in range(N):
    y = y + alpha * (buf[i] - y)
    buf[i] = y

peak = max(1e-9, max(abs(v) for v in buf))
g = 0.93 / peak
for i in range(N):
    buf[i] *= g

H = 2
for i in range(N):
    if i % H:
        buf[i] = buf[i - (i % H)]

LEVELS = 128
for i in range(N):
    buf[i] = round(buf[i] * LEVELS) / LEVELS

# ---------------------------------------------------------------------------
# Ecriture WAV 16 bits
# ---------------------------------------------------------------------------

out_path = sys.argv[1] if len(sys.argv) > 1 else "chiptune_boss.wav"
samples = array('h', (int(max(-1.0, min(1.0, v)) * 32767) for v in buf))
with wave.open(out_path, 'w') as wf:
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    wf.writeframes(samples.tobytes())

print(f"OK -> {out_path}  ({N/SR:.1f}s, {len(samples)} echantillons)")

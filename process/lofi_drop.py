#!/usr/bin/env python3
"""
lofi_drop.py — un VRAI morceau structure, 100% synthetise en code.

Structure facon prod electronique :
  INTRO  -> BUILD (montee) -> DROP -> BREAKDOWN -> DROP 2 -> OUTRO

Les ingredients qui font le "drop" :
  - automation du filtre passe-bas : son etouffe a l'intro, qui s'OUVRE au drop
  - une montee de caisse claire (snare roll) + un riser de bruit a la fin du build
  - un impact (boom + crash) pile sur le drop
  - une sub-basse qui ajoute du poids uniquement dans les drops

Usage : python3 lofi_drop.py [sortie.wav]
"""

import math
import wave
import sys
from array import array

SR = 44100               # echantillons par seconde
BPM = 85                 # tempo
BEAT = 60.0 / BPM        # duree d'un temps
BAR = 4 * BEAT           # 4 temps par mesure

# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------

def midi_to_freq(m):
    """Numero de note MIDI -> frequence (La4 = 69 = 440 Hz)."""
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def adsr(n, attack, decay, sustain, release):
    """Enveloppe ADSR de n echantillons (gains 0..1)."""
    a, d, r = int(attack * SR), int(decay * SR), int(release * SR)
    s = max(0, n - a - d - r)
    env = []
    for i in range(a):
        env.append(i / a if a else 1.0)
    for i in range(d):
        env.append(1.0 - (1.0 - sustain) * (i / d if d else 1.0))
    env.extend([sustain] * s)
    for i in range(r):
        env.append(sustain * (1.0 - i / r if r else 0.0))
    if len(env) < n:
        env.extend([0.0] * (n - len(env)))
    return env[:n]


def add(buf, start, samples):
    """Mixe un petit buffer dans le buffer principal a partir de l'instant start (s)."""
    i0 = int(start * SR)
    n = len(buf)
    for i, v in enumerate(samples):
        idx = i0 + i
        if 0 <= idx < n:
            buf[idx] += v


_noise_state = 987654321

def _rand():
    """PRNG deterministe (morceau reproductible) -> [-1, 1]."""
    global _noise_state
    _noise_state = (1103515245 * _noise_state + 12345) & 0x7FFFFFFF
    return (_noise_state / 0x3FFFFFFF) - 1.0


# ---------------------------------------------------------------------------
# Voix
# ---------------------------------------------------------------------------

def pad_note(midi, dur, gain):
    """Nappe d'accord : sinus + harmoniques douces, attaque lente."""
    n = int(dur * SR)
    w = 2 * math.pi * midi_to_freq(midi) / SR
    env = adsr(n, 0.10, 0.20, 0.7, 0.6)
    return [(math.sin(w*i) + 0.30*math.sin(2*w*i) + 0.12*math.sin(3*w*i)) * env[i] * gain
            for i in range(n)]


def bass_note(midi, dur, gain):
    """Basse : sinus + un peu de carre, enveloppe pluckee."""
    n = int(dur * SR)
    w = 2 * math.pi * midi_to_freq(midi) / SR
    env = adsr(n, 0.005, 0.12, 0.55, 0.15)
    out = []
    for i in range(n):
        sine = math.sin(w * i)
        sq = 1.0 if sine >= 0 else -1.0
        out.append((0.8 * sine + 0.2 * sq) * env[i] * gain)
    return out


def sub_note(midi, dur, gain):
    """Sub-basse : sinus pur tres grave (le 'poids' du drop)."""
    n = int(dur * SR)
    w = 2 * math.pi * midi_to_freq(midi) / SR
    env = adsr(n, 0.01, 0.05, 0.85, 0.10)
    return [math.sin(w * i) * env[i] * gain for i in range(n)]


def lead_note(midi, dur, gain):
    """Melodie : sinus + 2e harmonique + leger vibrato, pluck court."""
    n = int(dur * SR)
    base = 2 * math.pi * midi_to_freq(midi) / SR
    env = adsr(n, 0.01, 0.10, 0.6, 0.25)
    out = []
    for i in range(n):
        vib = 1.0 + 0.004 * math.sin(2 * math.pi * 5.0 * i / SR)
        t = base * i * vib
        out.append((math.sin(t) + 0.25 * math.sin(2 * t)) * env[i] * gain)
    return out


def kick(gain):
    """Grosse caisse : sinus glissant 130->45 Hz, decroissance rapide."""
    n = int(0.20 * SR)
    out, phase = [], 0.0
    for i in range(n):
        prog = i / n
        f = 130.0 * (1.0 - prog) + 45.0 * prog
        phase += 2 * math.pi * f / SR
        out.append(math.sin(phase) * math.exp(-prog * 5.5) * gain)
    return out


def hihat(gain):
    """Charley : bruit passe-haut + decroissance tres rapide."""
    n = int(0.05 * SR)
    out, prev = [], 0.0
    for i in range(n):
        nz = _rand()
        hp = nz - prev
        prev = nz
        out.append(hp * math.exp(-i / n * 12.0) * gain)
    return out


def snare(gain):
    """Caisse claire : bruit + ton 180 Hz, decroissance moyenne."""
    n = int(0.16 * SR)
    w = 2 * math.pi * 180.0 / SR
    return [(_rand() * 0.7 + math.sin(w*i) * 0.5) * math.exp(-i/n*9.0) * gain
            for i in range(n)]


def crash(gain):
    """Cymbale crash : bruit blanc filtre, longue decroissance (l'impact du drop)."""
    n = int(1.2 * SR)
    out, prev = [], 0.0
    for i in range(n):
        nz = _rand()
        hp = nz - 0.5 * prev
        prev = nz
        out.append(hp * math.exp(-i / n * 3.0) * gain)
    return out


def riser(dur, gain):
    """Riser : bruit dont l'amplitude monte + sifflement qui grimpe en frequence."""
    n = int(dur * SR)
    out = []
    for i in range(n):
        prog = i / n
        swell = prog ** 2                       # montee en amplitude
        f = 400.0 + 3000.0 * prog               # sifflement qui grimpe
        tone = math.sin(2 * math.pi * f * i / SR) * 0.4
        out.append((_rand() * 0.6 + tone) * swell * gain)
    return out


# ---------------------------------------------------------------------------
# Partition
# ---------------------------------------------------------------------------

# Progression (4 mesures) : Cmaj7 | Am7 | Fmaj7 | G7
CHORDS     = [[60,64,67,71], [57,60,64,67], [53,57,60,64], [55,59,62,65]]
BASS_ROOTS = [36, 45, 41, 43]            # C2 A2 F2 G2
MELODY     = [[76,72,79,74], [72,76,69,72], [77,72,69,65], [67,71,74,67]]

# Sections : (nom, nb_mesures, pad, basse, sub, lead, arp, batterie, extra)
#   batterie : "none" | "light" | "full"
#   extra    : "build" (snare roll + riser) | "impact" (crash + boom) | None
SECTIONS = [
    ("INTRO",     4, True, False, False, False, False, "none",  None),
    ("BUILD",     4, True, True,  False, True,  False, "light", "build"),
    ("DROP",      8, True, True,  True,  True,  True,  "full",  "impact"),
    ("BREAKDOWN", 4, True, False, False, True,  False, "none",  None),
    ("DROP 2",    8, True, True,  True,  True,  True,  "full",  "impact"),
    ("OUTRO",     4, True, False, False, False, False, "none",  None),
]

# Cutoff du filtre par section (Hz) : (debut, fin). Etouffe -> ouvert = l'effet "drop".
CUTOFF = {
    "INTRO":     (350.0, 1600.0),
    "BUILD":     (1600.0, 3200.0),
    "DROP":      (4200.0, 4200.0),
    "BREAKDOWN": (1100.0, 1100.0),
    "DROP 2":    (4200.0, 4200.0),
    "OUTRO":     (3000.0, 250.0),
}

# Place chaque section sur la timeline
t = 0.0
plan = []
for (name, bars, pad, bass, sub, lead, arp, drums, extra) in SECTIONS:
    plan.append(dict(name=name, bars=bars, start=t, pad=pad, bass=bass, sub=sub,
                     lead=lead, arp=arp, drums=drums, extra=extra))
    t += bars * BAR

total_dur = t + 1.5                       # +1.5s de queue pour les releases/crash
N = int(total_dur * SR)
buf = [0.0] * N
total_bars = sum(s["bars"] for s in plan)

print(f"Structure : {' -> '.join(s['name'] for s in plan)}")
print(f"{total_bars} mesures, ~{total_dur:.0f}s a {BPM} BPM. Rendu en cours...")

# ---------------------------------------------------------------------------
# Rendu des sections
# ---------------------------------------------------------------------------

for sec in plan:
    for b in range(sec["bars"]):
        bar_start = sec["start"] + b * BAR
        ci = b % 4                         # index dans la progression de 4 mesures
        chord = CHORDS[ci]
        root = BASS_ROOTS[ci]

        if sec["pad"]:
            for note in chord:
                add(buf, bar_start, pad_note(note, BAR * 0.98, 0.14))

        if sec["bass"]:
            add(buf, bar_start, bass_note(root, BEAT * 2 * 0.95, 0.30))
            add(buf, bar_start + 2*BEAT, bass_note(root, BEAT * 2 * 0.95, 0.28))

        if sec["sub"]:                     # sub une octave plus bas, tenue
            add(buf, bar_start, sub_note(root - 12, BAR * 0.99, 0.32))

        if sec["lead"]:
            for beat in range(4):
                add(buf, bar_start + beat*BEAT, lead_note(MELODY[ci][beat], BEAT*0.9, 0.20))

        if sec["arp"]:                     # arpege scintillant en croches, une octave plus haut
            for k in range(8):
                note = chord[k % 4] + 12
                add(buf, bar_start + k*(BEAT/2), lead_note(note, (BEAT/2)*0.8, 0.085))

        # --- Batterie ---
        if sec["drums"] in ("light", "full"):
            add(buf, bar_start, kick(0.95))
            add(buf, bar_start + 2*BEAT, kick(0.85))
            for h in range(8):
                add(buf, bar_start + h*(BEAT/2), hihat(0.12 if h % 2 == 0 else 0.08))
        if sec["drums"] == "full":
            add(buf, bar_start + 1*BEAT, snare(0.42))
            add(buf, bar_start + 3*BEAT, snare(0.42))

    # --- Extras de transition ---
    if sec["extra"] == "build":
        # snare roll : 16 doubles-croches crescendo sur la DERNIERE mesure
        last_bar = sec["start"] + (sec["bars"] - 1) * BAR
        for k in range(16):
            g = 0.12 + 0.40 * (k / 15)
            add(buf, last_bar + k*(BEAT/4), snare(g))
        # riser sur les 2 dernieres mesures
        add(buf, sec["start"] + (sec["bars"] - 2) * BAR, riser(2 * BAR, 0.28))
    if sec["extra"] == "impact":
        add(buf, sec["start"], crash(0.45))         # cymbale pile sur le drop
        add(buf, sec["start"], kick(1.1))           # boom appuye

# ---------------------------------------------------------------------------
# Automation du filtre passe-bas (le coeur de l'effet "drop")
# ---------------------------------------------------------------------------

print("Automation du filtre + traitement final...")

cutoff_curve = [3200.0] * N
for sec in plan:
    c0, c1 = CUTOFF[sec["name"]]
    i0 = int(sec["start"] * SR)
    i1 = int((sec["start"] + sec["bars"] * BAR) * SR)
    span = max(1, i1 - i0)
    for i in range(i0, min(i1, N)):
        p = (i - i0) / span
        cutoff_curve[i] = c0 + (c1 - c0) * p

# Filtre passe-bas un pole, cutoff variable echantillon par echantillon
dt = 1.0 / SR
y = 0.0
TWO_PI = 2 * math.pi
for i in range(N):
    rc = 1.0 / (TWO_PI * cutoff_curve[i])
    alpha = dt / (rc + dt)
    y = y + alpha * (buf[i] - y)
    buf[i] = y

# Souffle vinyle discret
for i in range(N):
    buf[i] += _rand() * 0.004

# Fade-in (debut) et fade-out (outro)
fade_in = int(1.5 * SR)
for i in range(min(fade_in, N)):
    buf[i] *= i / fade_in
outro_start = plan[-1]["start"]
fade_from = int(outro_start * SR)
fade_len = N - fade_from
for i in range(fade_from, N):
    buf[i] *= max(0.0, 1.0 - (i - fade_from) / fade_len)

# Normalisation + saturation douce (colle le mix) + normalisation finale
peak = max(1e-9, max(abs(v) for v in buf))
norm = 0.85 / peak
for i in range(N):
    buf[i] = math.tanh(buf[i] * norm * 1.2)
peak = max(1e-9, max(abs(v) for v in buf))
gain = 0.89 / peak

# ---------------------------------------------------------------------------
# Ecriture WAV 16 bits
# ---------------------------------------------------------------------------

out_path = sys.argv[1] if len(sys.argv) > 1 else "lofi_drop.wav"
samples = array('h', (int(max(-1.0, min(1.0, v * gain)) * 32767) for v in buf))
with wave.open(out_path, 'w') as wf:
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    wf.writeframes(samples.tobytes())

print(f"OK -> {out_path}  ({N/SR:.1f}s, {len(samples)} echantillons)")

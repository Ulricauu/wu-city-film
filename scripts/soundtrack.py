"""Original instrumental cue for the 38-shot timeline, synthesized without samples."""

import io
from pathlib import Path
import subprocess
import wave

import numpy as np


RATE = 48_000
FPS = 25
SAMPLES = 964_608  # 20.096 seconds, exactly 942 AAC frames before encoder priming.
TAU = 2 * np.pi


def _time(seconds):
    return np.arange(round(seconds * RATE)) / RATE


def _hz(midi):
    return 440 * 2 ** ((midi - 69) / 12)


def _pluck(note, rng):
    """Silk strings with a short pitch bend and faster decay of higher modes."""
    t = _time(1.85)
    hz = _hz(note)
    phase = TAU * hz * (t - .00042 * np.exp(-t / .027))
    sound = np.zeros_like(t)
    for k, level in enumerate((1, .56, .17, .13, .06, .035), 1):
        mode = np.sin(k * phase * (1 + .00016 * (k*k - 1)))
        sound += level * mode * np.exp(-t * (1.9 + .86*k + hz / 840))
    sound += .12 * rng.standard_normal(len(t)) * np.exp(-t * 210)
    return sound * (1 - np.exp(-t * 550)) * np.minimum(1, (1.85 - t) * 12)


def _wind(note, length, rng):
    """Breathy sustained counter-melody with a delayed vibrato."""
    t = _time(length)
    phase = TAU * _hz(note) * (t + .0014 * np.exp(-13*t))
    phase += .34 * np.sin(5.2 * TAU * t) * np.clip((t - .14) * 3, 0, 1)
    air = np.convolve(rng.standard_normal(len(t)), np.ones(10) / 10, 'same')
    sound = np.sin(phase) + .19 * np.sin(2*phase) + .085 * np.sin(3*phase)
    return (sound + .055 * air) * (1 - np.exp(-16*t)) * np.minimum(1, (length - t) * 4)


def _drum(freq, rng):
    t = _time(.87)
    # Bendy membrane fundamental and a quieter rim resonance.
    phase = TAU * (freq * t - 2.4 * np.exp(-t * 34))
    skin = np.sin(phase) * np.exp(-6*t) + .35 * np.sin(1.59*phase) * np.exp(-10*t)
    sound = skin + .17 * rng.standard_normal(len(t)) * np.exp(-150*t)
    return sound * (1 - np.exp(-900*t)) * np.minimum(1, (.87 - t) * 20)


def _room(mix, rng):
    """Stereo room with a dark diffuse tail and discrete early reflections."""
    t = _time(1.42)
    size = 1 << (len(mix) + len(t) - 2).bit_length()
    mono = np.fft.rfft(mix.mean(axis=1), size)
    for channel in range(2):
        tail = np.convolve(rng.standard_normal(len(t)), np.ones(9) / 9, 'same')
        tail *= np.exp(-3.8*t) * np.minimum(1, t * 30)
        tail *= .23 / np.linalg.norm(tail)
        for delay, gain in ((.023, .16), (.046, .11), (.081, .07)):
            tail[round((delay + channel * .007) * RATE)] += gain
        mix[:, channel] += np.fft.irfft(mono * np.fft.rfft(tail, size), size)[:len(mix)]


def _score(cuts):
    if (len(cuts) != 39 or cuts[0] != 0 or cuts[-2:] != [400, 502]
            or any(a >= b for a, b in zip(cuts, cuts[1:]))):
        raise ValueError('Expected 38 ordered shots with the ending at frame 400.')
    rng = np.random.default_rng(97531)
    mix = np.zeros((SAMPLES, 2))

    def play(frame, sound, gain, pan=0):
        i = round(frame * RATE / FPS)
        n = min(len(sound), SAMPLES - i)
        if i < 0 or n <= 0:
            raise ValueError('Cue is outside the soundtrack.')
        mix[i:i+n] += sound[:n, None] * (gain * np.sqrt([1 - pan, 1 + pan]))

    # Bass and sustained voices. Shrinking phrase lengths follow the edit.
    chords = {
        'D': (38, 50, 57, 64, 66), 'Bm': (35, 50, 54, 57, 62),
        'G': (31, 50, 55, 59, 66), 'A': (33, 52, 57, 59, 62),
    }
    changes = [(0, 'D'), (2, 'G'), (3, 'A'), (6, 'D'), (8, 'Bm'), (10, 'G'),
               (12, 'A'), (14, 'Bm'), (18, 'G'), (22, 'A'), (24, 'D'),
               (28, 'G'), (32, 'A'), (37, 'D')]
    for j, (shot, name) in enumerate(changes):
        start = cuts[shot] if shot != 37 else 413
        stop = cuts[changes[j+1][0]] if j+1 < len(changes) else 502
        t = _time((stop - start) / FPS + .34)
        attack = 4 if shot in (0, 37) else 9
        env = (1 - np.exp(-attack*t)) * np.clip((t[-1] - t) / .44, 0, 1)
        bass, *voices = chords[name]
        p = TAU * _hz(bass) * t
        play(start, (.84*np.sin(p) + .31*np.sin(2*p)) * env, .16)
        for note, side in zip(voices, (-.65, .65, -.28, .28)):
            p = TAU * _hz(note) * t
            bowed = np.sin(p) + .48*np.sin(p * 1.0022) + .18*np.sin(p * 2.001)
            play(start, bowed * env, .047, side)

    # One articulated note at each cut, with alternating full and light strokes.
    melody = (62, 69, 71, 74, 76, 74, 69, 66, 71, 69, 67, 74, 76, 69,
              71, 74, 78, 76, 74, 71, 69, 67, 69, 76, 78, 81, 78, 74,
              79, 78, 74, 71, 69, 71, 74, 76, 81, 86)
    strong = {i for i, _ in changes}
    for i, note in enumerate(melody):
        pan = (-.33, .21, .31, -.18)[i % 4]
        play(cuts[i], _pluck(note, rng), .34 if i in strong else .245, pan)
        if i in strong and i != 37:
            play(cuts[i], _drum(59, rng), .41)
        elif i >= 6 and i % 2 == 0:
            play(cuts[i], _drum(98, rng), .23)
        if 3 <= i < 35:
            t = _time(.125)
            click = np.sin(TAU * (1040 + i%3 * 141) * t) + .25*rng.standard_normal(len(t))
            play(cuts[i], click * np.exp(-49*t) * (1 - np.exp(-960*t)), .105, -pan)

    for shot, note, length in ((0, 74, 1.18), (1, 76, .90), (2, 79, .85),
                               (6, 78, 1.10), (8, 74, 1), (10, 71, 1.08), (12, 69, 1.02),
                               (14, 66, 1.35), (18, 67, 1.4), (22, 69, .72), (24, 74, 1.1),
                               (28, 79, 1.14), (32, 81, 1.05)):
        play(cuts[shot]+1, _wind(note, length, rng), .115, -.11)

    # Swells mark the transitions between the four phrases.
    for i in (3, 14, 24, 37):
        t = _time(.80)
        air = np.convolve(rng.standard_normal(len(t)), np.ones(14)/14, 'same')
        play(cuts[i] - 20, air * np.sin(np.pi * (t/.8)**3)**2, .23, .16)

    # Leave space for the drop. The chirp begins at contact, the reply at rebound.
    t = _time(SAMPLES / RATE)
    duck = np.clip((t - 16.0) / .38, 0, 1)
    bloom = np.clip((t - 16.6) / 1.6, 0, 1)
    mix *= (1 - .79 * duck + .23 * bloom)[:, None]
    for frame, freq, gain in ((413, 780, .52), (417, 1230, .16)):
        t = _time(.14)
        drop = np.sin(TAU * freq * (t + 7.5*t*t))
        play(frame, drop * np.exp(-36*t) * (1 - np.exp(-1150*t)), gain, .16)
    for frame, note, gain in ((413, 50, .12), (421, 69, .20), (425, 74, .26),
                              (432, 78, .13), (443, 81, .09)):
        play(frame, _pluck(note, rng), gain, -.14)

    _room(mix, rng)
    mix = np.tanh(.5 * mix)
    mix *= .78 / np.max(np.abs(mix))
    mix[-RATE:] *= np.cos(np.linspace(0, np.pi/2, RATE))[:, None] ** 2
    return np.rint(mix * 32767).astype('<i2')


def build(ffmpeg, target, cuts):
    """Write the original cue as stereo AAC-LC, preserving the exact sample count."""
    pcm = _score(list(cuts))
    payload = io.BytesIO()
    with wave.open(payload, 'wb') as output:
        output.setparams((2, 2, RATE, 0, 'NONE', 'none'))
        output.writeframes(pcm.tobytes())
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(ffmpeg), '-v', 'error', '-nostdin', '-n', '-f', 'wav',
                    '-i', 'pipe:0', '-c:a', 'aac', '-b:a', '192k', '-movflags',
                    '+faststart', str(target)], input=payload.getvalue(), check=True)

import os, sys, re, math, json, csv, sqlite3, traceback
from datetime import datetime
from collections import defaultdict, deque, Counter
import numpy as np
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from .math_engine import _safe_log, _safe_float
def describe_musical_cluster(comp, phi=None, p_to_idx=None):
    members = sorted(list(comp), key=lambda x: (_safe_log(x), int(x))) if comp is not None else []
    k = len(members)
    note_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    if k == 0:
        return "Silent (k=0)", []

    # View-independent fundamental f0 in [196 Hz (G3) .. 392 Hz (G4)] from root prime's mod-30 wheel slot
    p0 = members[0]
    mod30_slots = [1, 7, 11, 13, 17, 19, 23, 29]
    r30 = int(int(p0) % 30)
    slot_idx = mod30_slots.index(r30) if r30 in mod30_slots else (int(int(p0) % 8))
    ji_base_ratios = [1.0, 9.0/8.0, 5.0/4.0, 4.0/3.0, 3.0/2.0, 5.0/3.0, 15.0/8.0, 2.0]
    f0 = 196.00 * ji_base_ratios[slot_idx]

    ji_partials = [
        (1.0, "1:1 Unison"),
        (9.0/8.0, "9:8 Major 2nd"),
        (6.0/5.0, "6:5 Minor 3rd"),
        (5.0/4.0, "5:4 Major 3rd"),
        (4.0/3.0, "4:3 Perfect 4th"),
        (3.0/2.0, "3:2 Perfect 5th"),
        (5.0/3.0, "5:3 Major 6th"),
        (7.0/4.0, "7:4 Harmonic 7th"),
        (2.0, "2:1 Octave"),
    ]

    notes = []
    used_freqs = []
    ln_p0 = _safe_log(p0)
    is_small_p0 = (not hasattr(p0, 'exact_digits')) and int(p0).bit_length() <= 256

    for idx_m, p in enumerate(members[:12]):
        is_small_p = (not hasattr(p, 'exact_digits')) and int(p).bit_length() <= 256
        dp = int(int(p) - int(p0)) if (is_small_p0 and is_small_p) else None

        if idx_m == 0 or dp == 0:
            ratio = 1.0
        elif dp == 2:
            ratio = 1.5          # Twin Prime: 3:2 Perfect Fifth
        elif dp == 4:
            ratio = 1.25         # Cousin Prime: 5:4 Major Third
        elif dp == 6:
            ratio = 1.20         # Sexy Prime: 6:5 Minor Third
        elif dp == 8:
            ratio = 1.125        # Gap-8 Prime: 9:8 Major Second
        elif dp == 10:
            ratio = 5.0 / 3.0    # Decuplet: 5:3 Major Sixth
        elif dp == 12:
            ratio = 4.0 / 3.0    # Double-Sexy: 4:3 Perfect Fourth
        else:
            log_ratio = abs(_safe_log(p) - ln_p0)
            oct_dist = log_ratio / math.log(2.0)
            nearest_oct = round(oct_dist)
            if nearest_oct >= 1 and abs(oct_dist - nearest_oct) < 0.03:
                ratio = 2.0 ** min(nearest_oct, 2)
            else:
                phase_frac = ((14.1347251417 * log_ratio) % (2.0 * math.pi)) / (2.0 * math.pi)
                target_r = 1.0 + phase_frac
                ratio = min(ji_partials, key=lambda item: abs(item[0] - target_r))[0]

        freq = f0 * ratio
        while any(abs(freq - uf) < 1.5 for uf in used_freqs) and freq < 880.0:
            freq *= 2.0
        used_freqs.append(freq)

        midi = int(round(69 + 12.0 * math.log2(max(freq, 20.0) / 440.0)))
        n_str = f"{note_names[midi % 12]}{(midi // 12) - 1}"
        notes.append((p, n_str, freq, midi))

    if k <= 1:
        chord = f"Isolated Prime Harmonic Series (f0={f0:.1f} Hz, mod30={r30})"
    elif k == 2:
        dp0 = int(int(members[1]) - int(members[0])) if (is_small_p0 and (not hasattr(members[1], 'exact_digits')) and int(members[1]).bit_length() <= 256) else -1
        if dp0 == 2:
            chord = "Twin Prime Harmonic Fifth (3:2 Just Intonation)"
        elif dp0 == 4:
            chord = "Cousin Prime Harmonic Major Third (5:4 Just Intonation)"
        elif dp0 == 6:
            chord = "Sexy Prime Harmonic Minor Third (6:5 Just Intonation)"
        else:
            chord = "Affine / Spectral Harmonic Dyad (k=2)"
    elif k == 3:
        chord = "Prime Constellation Harmonic Triad (k=3)"
    elif k == 4:
        chord = "Prime Quadruplet Harmonic Tetrad (k=4)"
    else:
        chord = f"Prime Cluster Harmonic Polychord (k={k})"
    return chord, notes

_AUDIO_PLAY_GEN = 0

_AUDIO_LOCK = None

_AUDIO_SLOT = 0

def _get_audio_lock():
    global _AUDIO_LOCK
    if _AUDIO_LOCK is None:
        import threading
        _AUDIO_LOCK = threading.Lock()
    return _AUDIO_LOCK

def _play_wav_bytes_windows(wav_bytes):
    global _ACTIVE_WAV_REF, _AUDIO_SLOT
    import os, tempfile, winsound
    _ACTIVE_WAV_REF = wav_bytes
    _AUDIO_SLOT = (_AUDIO_SLOT + 1) % 8
    wav_dir = os.path.join(tempfile.gettempdir(), "primehunt_audio")
    os.makedirs(wav_dir, exist_ok=True)
    wav_file = os.path.join(wav_dir, f"ph_tone_{_AUDIO_SLOT}.wav")
    with open(wav_file, "wb") as wf:
        wf.write(wav_bytes)
    winsound.PlaySound(wav_file, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

def stop_prime_audio_immediately():
    global _AUDIO_PLAY_GEN, _ACTIVE_WAV_REF
    _AUDIO_PLAY_GEN += 1
    try:
        import winsound
        with _get_audio_lock():
            winsound.PlaySound(None, 0)
            _ACTIVE_WAV_REF = None
    except Exception:
        pass

def compute_pattern_prime_tone(p_val, pat=None, data=None, idx=None):
    """Build the exact multi-prime acoustic chord for the active pattern line (each member prime contributes its spectral frequency)."""
    import math
    try:
        pv = int(p_val)
    except Exception:
        pv = 137

    gamma_1 = 14.134725141734693
    alpha_inv = 137.035999177
    members = []
    cat_blob = ""
    if isinstance(pat, dict):
        cat_blob = ((pat.get("category") or "") + " " + (pat.get("type") or "")).lower()
        members = [int(m) for m in (pat.get("members") or []) if str(m).isdigit()]
    if not members:
        members = [pv]

    p_to_idx = (data.get("p_to_idx") or {}) if isinstance(data, dict) else {}

    def _prime_freq(prime_num):
        ln_q = prime_num.bit_length() * 0.6931471805599453 if prime_num.bit_length() > 500 else math.log(max(float(prime_num), 2.0))
        R_q, phi_q, z_q = 1.0, (ln_q * gamma_1) % (2.0 * math.pi), 0.0
        q_idx = p_to_idx.get(prime_num)
        if q_idx is not None and isinstance(data, dict):
            try:
                R_q = float(data["R"][q_idx])
                phi_q = float(data["phi"][q_idx])
                z_q = float(data["z"][q_idx])
            except Exception:
                pass
        semitone = ((phi_q % (2.0 * math.pi)) / (2.0 * math.pi)) * 12.0 + (R_q - 1.0) * 7.0 + z_q * 2.0
        return 146.8323839587038 * (2.0 ** (max(-6.0, min(24.0, semitone)) / 12.0))

    # Compute individual frequency for up to 6 primes in the pattern line so the chord literally sounds the line's primes
    member_freqs = [round(_prime_freq(m), 2) for m in members[:6]]
    root_hz = member_freqs[0]

    # Add pattern-category harmonic interval coupling if single-prime or pair
    if len(member_freqs) == 1:
        member_freqs = [root_hz, round(root_hz * 1.25, 2), round(root_hz * 1.5, 2)]
    elif "bipartite" in cat_blob or "entangled" in cat_blob or "bell" in cat_blob:
        couple = 1.0 + ((math.log(max(float(members[-1]), 2.0)) * alpha_inv) % 1.0)
        member_freqs.append(round(root_hz * couple, 2))

    weights = [1.0 / ((k + 1) ** 0.35) for k in range(len(member_freqs))]
    mode = (pat.get("category") if isinstance(pat, dict) else None) or "Prime Line"
    desc = f"{mode} | Primes={members[:6]} | Chord Hz={member_freqs}"
    return root_hz, member_freqs, weights, desc

def play_prime_harmonic_chord_async(p_val, duration_sec=0.36, pat=None, data=None, idx=None, is_enabled_fn=None):
    import io, math, struct, threading, wave
    if is_enabled_fn is not None and not is_enabled_fn():
        stop_prime_audio_immediately()
        return ""
    _, freqs, weights, desc = compute_pattern_prime_tone(p_val, pat=pat, data=data, idx=idx)

    def _worker():
        try:
            if is_enabled_fn is not None and not is_enabled_fn():
                stop_prime_audio_immediately()
                return
            sr = 22050
            n_samples = max(1, int(sr * duration_sec))
            attack = max(1, int(sr * 0.018))
            release = max(1, int(sr * 0.085))
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                frames = bytearray()
                w_norm = 0.78 / max(sum(weights), 1e-6)
                two_pi_sr = 2.0 * math.pi / sr
                for i in range(n_samples):
                    if i < attack:
                        env = i / float(attack)
                    elif i > n_samples - release:
                        env = max(0.0, (n_samples - i) / float(release))
                    else:
                        env = 1.0
                    sig = 0.0
                    for f_hz, wt in zip(freqs, weights):
                        sig += wt * math.sin(f_hz * two_pi_sr * i)
                    val = int(max(-32767, min(32767, sig * w_norm * env * 28000.0)))
                    frames.extend(struct.pack("<h", val))
                wf.writeframes(bytes(frames))
            if is_enabled_fn is not None and not is_enabled_fn():
                stop_prime_audio_immediately()
                return
            global _ACTIVE_WAV_REF
            import winsound
            _ACTIVE_WAV_REF = buf.getvalue()
            winsound.PlaySound(_ACTIVE_WAV_REF, winsound.SND_MEMORY | winsound.SND_ASYNC)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()
    return desc

_AUDIO_GAIN = 0.28

_ACTIVE_WAV_REF = None

def play_prime_notes_async(notes_info, is_enabled_fn=None):
    if not notes_info:
        return
    if is_enabled_fn is not None and not is_enabled_fn():
        stop_prime_audio_immediately()
        return
    gen_snap = _AUDIO_PLAY_GEN

    def _worker():
        try:
            import io, wave, winsound
            if gen_snap != _AUDIO_PLAY_GEN or (is_enabled_fn is not None and not is_enabled_fn()):
                return
            sr = 22050
            freqs = []
            for item in notes_info[:8]:
                f_val = _safe_float(item[2]) if isinstance(item, (list, tuple)) and len(item) >= 3 else _safe_float(item)
                if 20.0 < f_val < 4000.0:
                    freqs.append(max(110.0, min(f_val, 1760.0)))
            if not freqs:
                return

            if len(freqs) == 1:
                f_root = freqs[0]
                freqs = [f_root, f_root * 1.25, f_root * 1.5, f_root * 2.0]
                weights = [1.0, 0.55, 0.45, 0.25]
            else:
                weights = [1.0 / (1.0 + 0.18 * i) for i in range(len(freqs))]

            chord_dur = 0.46
            arp_step = 0.055
            total_dur = chord_dur + arp_step * len(freqs) + 0.10
            n_samples = int(sr * total_dur)
            t = np.arange(n_samples, dtype=np.float64) / sr
            sig = np.zeros(n_samples, dtype=np.float64)

            n_chord = int(sr * chord_dur)
            tc = t[:n_chord]
            env_c = np.minimum(tc / 0.025, 1.0) * np.exp(-2.2 * np.maximum(tc - 0.025, 0.0))
            for f, w in zip(freqs, weights):
                sig[:n_chord] += w * np.sin(2.0 * np.pi * f * tc) * env_c

            for idx_f, (f, w) in enumerate(zip(freqs, weights)):
                s0 = int((chord_dur - 0.03 + idx_f * arp_step) * sr)
                s1 = min(n_samples, s0 + int(0.20 * sr))
                if s1 > s0:
                    ta = np.arange(s1 - s0, dtype=np.float64) / sr
                    env_a = np.minimum(ta / 0.015, 1.0) * np.exp(-7.0 * ta)
                    sig[s0:s1] += (0.85 * w) * np.sin(2.0 * np.pi * f * ta) * env_a

            peak = float(np.max(np.abs(sig)))
            if peak > 1e-9:
                sig = (sig / peak) * max(_AUDIO_GAIN, 0.22)
            pcm = np.int16(np.clip(sig * 32767.0, -32767, 32767))

            mem_buf = io.BytesIO()
            with wave.open(mem_buf, 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())
            wav_bytes = mem_buf.getvalue()

            with _get_audio_lock():
                if gen_snap != _AUDIO_PLAY_GEN or (is_enabled_fn is not None and not is_enabled_fn()):
                    return
                _play_wav_bytes_windows(wav_bytes)
        except Exception as exc:
            print(f'[Sweep Audio Notice] {exc}')

    import threading as _th
    _th.Thread(target=_worker, daemon=True).start()


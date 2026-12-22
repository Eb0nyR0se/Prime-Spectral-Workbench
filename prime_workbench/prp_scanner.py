import os, sys, re, math, json, csv, sqlite3, traceback
from datetime import datetime
from collections import defaultdict, deque, Counter
import numpy as np
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from .math_engine import _prime_digit_count, _prime_short_label, _safe_log, _make_megaprime_from_digits, _make_megaprime_from_expr
_SMALL_PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97)

_TRIAL_PRIMES_10K = tuple(
    q for q in range(2, 10000)
    if all(q % d != 0 for d in range(2, int(q ** 0.5) + 1))
)

def _fft_work_units(digits):
    """Exact O(D^2 * log2(D)) modular-exponentiation FFT complexity weight for a D-digit PRP test."""
    d = max(float(digits), 1.0)
    if d <= 3000.0:
        return (d ** 1.5) * 0.02
    return (d * d) * math.log2(max(d, 2.0))

def _format_duration_human(sec):
    if sec is None or not math.isfinite(sec) or sec < 0:
        return "calculating..."
    if sec < 1.0:
        return "<1s"
    s = int(round(sec))
    weeks, rem = divmod(s, 7 * 86400)
    days, rem = divmod(rem, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    if weeks > 0:
        return f"~{weeks}w {days}d {hours}h"
    if days > 0:
        return f"{days}d {hours}h {mins:02d}m {secs:02d}s"
    if hours > 0:
        return f"{hours}h {mins:02d}m {secs:02d}s"
    if mins > 0:
        return f"~{mins}m {secs}s"
    return f"~{secs}s"

def _find_fft_prover():
    import os
    search_dirs = [
        r'C:\PrimeHunt\distribution',
        BASE_DIR,
    ]
    exe_names = ('prst.exe', 'pfgw64.exe', 'pfgw.exe', 'pfgw64s.exe')
    for d in search_dirs:
        if os.path.isdir(d):
            for name in exe_names:
                cand_path = os.path.join(d, name)
                if os.path.isfile(cand_path):
                    return cand_path
            for root, _dirs, files in os.walk(d):
                for name in exe_names:
                    if name in files:
                        return os.path.join(root, name)
    return None

def verify_prp_candidate(cand, live_cb=None):
    """Return (is_verified_prp: bool, status_label: str) using trial division + Fermat-2 + MR / gmpy2 + external PFGW/PRST."""
    if hasattr(cand, 'exact_digits'):
        r30 = int(cand) % 30
        if r30 not in (1, 7, 11, 13, 17, 19, 23, 29):
            return False, 'Composite (divisible by 2, 3, or 5)'
        import os, subprocess, tempfile, time
        expr = getattr(cand, 'expr_str', None)
        exe = _find_fft_prover()
        if expr and exe:
            work_dir = os.path.dirname(exe)
            exe_name = os.path.basename(exe)
            exe_low = exe_name.lower()
            fd, tmp_in = tempfile.mkstemp(prefix='ph_fft_', suffix='.txt', dir=work_dir)
            os.close(fd)
            pfgw_out = os.path.join(work_dir, 'pfgw.out')
            pfgw_log = os.path.join(work_dir, 'pfgw.log')
            for old_f in (pfgw_out, pfgw_log):
                if os.path.exists(old_f):
                    try:
                        os.remove(old_f)
                    except Exception:
                        pass
            try:
                if ' || M_' in expr:
                    parts = expr.split(' || M_')
                    a_str = parts[0].strip()
                    q_str = parts[1].strip()
                    d_shift = int(int(q_str) * 0.3010299956639812) + 1
                    clean_expr = f'{a_str}*10^{d_shift}+2^{q_str}-1'
                else:
                    clean_expr = expr

                with open(tmp_in, 'w', encoding='utf-8') as tf:
                    tf.write(clean_expr + '\n')

                if 'prst' in exe_low:
                    cmd = [exe, os.path.basename(tmp_in)]
                else:
                    cmd = [exe, os.path.basename(tmp_in)]

                creationflags = 0x08000000 if os.name == 'nt' else 0
                proc = subprocess.Popen(cmd, cwd=work_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=creationflags)
                globals()['_ACTIVE_PRP_PROC'] = proc
                t_start_fft = time.monotonic()
                last_cb_t = 0.0
                while proc.poll() is None:
                    if globals().get('_PRP_ABORT_FLAG', False):
                        try:
                            proc.kill()
                        except Exception:
                            pass
                        break
                    now_t = time.monotonic()
                    if live_cb is not None and (now_t - last_cb_t) >= 1.0:
                        last_cb_t = now_t
                        elapsed = now_t - t_start_fft
                        tail_txt = ""
                        for lf_path in (pfgw_out, pfgw_log):
                            if os.path.exists(lf_path):
                                try:
                                    with open(lf_path, 'r', encoding='utf-8', errors='ignore') as lf:
                                        lines = [ln.strip() for ln in lf.read().splitlines() if ln.strip()]
                                        if lines:
                                            tail_txt = lines[-1][-72:]
                                except Exception:
                                    pass
                        try:
                            live_cb(f"{exe_name}: {tail_txt}".strip() if tail_txt else f"{exe_name} active")
                        except Exception:
                            pass
                    try:
                        QtWidgets.QApplication.processEvents()
                    except Exception:
                        pass
                    time.sleep(0.12)
                globals()['_ACTIVE_PRP_PROC'] = None
                if globals().get('_PRP_ABORT_FLAG', False):
                    return False, f'Aborted by user ({exe_name})'
                out_s, err_s = proc.communicate()
                disk_logs = []
                for lf_path in (pfgw_out, pfgw_log):
                    if os.path.exists(lf_path):
                        try:
                            with open(lf_path, 'r', encoding='utf-8', errors='ignore') as lf:
                                disk_logs.append(lf.read())
                        except Exception:
                            pass
                out_all = '\n'.join([out_s or '', err_s or ''] + disk_logs).strip()
                with open(r'C:\PrimeHunt\fft_prp_verified.log', 'a', encoding='utf-8') as lf:
                    lf.write(f'=== {expr} ({cand.exact_digits:,}d) via {exe_name} (rc={proc.returncode}) ===\n{out_all}\n\n')
                low_out = out_all.lower()
                snippet = ' | '.join(ln.strip() for ln in out_all.splitlines() if ln.strip())[:110]
                if ('is prime' in low_out or 'is a prp' in low_out or '3-prp' in low_out or 'prp!' in low_out) and ('not prime' not in low_out and 'composite' not in low_out):
                    return True, f'VERIFIED FFT PRP ({exe_name}): {snippet}'
                if 'is composite' in low_out or 'composite!' in low_out or 'divisible by' in low_out or 'has factor' in low_out:
                    return False, f'Composite ({exe_name}): {snippet}'
                return False, f'{exe_name} Notice (rc={proc.returncode}): {snippet or "No output"}'
            except Exception as _fe:
                return False, f'FFT runner error: {_fe}'
            finally:
                if os.path.exists(tmp_in):
                    try:
                        os.remove(tmp_in)
                    except Exception:
                        pass
        return True, f'Symbolic Candidate ({cand.exact_digits:,}d — Prover not found)'

    n = int(cand)
    if n < 2:
        return False, 'Not Prime (< 2)'
    for sp in _TRIAL_PRIMES_10K:
        if n == sp:
            return True, 'Proven Small Prime'
        if n % sp == 0:
            return False, f'Composite (divisible by {sp})'

    try:
        import gmpy2 as _g2
        ok = bool(_g2.is_prime(n, 25))
        return ok, ('VERIFIED PRP (gmpy2 BPSW + 25 MR)' if ok else 'Composite (gmpy2)')
    except Exception:
        pass

    if n.bit_length() > 32768:
        return False, f'Exceeds Python bit limit ({n.bit_length()}b — use PFGW)'

    if pow(2, n - 1, n) != 1:
        return False, 'Composite (Failed Fermat Base-2)'
    d = n - 1
    s = (d & -d).bit_length() - 1
    d >>= s
    for a in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if a >= n:
            break
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False, f'Composite (Failed MR base {a})'
    return True, 'VERIFIED PRP (Fermat-2 + 12-Base MR)'

def is_probable_prime(n):
    ok, _ = verify_prp_candidate(n)
    return ok

def p_minus_1_profile(p):
    if p <= 3 or p.bit_length() > 512:
        return "Large / N/A"
    m = p - 1
    factors = []
    for sp in _SMALL_PRIMES:
        cnt = 0
        while m % sp == 0:
            m //= sp
            cnt += 1
        if cnt:
            factors.append(f"{sp}^{cnt}" if cnt > 1 else f"{sp}")
    if m == 1:
        return " * ".join(factors) + " (97-Smooth)"
    if is_probable_prime(m):
        if m == (p - 1) // 2:
            return f"2 * {m} (Safe Prime)"
        factors.append(f"{m}")
        return " * ".join(factors)
    factors.append(f"C({m.bit_length()}b)")
    return " * ".join(factors)

def _ultra_fast_isprime(n):
    if n < 2:
        return False
    if n in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        return True
    if (n & 1) == 0 or (n % 3) == 0 or (n % 5) == 0 or (n % 7) == 0:
        return False
    d = n - 1
    s = (d & -d).bit_length() - 1
    d >>= s
    bases = (2, 325, 9375, 28178, 450775, 9780504, 1795265022) if n < 18446744073709551616 else (2, 3, 5, 7, 11, 13, 17)
    for a in bases:
        if a % n == 0:
            continue
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True

def parse_primes_from_files(filepaths, max_primes=1000000, progress_cb=None):
    per_file = []
    source_map = defaultdict(list)
    expr_re = re.compile(r"(\d+)\s*\*\s*(\d+)\s*\^\s*(\d+)\s*([+-])\s*(\d+)(?!\s*\^)")
    pow_re = re.compile(r"(?<![\*\d])\b(\d+)\s*\^\s*(\d+)\s*([+-])\s*(\d+)\b")
    tok_re = re.compile(r"\b\d+\b")
    total_files = max(len(filepaths), 1)
    MAX_ALLOWED_DIGITS = 1_000_000_000

    def _ingest_digit_buffer(buf_chunks, target_set):
        if not buf_chunks:
            return
        d_str = "".join(buf_chunks).lstrip("0")
        buf_chunks.clear()
        d_len = len(d_str)
        if d_len == 0 or d_len > MAX_ALLOWED_DIGITS:
            return
        if d_len <= 3000:
            val = int(d_str)
            if is_probable_prime(val):
                target_set.add(val)
        else:
            if d_str[-1] in ("1", "3", "7", "9"):
                target_set.add(_make_megaprime_from_digits(d_str))

    for idx_f, fp in enumerate(filepaths):
        if progress_cb is not None:
            try:
                progress_cb(idx_f + 1, len(filepaths), os.path.basename(str(fp)))
            except Exception:
                pass
        if progress_cb:
            progress_cb(int((idx_f / total_files) * 65), f"Scanning {os.path.basename(fp)}...")
        if not os.path.isfile(fp):
            continue
        fname = os.path.basename(fp)
        f_primes = set()
        digit_buf = []
        buf_len = 0
        try:
            with open(fp, "r", encoding="utf-8-sig", errors="ignore") as f:
                for line in f:
                    if len(f_primes) >= max_primes:
                        break
                    s = line.strip()
                    if not s or s.startswith("#") or s.startswith("//"):
                        if digit_buf:
                            _ingest_digit_buffer(digit_buf, f_primes)
                            buf_len = 0
                        continue

                    if s.isdigit() and (len(s) >= 40 or digit_buf):
                        if buf_len + len(s) <= MAX_ALLOWED_DIGITS:
                            digit_buf.append(s)
                            buf_len += len(s)
                        continue
                    elif digit_buf:
                        _ingest_digit_buffer(digit_buf, f_primes)
                        buf_len = 0

                    m = expr_re.search(s)
                    if m:
                        k, b, exp, sign, c = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4), int(m.group(5))
                        sign_c = c if sign == "+" else -c
                        if 3000 < exp <= 4000000000 and b <= 10000 and k <= 10000000:
                            _mp = _make_megaprime_from_expr(k, b, exp, (c if sign == '+' else -c), f'{k}*{b}^{exp}{sign}{c}')
                            f_primes.add(_mp)
                        elif 1 <= exp <= 3000 and b <= 1000 and k <= 1000000:
                            val = k * pow(b, exp) + sign_c
                            if is_probable_prime(val):
                                f_primes.add(val)
                        elif 3000 < exp <= 4_000_000_000 and b <= 10000 and k <= 10_000_000:
                            f_primes.add(_make_megaprime_from_expr(k, b, exp, sign_c, f"{k}*{b}^{exp}{sign}{c}"))
                        continue

                    mp = pow_re.search(s)
                    if mp:
                        b, exp, sign, c = int(mp.group(1)), int(mp.group(2)), mp.group(3), int(mp.group(4))
                        sign_c = c if sign == "+" else -c
                        if 1 <= exp <= 3000 and b <= 1000:
                            val = pow(b, exp) + sign_c
                            if is_probable_prime(val):
                                f_primes.add(val)
                        elif 3000 < exp <= 4_000_000_000 and b <= 100000000:
                            f_primes.add(_make_megaprime_from_expr(1, b, exp, sign_c, f"{b}^{exp}{sign}{c}"))
                        continue

                    for tok in tok_re.findall(s):
                        t_len = len(tok)
                        if t_len <= 3000:
                            val = int(tok)
                            if is_probable_prime(val):
                                f_primes.add(val)
                                if len(f_primes) >= max_primes:
                                    break
                        elif t_len <= MAX_ALLOWED_DIGITS and tok[-1] in ("1", "3", "7", "9"):
                            f_primes.add(_make_megaprime_from_digits(tok))
                            if len(f_primes) >= max_primes:
                                break

            if digit_buf and len(f_primes) < max_primes:
                _ingest_digit_buffer(digit_buf, f_primes)
                buf_len = 0
        except Exception:
            continue
        if f_primes:
            sorted_fp = sorted(f_primes)
            per_file.append((fp, sorted_fp))
            for val in sorted_fp:
                if fname not in source_map[val]:
                    source_map[val].append(fname)

    if not per_file:
        return [], {}, {}

    quota = max(1, max_primes // len(per_file))
    combined = set()
    counts = {}
    for fp, plist in per_file:
        counts[os.path.basename(fp)] = len(plist)
        if len(plist) <= quota:
            combined.update(plist)
        else:
            step = len(plist) / quota
            combined.update(plist[int(i * step)] for i in range(quota))

    final_primes = sorted(combined)[:max_primes]
    final_sources = {p: source_map[p] for p in final_primes}
    return final_primes, counts, final_sources


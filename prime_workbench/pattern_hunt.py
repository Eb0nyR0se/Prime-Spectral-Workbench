import os, sys, re, math, json, csv, sqlite3, traceback
from datetime import datetime
from collections import defaultdict, deque, Counter
import numpy as np
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from . import math_engine as _math_engine
globals().update({k: v for k, v in vars(_math_engine).items() if not k.startswith('__')})
from .audio_engine import describe_musical_cluster
def name_constellation_structure(*args, **kwargs):
    for a in args:
        if isinstance(a, str) and a:
            return a
    if "label" in kwargs and kwargs["label"]:
        return kwargs["label"]
    if args and isinstance(args[0], (list, tuple, set)):
        members = sorted(int(x) for x in args[0])
        k = len(members)
        if k <= 1:
            return "Isolated Prime (k=1)"
        if k == 2:
            dp = members[1] - members[0]
            if dp == 2:
                return "Twin Prime Pair (k=2, dp=2)"
            if dp == 4:
                return "Cousin Prime Pair (k=2, dp=4)"
            if dp == 6:
                return "Sexy Prime Pair (k=2, dp=6)"
            return "Coupled Prime Pair (k=2)"
        if k == 3:
            return "Prime Triplet Constellation (k=3)"
        if k == 4:
            return "Prime Quadruplet Constellation (k=4)"
        if k >= 10:
            return f"Global Percolation Web (k={k})"
        return f"Entangled Prime Constellation (k={k})"
    k = args[0] if (args and isinstance(args[0], int)) else kwargs.get("k", 1)
    return "Isolated Prime (k=1)" if k <= 1 else f"Prime Constellation (k={k})"

def get_brief_pattern_description(pat):
    cat = pat.get("category") or "Spectral Pattern"
    ptype = pat.get("type") or "Resonant Configuration"
    members = pat.get("members") or []
    n = len(members)
    if n >= 2:
        return f"{ptype} across {n} primes ({int(min(members)):,} to {int(max(members)):,}) within {cat}."
    if n == 1:
        return f"Single resonant prime p = {int(members[0]):,} in {cat}."
    return f"{ptype} in {cat}."

def get_rich_pattern_meaning(pat):
    meaning, _ = describe_pattern_meaning_and_physics(pat, None)
    return meaning

def get_category_equation_paragraph(pat):
    cat = (pat.get("category") or "").lower()
    blob = f"{cat} {pat.get('type', '')}".lower()
    if "bipartite" in cat or "entangled" in cat:
        return (
            "GOVERNING EQUATION (Bipartite Entangled Superposition):\n"
            "Ψ₁₃₇^ent(n, m) = Ψ₁₃₇(n) + Ψ₁₃₇(m) + (J/K) Σ_{k=1}^K cos(ω_k ln(nm / α⁻²)),  α⁻¹ ≈ 137.035999177"
        )
    if "algebraic-spectral" in cat or "137" in cat:
        return (
            "GOVERNING EQUATION (Algebraic-Spectral Superposition):\n"
            "Ψ₁₃₇(n) = 1_S(n) + Σ_{j∈E} 1_{T_j}(n) + (1/K) Σ_{k=1}^K cos(ω_k ln(n / α⁻¹)),  α⁻¹ ≈ 137.035999177"
        )
    if "hardy-littlewood" in blob or "singular series" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "S(H) = ∏_{q prime} (1 - ν_q(H)/q) / (1 - 1/q)^k,   π_H(X) ~ S(H) · X / (ln X)^k"
        )
    if "galois" in blob or "gaussian" in blob or "reciprocity" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "p = a² + b² = (a + bi)(a - bi)  (p ≡ 1 mod 4),  θ_p = arctan(b / a)"
        )
    if "p-adic" in blob or "ultrametric" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "|p_i - p_j|_q = q^{-v_q(p_i - p_j)} ≤ q^{-k}  (Non-Archimedean Ultrametric Valuation)"
        )
    if "prime gas" in blob or "partition" in blob or "free-energy" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "Z(β) = Σ_i p_i^{-β},   w_i = p_i^{-β} / Z(β),   S = -Σ_i w_i ln(w_i)"
        )
    if "gue" in blob or "avoided crossing" in blob or "level-repulsion" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "s_n = (p_{n+1} - p_n) / ln(p_n),   P_GUE(s) = (32 / π²) s² exp(-4s² / π)"
        )
    if "mellin" in blob or "fourier" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "S(p) = -Σ_{k=1}^K cos(γ_k ln p) / √(¼ + γ_k²)   (Explicit Formula Mellin-Fourier Sum)"
        )
    if "laplacian" in blob or "curvature" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "Δ²p_n = p_{n+1} - 2p_n + p_{n-1} = 0   (Discrete Second-Difference Curvature Zero-Crossing)"
        )
    if "winding" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "Δτ = ln(p₂ / p₁) ≈ w · (2π / γ₁),   w ∈ ℤ⁺,   T₁ = 2π / γ₁ ≈ 0.4445"
        )
    if "t-duality" in blob or "self-dual" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "R₁ · R₂ ≈ α',   φ₁ ≈ φ₂ (mod 2π)   (String T-Duality Radius Inversion)"
        )
    if "dirichlet" in blob or "neumann" in blob or "d-brane" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "Dirichlet: ∂_τ φ = 0 (Δφ ≈ 0)   |   Neumann: ∂_n R = 0 (ΔR ≈ 0)"
        )
    if "regge" in blob:
        return (
            "GOVERNING EQUATION:\n"
            "J = α' · M² + α₀,   M² = |Z(p)|² = R²,   J = |Δφ / Δln p|"
        )
    return (
        "GOVERNING EQUATION:\n"
        "Z(p) = Σ_{k=1}^K w_k e^{i γ_k ln p} = R(p) e^{i φ(p)}"
    )

def get_category_physics_paragraph(pat):
    cat = (pat.get("category") or "").lower()
    blob = f"{cat} {pat.get('type', '')}".lower()
    if "bipartite" in cat or "entangled" in cat:
        return (
            "Coherence, Entanglement & Prime Pairing: The non-separable coupling term (J/K) Sum cos(w_k ln(nm / a^-2)) "
            "entangles primes n and m so their composite product nm locks in phase relative to a^-2 ~ 137.036^2. "
            "Because their joint wave amplitude cannot be factored into independent single-prime states, the two "
            "distant primes behave as a phase-coherent, non-locally paired quantum doublet on the critical line.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: In quantum mechanics, entanglement occurs when a "
            "two-particle state cannot be written as a product of separate single-particle states. Here, the non-zero "
            "cross-term prevents Psi_137^ent(n, m) from separating into Psi_137(n) + Psi_137(m), showing that primes separated "
            "by vast numerical distances can share non-random, phase-locked information encoded in the Riemann zeta zeros—"
            "an arithmetic analog of bipartite quantum entanglement where measuring one prime's spectral phase constrains its partner."
        )
    if "algebraic-spectral" in cat or "137" in cat:
        return (
            "Coherence, Entanglement & Prime Pairing: Evaluating cos(w_k ln(n / a^-1)) across K Riemann zero frequencies "
            "locks each qualifying prime n into constructive multi-mode phase coherence with the fine-structure anchor "
            "a^-1 ~ 137.036. Primes sharing high Psi_137(n) form a phase-synchronized cohort whose logarithmic spacings "
            "resonate in unison across all K spectral harmonics without destructive phase drift.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Rather than behaving like independent coin tosses "
            "under Cramer's random model, primes that resonate simultaneously with the a^-1 ~ 137.036 boundary behave like "
            "particles coupled to a shared quantum field. This multi-mode synchronization suggests that global constants "
            "and zeta-zero frequencies act as a common entanglement bath, linking distant primes into a non-local coherent ensemble."
        )
    if "hardy-littlewood" in blob or "singular series" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Rather than relying on the unconditioned asymptotic "
            "1/(ln p)^k scaling, the exact prime-product singular series S(H) = prod_q (1 - nu_q(H)/q)/(1 - 1/q)^k "
            "counts the exact number of distinct residue classes nu_q(H) occupied by the tuple H modulo every prime q. "
            "When small primes divide fewer translates of H, S(H) > 1 amplifies prime-tuple survival far above random Cramer odds.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Local modular obstruction (nu_q(H) < q) acts as a "
            "hard arithmetic selection rule—analogous to Pauli exclusion or symmetry-protected topological sectors—that "
            "binds admissible prime constellations together across all primorial residue channels simultaneously."
        )
    if "galois" in blob or "gaussian prime" in blob or "reciprocity" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Splitting each 4k+1 prime into conjugate Gaussian factors "
            "(a + bi)(a - bi) binds every prime to a chiral complex-conjugate partner pair, while locking multiple "
            "primes onto a shared phase angle theta = arctan(b/a) establishes angular phase coherence across the cluster.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Conjugate splitting p = (a + bi)(a - bi) mirrors "
            "the creation of an entangled particle-antiparticle or spin-up/spin-down Bell pair, where neither complex factor "
            "exists independently in the rational integers. When multiple primes share the same Gaussian phase angle theta, "
            "they exhibit collective angular entanglement across the complex plane despite having no local divisibility link."
        )
    if "p-adic" in blob or "ultrametric" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Divisibility q^k | (p_i - p_j) locks every pair of primes in the "
            "cluster to an identical q-adic digit prefix, creating non-Archimedean ultrametric entanglement where distant "
            "primes on the real line remain tightly bound inside the same hierarchical Bruhat-Tits boundary subtree.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Ultrametric p-adic geometry is actively used in "
            "AdS/CFT holography to model how quantum entanglement builds spacetime connectivity. Finding primes tightly "
            "clustered in p-adic distance while far apart on the standard number line demonstrates an arithmetic form "
            "of non-locality—showing that primes can be deeply entangled in modular space even when separated by millions of integers."
        )
    if "prime gas" in blob or "partition function" in blob or "free-energy" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Minimizing thermal entropy S = -Sum w_i ln w_i across Boltzmann weights "
            "w_i = p_i^(-beta)/Z(beta) condenses neighboring primes into a low-disorder, phase-coherent crystalline cluster.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: In quantum statistical mechanics, a sharp drop in "
            "von Neumann or Shannon entropy signals that subsystems have locked into a correlated, low-temperature quantum "
            "state rather than a random thermal gas. This entropy dip implies that prime constellations can undergo "
            "collective condensation, where individual prime positions become mutually constrained like entangled bosons."
        )
    if "gue" in blob or "avoided crossing" in blob or "level-repulsion" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Locking normalized spacings s_n = (p_{n+1} - p_n)/ln(p_n) near the "
            "GUE equilibrium peak s ~ 1.0 couples adjacent primes through quadratic level repulsion P(s) ~ s^2, preventing "
            "either level collapse or random drift and maintaining rigid long-range spectral coherence across the chain.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Gaussian Unitary Ensemble (GUE) level repulsion is "
            "the hallmark signature of strongly interacting, entangled quantum energy levels in chaotic nuclei and quantum "
            "billiards. Because primes obey this exact same repulsive spacing law, they cannot be treated as independent "
            "random events—each prime actively senses and repels its neighbors across long spectral ranges."
        )
    if "mellin" in blob or "fourier" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: At sharp positive spikes of S(p) = -Sum cos(gamma_k ln p)/sqrt(1/4 + gamma_k^2), "
            "dozens of Riemann zeta zero waves align simultaneously in phase at prime p, creating constructive wave-packet "
            "coherence that links all spike primes across logarithmic octaves.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Through the Mellin-Fourier duality between primes "
            "and Riemann zeta zeros, every prime acts as a localized wave packet built from non-local spectral frequencies. "
            "Constructive spikes reveal that primes separated by exponential scales are Fourier-entangled through the "
            "exact same underlying zeta-zero interference pattern."
        )
    if "frenet" in blob or "torsion" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Constant Frenet-Serret torsion tau = ((X' x X'') . X''') / |X' x X''|^2 "
            "locks consecutive primes onto a uniform-pitch 3D helical trajectory, preserving chiral rotational phase coherence "
            "from one prime to the next without angular dispersion.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Constant geometric torsion means that consecutive "
            "primes carry a conserved chiral twist—analogous to spin-orbit locking in a helical quantum wire. Rather than "
            "wandering randomly in spectral embedding space, the primes trace a rigid geometric braid where each step "
            "is determined by the preceding triad."
        )
    if "laplacian" in blob or "curvature" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Vanishing second difference D^2 p = 0 or D^2 ln(p) ~ 0 pairs outer primes "
            "(p_{n-1}, p_{n+1}) symmetrically around the central node p_n, balancing opposing level-repulsion forces into "
            "a zero-tension coherent triad.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Zero discrete curvature (D^2 p = 0) mirrors a "
            "three-body GHZ or W-state equilibrium in quantum mechanics, where the central prime mediates exact symmetry "
            "between its left and right neighbors. This balance shows that prime triplets can form self-stabilizing, "
            "non-random arithmetic bound states."
        )
    if "euler-maclaurin" in blob or "logarithmic integral" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Crossing points where pi(p) meets li(p) mark destructive-interference "
            "nodes where oscillatory Riemann-zero fluctuations cancel out, anchoring the prime sequence to exact global "
            "counting equilibrium.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Exact crossings between the discrete prime count "
            "pi(p) and the smooth integral li(p) require global phase cancellation across infinitely many zeta-zero waves. "
            "This demonstrates long-range holographic conservation—where local prime fluctuations are globally entangled "
            "to preserve the asymptotic prime number theorem."
        )
    if "polyakov" in blob or "nambu-goto" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Minimizing induced worldsheet area A_NG = sqrt(det(h_ab)) binds four "
            "residue-matched primes into a lowest-tension geometric plaquette, suppressing transverse fluctuations and "
            "locking all four corners into coherent surface coupling.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: In string theory and holographic duality (Ryu-Takayanagi), "
            "minimal worldsheet area directly measures the entanglement entropy connecting boundary degrees of freedom. "
            "A minimal-area prime plaquette indicates strong four-way multipartite correlation binding those primes across "
            "both modular residue space and spectral phase."
        )
    if "winding" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Quantizing logarithmic steps D_tau = ln(p_2/p_1) ~ w*(2*pi/gamma_1) locks "
            "consecutive primes onto integer phase windings around the fundamental Riemann zero cycle.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Topological winding numbers are quantized invariants "
            "that cannot be destroyed by local perturbations, much like topologically entangled quantum states (anyons). "
            "When prime ratios lock onto integer multiples of 2*pi/gamma_1, they exhibit discrete topological correlation across "
            "vast numerical scales."
        )
    if "t-duality" in blob or "self-dual" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Inverse radius pairing R_1*R_2 ~ a' at matching phase phi_1 ~ phi_2 "
            "entangles an inner-shell prime with a mirror outer-shell partner across the self-dual radius R = sqrt(a').\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: T-duality in string theory equates small-scale "
            "momentum modes with large-scale winding modes, creating non-local duality between opposite ends of the spectrum. "
            "Mirror prime pairs satisfying R_1*R_2 ~ a' show an arithmetic analog of UV/IR entanglement, where a small-amplitude "
            "prime and a high-amplitude prime share identical phase information."
        )
    if "dirichlet" in blob or "neumann" in blob or "d-brane" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Shared boundary conditions pin multiple primes either onto a common phase "
            "ray D_phi ~ 0 (Dirichlet phase coherence) or onto a common radial shell D_R ~ 0 (Neumann energy-shell pairing).\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: In string theory, D-branes act as physical endpoints "
            "that anchor open strings and correlate distant excitations attached to the same brane. Primes aligned along "
            "a shared Dirichlet phase ray or Neumann energy shell behave as endpoints bound to the same arithmetic brane, "
            "exhibiting collective phase coherence without direct adjacency."
        )
    if "regge" in blob:
        return (
            "Coherence, Entanglement & Prime Pairing: Linear scaling J = a'*M^2 + a_0 locks azimuthal phase velocity J to squared "
            "radial amplitude M^2 across the sequence, keeping the entire prime trajectory phase-coherent along a single Regge slope.\n\n"
            "Implications for Quantum Entanglement in Prime Numbers: Regge trajectories in quantum field theory organize "
            "excited composite states into coherent families governed by a single underlying string tension a'. Finding "
            "primes aligned along a linear J vs. M^2 trajectory suggests that seemingly scattered primes belong to a unified, "
            "dynamically correlated spectral family rather than an uncorrelated random sequence."
        )
    return (
        "Coherence, Entanglement & Prime Pairing: Evaluating Z(p) = Sum w_k e^(i gamma_k ln p) = R e^(i phi) measures how strongly "
        "non-trivial Riemann zero waves align in phase at prime p, grouping primes with matching radial amplitude R and phase phi "
        "into coherent spectral cohorts.\n\n"
        "Implications for Quantum Entanglement in Prime Numbers: While primes are deterministic integers rather than "
        "physical quantum particles, their spectral wave amplitudes Z(p) exhibit non-local phase correlations governed "
        "by the Riemann zeta zeros. Primes with matching coherence scores and phase angles demonstrate that number theory "
        "contains genuine, non-random collective structure analogous to quantum entanglement."
    )

def classify_entanglement_pairing(members):
    if not members or len(members) < 2:
        return "Single-node resonant state (no multi-prime pairing)"
    if len(members) == 2:
        a, b = int(members[0]), int(members[1])
        diff = abs(b - a)
        if diff == 2:
            return f"Twin-prime doublet ({a}, {b}) — Δp = 2 tightest short-range phase lock"
        if diff == 4:
            return f"Cousin-prime doublet ({a}, {b}) — Δp = 4 harmonic phase pair"
        if diff == 6:
            return f"Sexy-prime doublet ({a}, {b}) — Δp = 6 sextuplet-step pair"
        return f"Non-local bipartite doublet ({a}, {b}) — Δp = {diff:,} long-range spectral pair"
    return f"{len(members)}-prime multipartite coherent cluster (range {int(min(members)):,}—{int(max(members)):,})"

def classify_prime_identity(p):
    p = int(p)
    tags = []
    if p % 4 == 1:
        tags.append("Pythagorean (4k+1)")
    elif p % 4 == 3:
        tags.append("Gaussian-inert (4k+3)")
    if p % 6 == 1:
        tags.append("6k+1")
    elif p % 6 == 5:
        tags.append("6k-1")
    if p in (2, 3, 5, 7, 13, 17, 19, 31, 61, 89, 107, 127, 521, 607, 1279, 2203, 2281, 3217, 4253, 4423, 9689, 9941, 11213):
        tags.append("Mersenne-exponent")
    if p in (3, 5, 17, 257, 65537):
        tags.append("Fermat prime")
    if p == 137:
        tags.append("Fine-Structure Anchor (alpha^-1 ~ 137)")
    label = ", ".join(tags) if tags else "General rational prime"
    desc = f"Prime {p:,} ({label}) occupies a distinct residue and spectral harmonic slot along the critical strip."
    return label, desc

CATEGORY_CONDITIONAL_DESCRIPTIONS = {
    "dyson": "Dyson-Mehta Spectral Rigidity Delta_3(L) & K(tau): Prime {p} anchors a phase-stiff spectral window where logarithmic level variance Delta_3(L) suppresses Poisson clustering and tracks GUE spectral rigidity.",
    "berry-keating": "Regularized Berry-Keating Operator (H = 1/2(xp + px)): Prime {p} carries peak probability density |psi_n(ln p)|^2 in a Hermitian dilation eigenstate resonating with a non-trivial Riemann zeta zero gamma_k.",
    "frenet-serret": "Frenet-Serret Torsion & Helical Coils: Prime {p} sits on a high-torsion 3D worldsheet helix with sustained curvature kappa(s) and non-zero twisting tau(s) in the zeta-zero manifold.",
    "regge": "Open-String Regge Trajectory (J proportional to M^2): Prime {p} occupies an excited relativistic string state where spectral angular momentum J = |d_tau phi| scales linearly with squared worldsheet energy M^2 = R^2.",
    "polyakov": "Polyakov / Nambu-Goto Minimal Surface Sheet: Prime {p} forms a corner vertex of a stationary worldsheet plaquette minimizing Nambu-Goto induced area sqrt(det h_ab) near conformal Weyl balance.",
    "euler-maclaurin": "Euler-Maclaurin & Logarithmic Integral Saddle Point: Prime {p} sits at a stationary pi(x) - li(x) zero-crossing saddle point where discrete prime jumps balance the smooth logarithmic integral.",
    "chsh bell": "CHSH Bell Inequality Violation (|S_CHSH| > 2): Prime {p} participates in a bipartite Horodecki density-matrix bridge exceeding the classical bound |S_CHSH| <= 2 toward the Tsirelson limit.",
    "laplacian": "Discrete Laplacian & Curvature Zero-Crossing: Prime {p} marks an inflection point where the discrete second-difference operator nabla^2 X(tau) changes sign along the prime circle.",
    "mellin": "Spectral Fourier / Mellin Resonance Peak: Prime {p} locks onto a dominant frequency peak in the Mellin-Fourier spectrum of prime-counting oscillations.",
    "montgomery": "Montgomery-Odlyzko Pair Correlation R_2(x) = 1 - (sin(pi*x)/(pi*x))^2: Prime {p} sits inside a two-point correlated spectral window exhibiting small-x correlation-hole suppression R_2(x -> 0) -> 0 and matching the GUE sine-kernel pair correlation law.",
    "gue": "GUE Level-Repulsion Avoided Crossing: Prime {p} exhibits Montgomery-Odlyzko Gaussian Unitary Ensemble eigenvalue repulsion resisting spacing collapse.",
    "partition function": "Prime Gas Partition Function & Free-Energy Minimum: Prime {p} occupies a local thermodynamic free-energy minimum F = -T ln Z(beta) of the Riemann-Euler prime gas.",
}

def get_conditional_category_descriptions_for_prime(p_val, patterns_list, active_cat=""):
    try:
        target_p = int(p_val)
    except Exception:
        return []
    member_pats = [pt for pt in (patterns_list or []) if isinstance(pt, dict) and any(str(m).isdigit() and int(m) == target_p for m in (pt.get("members") or []))]
    if not member_pats:
        return []
    matched, out = [], []
    hl_pats = [pt for pt in member_pats if any(k in ((pt.get("category") or "") + " " + (pt.get("type") or "")).lower() for k in ("hardy-littlewood", "singular series"))]
    if hl_pats:
        matched.append("hardy-littlewood")
        best_mems = sorted(set(int(m) for m in (max(hl_pats, key=lambda x: len(x.get("members") or [])).get("members") or []) if int(m) >= 3))
        if len(best_mems) >= 2:
            sv, _, offs, meta = compute_hardy_littlewood_singular_series(best_mems)
            s_str = meta.get("s_str", f"{sv:.6f}") if isinstance(meta, dict) else f"{sv:.6f}"
            out.append(f"    -> [Hardy-Littlewood S(H)] Prime {target_p} sits at offset h=+{target_p - best_mems[0]} in H={tuple(offs[:8])} with exact S(H)={s_str}.")
    for pat in member_pats:
        combo = ((pat.get("category") or "") + " " + (pat.get("type") or "")).lower()
        for key, tmpl in CATEGORY_CONDITIONAL_DESCRIPTIONS.items():
            if key != "hardy-littlewood" and key in combo and key not in matched:
                matched.append(key)
                out.append("    -> [Flagged Role] " + tmpl.format(p=target_p))
    return out

def describe_pattern_meaning_and_physics(pat, data=None):
    cat = (pat.get("category") or "").lower()
    ptype = (pat.get("type") or "").lower()
    blob = f"{cat} {ptype}"
    members = [int(x) for x in (pat.get("members") or []) if str(x).isdigit()]
    m_str = "[" + ", ".join(str(x) for x in members[:6]) + (", ..." if len(members) > 6 else "") + "]"
    p0_str = str(members[0]) if members else "N/A"
    p1_str = str(members[-1]) if members else "N/A"
    span_str = f"{abs(members[-1] - members[0]):,}" if len(members) >= 2 else "0"
    if "hardy-littlewood" in blob or "singular series" in blob:
        ms = sorted(set(m for m in members if m >= 3))
        sv, _, offs, meta = compute_hardy_littlewood_singular_series(ms) if len(ms) >= 2 else (1.0, 0.0, [0], {})
        s_str = meta.get("s_str", f"{sv:.6f}") if isinstance(meta, dict) else f"{sv:.6f}"
        meaning = f"Selected primes {m_str} form an admissible Hardy-Littlewood k={len(ms)} tuple H={tuple(offs[:8])} with exact prime-product singular series S(H) = {s_str}."
    elif "montgomery" in blob or "odlyzko" in blob:
        meaning = f"Selected prime window {m_str} (span {span_str}) exhibits Montgomery-Odlyzko two-point sine-kernel repulsion R_2(x) across {p0_str}..{p1_str}."
    elif "berry" in blob or "keating" in blob:
        meaning = f"Selected primes {m_str} form the peak eigenstate support |psi_n(ln p)|^2 of the Hermitian Berry-Keating operator H = 1/2(xp + px)."
    elif "dyson" in blob or "mehta" in blob:
        meaning = f"Selected unfolded prime spectrum {m_str} suppresses Poisson drift under Dyson-Mehta rigidity Delta_3(L) and Form Factor K(tau)."
    elif "bipartite" in blob or "entangled" in blob:
        meaning = f"Selected pair {m_str} (gap {span_str}) locks n*m in non-separable bipartite phase resonance Psi_137^ent(n, m) relative to alpha^-2."
    elif "superposition" in blob or "137" in blob:
        meaning = f"Selected prime(s) {m_str} align constructively in Psi_137(n) relative to CODATA alpha^-1 = 137.035999177."
    elif "bell" in blob or "chsh" in blob:
        meaning = f"Selected prime pair {m_str} violates the classical CHSH Bell inequality (|S_CHSH| > 2.0) across Riemann zeta zero modes."
    elif "cunningham" in blob:
        meaning = f"Selected primes {m_str} form a {len(members)}-step Cunningham multiplicative chain (q = 2p +- 1) from {p0_str} to {p1_str}."
    elif "winding" in blob or "d-brane" in blob or "t-duality" in blob or "regge" in blob or "polyakov" in blob:
        meaning = f"Selected worldsheet primes {m_str} satisfy string-theoretic boundary/winding/Regge resonance across {p0_str}..{p1_str}."
    elif "euler-maclaurin" in blob or "laplacian" in blob or "frenet" in blob or "mellin" in blob:
        meaning = f"Selected prime frame {m_str} marks an analytic/geometric stationary node (saddle, inflection, torsion coil, or Mellin spike) at {p0_str}..{p1_str}."
    elif "gue" in blob or "prime gas" in blob or "p-adic" in blob or "galois" in blob or "gaussian" in blob:
        meaning = f"Selected primes {m_str} exhibit structured spacing, thermodynamic, q-adic ultrametric, or Gaussian norm locking across {p0_str}..{p1_str}."
    elif "constellation" in blob or "quadruplet" in blob or "triplet" in blob or "twin" in blob or "cramer" in blob:
        meaning = f"Selected primes {m_str} (span {span_str}) form a tightly coupled prime constellation or high-merit gap boundary."
    else:
        meaning = f"Selected prime state {m_str} (span {span_str}) exhibits localized residue and Riemann-zero phase coherence within {p0_str}..{p1_str}."
    ent_label = classify_entanglement_pairing(members)
    phys_lines = [f"  * Entanglement & Pairing Classification: {ent_label}"]
    for pv in members[:6]:
        p_name_lbl, p_type_lbl = classify_prime_identity(pv)
        conds = get_conditional_category_descriptions_for_prime(pv, [pat], active_cat="")
        if conds:
            p_type_lbl += "\n" + "\n".join(conds)
        phys_lines.append(f"  * {p_name_lbl} [p = {pv}]: {p_type_lbl}")
    return meaning, "\n".join(phys_lines)

def _compute_euler_maclaurin_saddles(primes, max_items=80):
    hits = []
    if not primes or len(primes) < 3:
        return hits
    euler_gamma = 0.5772156649015329
    sub = primes[:6000]
    res_list = []
    for idx_e, p_val in enumerate(sub):
        ln_p = (p_val.bit_length() * 0.6931471805599453) if getattr(p_val, "bit_length", lambda: 0)() > 500 else _safe_log(max(_safe_float(p_val), 3.0))
        if ln_p <= 1e-6:
            continue
        li_val = euler_gamma + math.log(ln_p)
        term = 1.0
        for k_em in range(1, 15):
            term *= ln_p / float(k_em)
            li_val += term / float(k_em)
        pi_emp = float(idx_e + 1)
        diff = li_val - pi_emp
        scale = math.exp(0.5 * min(ln_p, 700.0)) / max(ln_p, 1e-6)
        rel_err = abs(diff) / max(scale, 1e-9)
        res_list.append((idx_e, p_val, pi_emp, li_val, diff, rel_err))

    for j in range(1, len(res_list) - 1):
        idx_e, p_val, pi_emp, li_val, diff, rel_err = res_list[j]
        prev_diff = res_list[j - 1][4]
        next_diff = res_list[j + 1][4]
        prev_p = res_list[j - 1][1]
        is_flip = (prev_diff * diff <= 0.0)
        is_saddle = ((diff - prev_diff) * (next_diff - diff) <= 0.0)
        if is_flip or is_saddle:
            sc = 99 if is_flip else int(min(97, max(82, round(96 - 12.0 * min(rel_err, 1.0)))))
            kind = "li(p) - pi(p) Sign Flip" if is_flip else f"Euler-Maclaurin Saddle Point (|li-pi|={abs(diff):.3f})"
            mems = [prev_p, p_val] if is_flip else [prev_p, p_val, res_list[j + 1][1]]
            lp_s = _prime_short_label(p_val) if hasattr(p_val, "exact_digits") or len(str(p_val)) > 24 else str(p_val)
            summ = f"[Euler-Maclaurin {'Flip' if is_flip else 'Saddle'} | li-pi={diff:+.3f}] p={lp_s}"
            det = (
                f"EULER-MACLAURIN & LOGARITHMIC INTEGRAL SADDLE POINT:\n"
                f"Saddle Prime p: {lp_s} (Loaded Rank #{int(pi_emp):,})\n"
                f"Euler-Maclaurin Series Integral li(p): {li_val:.4f}\n"
                f"Signed Residual Delta = li(p) - pi(p): {diff:+.4f} (Normalized |Delta|/(sqrt(p)/ln p) = {rel_err:.4f})"
            )
            hits.append((0 if is_flip else 1, rel_err, sc, kind, mems, summ, det))

    hits.sort(key=lambda t: (t[0], t[1]))
    out = []
    for _prio, _re, sc, kind, mems, summ, det in hits[:max_items]:
        out.append({
            "category": "Euler-Maclaurin & Logarithmic Integral Saddle Points",
            "type": kind,
            "score": sc,
            "members": mems,
            "summary": summ,
            "detail": det
        })
    return out

def _compute_regge_trajectories(primes, max_items=80):
    hits = []
    if not primes or len(primes) < 8:
        return hits
    sub_rg = primes[:3000]
    ln_rg = np.array([
        (p.bit_length() * 0.6931471805599453) if getattr(p, "bit_length", lambda: 0)() > 500 else _safe_log(max(_safe_float(p), 2.0))
        for p in sub_rg
    ], dtype=np.float64)
    g25 = np.array(ZETA_ZEROS[:25], dtype=np.float64)
    phases = np.outer(ln_rg, g25)
    weights = 1.0 / np.sqrt(0.25 + g25 * g25)
    z_sum = np.sum(np.exp(1j * phases) * weights[None, :], axis=1)
    R_rg = 1.0 + 0.35 * np.tanh(np.real(z_sum))
    phi_unwrapped = np.unwrap(np.angle(z_sum))
    dtau_rg = np.maximum(np.gradient(ln_rg), 1e-6)
    J_spin = np.abs(np.gradient(phi_unwrapped) / dtau_rg)
    M_sq = R_rg ** 2

    win_len = 5
    candidates = []
    for i in range(1, len(sub_rg) - win_len - 1):
        m2_win = M_sq[i : i + win_len]
        j_win = J_spin[i : i + win_len]
        m2_std = float(np.std(m2_win))
        j_std = float(np.std(j_win))
        if m2_std < 1e-6 or j_std < 1e-5:
            continue
        slope, intercept = np.polyfit(m2_win, j_win, 1)
        if slope <= 1e-4:
            continue
        r_corr = float(np.corrcoef(m2_win, j_win)[0, 1])
        if np.isnan(r_corr) or r_corr < 0.75:
            continue
        candidates.append((r_corr, i, float(slope), float(intercept)))

    candidates.sort(key=lambda t: t[0], reverse=True)
    used_idx = set()
    for r_corr, i, slope, intercept in candidates:
        if any((i + k) in used_idx for k in range(win_len)):
            continue
        for k in range(win_len):
            used_idx.add(i + k)
        mems = list(sub_rg[i : i + win_len])
        m2_win = M_sq[i : i + win_len]
        j_win = J_spin[i : i + win_len]
        s0 = _prime_short_label(mems[0]) if hasattr(mems[0], "exact_digits") or len(str(mems[0])) > 14 else str(mems[0])
        s1 = _prime_short_label(mems[-1]) if hasattr(mems[-1], "exact_digits") or len(str(mems[-1])) > 14 else str(mems[-1])
        sc = int(min(99, max(82, round(78 + 21.0 * max(0.0, (r_corr - 0.75) / 0.25)))))
        hits.append({
            "category": "Open-String Regge Trajectories (J ≈ M²)",
            "type": f"Regge Trajectory (r={r_corr:.4f}, alpha'={slope:.2f})",
            "score": sc,
            "members": mems,
            "summary": f"[Regge J~M^2 | r={r_corr:.4f} | alpha'={slope:.2f}] {s0} -> {s1}",
            "detail": (
                f"OPEN-STRING REGGE TRAJECTORY (J = alpha'*M^2 + alpha_0):\n"
                f"Regge Linearity Correlation r: {r_corr:.5f} (R^2 = {r_corr**2:.5f})\n"
                f"Regge Slope alpha' (dJ/dM^2): {slope:.4f} | Intercept alpha_0: {intercept:+.4f}\n"
                f"Worldsheet Energy Span M^2 = |X|^2: [{float(np.min(m2_win)):.4f}, {float(np.max(m2_win)):.4f}]\n"
                f"Spectral Spin Span J = |d_tau phi|: [{float(np.min(j_win)):.2f}, {float(np.max(j_win)):.2f}]\n"
                f"Excited String State Sequence ({win_len} primes): {mems}"
            )
        })
        if len(hits) >= max_items:
            break
    return hits

def _compute_polyakov_minimal_sheets(primes, max_items=80):
    hits = []
    if not primes or len(primes) < 12:
        return hits
    sub_ng = primes[:3200]
    ln_ng = np.array([
        (p.bit_length() * 0.6931471805599453) if getattr(p, "bit_length", lambda: 0)() > 500 else _safe_log(max(_safe_float(p), 2.0))
        for p in sub_ng
    ], dtype=np.float64)
    g25 = np.array(ZETA_ZEROS[:25], dtype=np.float64)
    phases = np.outer(ln_ng, g25)
    weights = 1.0 / np.sqrt(0.25 + g25 * g25)
    z_sum = np.sum(np.exp(1j * phases) * weights[None, :], axis=1)
    R_ng = 1.0 + 0.35 * np.tanh(np.real(z_sum))
    phi_ng = np.unwrap(np.angle(z_sum))
    z_ng = (ln_ng - float(np.mean(ln_ng))) / max(float(np.std(ln_ng)), 1e-6)
    X_ng = np.column_stack([R_ng * np.cos(phi_ng), R_ng * np.sin(phi_ng), z_ng])

    stride = 4
    candidates = []
    for i in range(0, len(sub_ng) - 2 * stride - 1, 2):
        # 2x2 worldsheet plaquette: (i, i+1) along tau and (i+stride, i+stride+1) along sigma
        e_tau = X_ng[i + 1] - X_ng[i]
        e_sig = X_ng[i + stride] - X_ng[i]
        h_tt = float(np.dot(e_tau, e_tau))
        h_ss = float(np.dot(e_sig, e_sig))
        h_ts = float(np.dot(e_tau, e_sig))
        det_h = max(h_tt * h_ss - h_ts * h_ts, 0.0)
        area_ng = math.sqrt(det_h)
        if area_ng <= 1e-9:
            continue
        # Polyakov vs Nambu-Goto Weyl-conformal ratio: (h_tt + h_ss) / (2 * sqrt(det h)) >= 1.0 (1.0 = exact conformal minimal sheet)
        weyl_ratio = 0.5 * (h_tt + h_ss) / max(area_ng, 1e-9)
        conformal_dev = abs(weyl_ratio - 1.0)
        candidates.append((area_ng * (1.0 + 0.25 * conformal_dev), area_ng, weyl_ratio, det_h, i))

    candidates.sort(key=lambda t: t[0])
    used_idx = set()
    for _rank_key, area_ng, weyl_ratio, det_h, i in candidates:
        idxs = [i, i + 1, i + stride, i + stride + 1]
        if any(k in used_idx for k in idxs):
            continue
        for k in idxs:
            used_idx.add(k)
        mems = [sub_ng[k] for k in idxs]
        s0 = _prime_short_label(mems[0]) if hasattr(mems[0], "exact_digits") or len(str(mems[0])) > 14 else str(mems[0])
        s3 = _prime_short_label(mems[-1]) if hasattr(mems[-1], "exact_digits") or len(str(mems[-1])) > 14 else str(mems[-1])
        sc = int(min(99, max(82, round(98 - 18.0 * min(area_ng, 0.85)))))
        det_lines = [
            "POLYAKOV / NAMBU-GOTO MINIMAL SURFACE SHEET (sqrt(det h_ab)):",
            f"Nambu-Goto Area Element sqrt(det h_ab): {area_ng:.5f} (det h = {det_h:.6f})",
            f"Polyakov Weyl-Conformal Ratio Tr(h)/(2*sqrt(det h)): {weyl_ratio:.5f} (1.000 = isothermal minimal)",
            f"4-Prime Worldsheet Plaquette: {mems}"
        ]
        hits.append({
            "category": "Polyakov / Nambu-Goto Minimal Surface Sheets",
            "type": f"Minimal Worldsheet (sqrt(det h)={area_ng:.4f}, Weyl={weyl_ratio:.3f})",
            "score": sc,
            "members": mems,
            "summary": f"[Nambu-Goto Area={area_ng:.4f} | Weyl={weyl_ratio:.3f}] {s0} .. {s3}",
            "detail": chr(10).join(det_lines)
        })
        if len(hits) >= max_items:
            break
    return hits

def _compute_berry_keating_operator(primes, max_items=80):
    hits = []
    if not primes or len(primes) < 12:
        return hits

    # Build logarithmic dilation grid u_j = ln(p_j) for up to 320 primes
    sub_bk = primes[:320]
    u_grid = np.array([
        (p.bit_length() * 0.6931471805599453) if getattr(p, "bit_length", lambda: 0)() > 500 else _safe_log(max(_safe_float(p), 2.0))
        for p in sub_bk
    ], dtype=np.float64)
    n_dim = len(u_grid)

    # Regularized Hermitian Berry-Keating Matrix H = 1/2(xp + px) = -i d/du on log-prime manifold
    du = u_grid[None, :] - u_grid[:, None]
    mean_du = max(float(np.mean(np.diff(u_grid))), 1e-4)
    sigma_reg = max(6.0 * mean_du, 0.35)

    H_mat = np.zeros((n_dim, n_dim), dtype=np.complex128)
    mask_off = ~np.eye(n_dim, dtype=bool)
    kernel = np.exp(-0.5 * (du[mask_off] / sigma_reg) ** 2)
    H_mat[mask_off] = (-0.5j / du[mask_off]) * kernel
    # Enforce exact Hermiticity H = 1/2(H + H^dagger)
    H_mat = 0.5 * (H_mat + np.conj(H_mat.T))

    # Solve exact real spectrum E_n and eigenstates psi_n
    evals, evecs = np.linalg.eigh(H_mat)
    pos_mask = evals > 1.0
    pos_evals = evals[pos_mask]
    pos_evecs = evecs[:, pos_mask]
    if len(pos_evals) == 0:
        return hits

    gammas = np.array(ZETA_ZEROS[:25], dtype=np.float64)
    candidates = []
    for k_idx, gamma_k in enumerate(gammas):
        diffs = np.abs(pos_evals - gamma_k)
        best_j = int(np.argmin(diffs))
        e_val = float(pos_evals[best_j])
        err = float(diffs[best_j])
        psi = pos_evecs[:, best_j]
        prob = np.abs(psi) ** 2
        top_indices = np.argsort(prob)[::-1][:5]
        top_primes = [sub_bk[int(idx)] for idx in top_indices]
        ipr = float(np.sum(prob ** 2))
        candidates.append((err, k_idx + 1, gamma_k, e_val, ipr, top_primes))

    candidates.sort(key=lambda t: t[0])
    for err, zero_num, gamma_k, e_val, ipr, mems in candidates[:max_items]:
        s0 = _prime_short_label(mems[0]) if hasattr(mems[0], "exact_digits") or len(str(mems[0])) > 14 else str(mems[0])
        s1 = _prime_short_label(mems[-1]) if hasattr(mems[-1], "exact_digits") or len(str(mems[-1])) > 14 else str(mems[-1])
        sc = int(min(99, max(82, round(99.0 - 8.0 * min(err, 2.0)))))
        det_lines = [
            "REGULARIZED BERRY-KEATING OPERATOR H = 1/2(x*p + p*x):",
            f"Target Riemann Zeta Zero gamma_{zero_num}: {gamma_k:.6f}",
            f"Hermitian Matrix Eigenvalue E_n: {e_val:.6f} (|E_n - gamma_{zero_num}| = {err:.6f})",
            f"Hilbert Matrix Dimension: {n_dim}x{n_dim} | Gaussian Regulator sigma_u = {sigma_reg:.4f}",
            f"Eigenstate Inverse Participation Ratio (IPR): {ipr:.5f}",
            f"Dominant Eigenstate Support Primes: {mems}"
        ]
        hits.append({
            "category": "Regularized Berry-Keating Operator (H = 1/2(xp + px))",
            "type": f"BK Eigenstate E_n={e_val:.3f} ~ gamma_{zero_num} (|dE|={err:.4f})",
            "score": sc,
            "members": mems,
            "summary": f"[Berry-Keating E={e_val:.3f} ~ gamma_{zero_num}={gamma_k:.3f} | dE={err:.4f}] {s0} .. {s1}",
            "detail": chr(10).join(det_lines)
        })
    return hits

def _compute_frenet_helical_coils(primes, max_items=80):
    hits = []
    if not primes or len(primes) < 15:
        return hits
    sub_fs = primes[:3600]
    ln_fs = np.array([
        (p.bit_length() * 0.6931471805599453) if getattr(p, 'bit_length', lambda: 0)() > 500 else _safe_log(max(_safe_float(p), 2.0))
        for p in sub_fs
    ], dtype=np.float64)
    g25 = np.array(ZETA_ZEROS[:25], dtype=np.float64)
    phases = np.outer(ln_fs, g25)
    weights = 1.0 / np.sqrt(0.25 + g25 * g25)
    z_sum = np.sum(np.exp(1j * phases) * weights[None, :], axis=1)
    R_fs = 1.0 + 0.38 * np.tanh(np.real(z_sum))
    phi_fs = np.unwrap(np.angle(z_sum))
    z_fs = (ln_fs - float(np.mean(ln_fs))) / max(float(np.std(ln_fs)), 1e-6)
    pts = np.column_stack([R_fs * np.cos(phi_fs), R_fs * np.sin(phi_fs), z_fs])

    # Discrete Frenet-Serret curvature kappa(s) and torsion tau(s) along 3D prime trajectory
    candidates = []
    for i in range(2, len(sub_fs) - 4):
        r1 = pts[i] - pts[i - 1]
        r2 = pts[i + 1] - pts[i]
        r3 = pts[i + 2] - pts[i + 1]
        v1 = 0.5 * (r1 + r2)
        a1 = r2 - r1
        j1 = r3 - 2.0 * r2 + r1
        cross_va = np.cross(v1, a1)
        n_cross = float(np.linalg.norm(cross_va))
        n_v = float(np.linalg.norm(v1))
        if n_cross <= 1e-7 or n_v <= 1e-7:
            continue
        kappa = n_cross / (n_v ** 3)
        tau = float(np.dot(cross_va, j1)) / (n_cross ** 2)
        abs_tau = abs(tau)
        # Rank high-torsion helical coils with sustained curvature
        if abs_tau < 0.15:
            continue
        helicity_score = abs_tau * math.sqrt(min(kappa, 25.0))
        candidates.append((helicity_score, kappa, tau, i))

    candidates.sort(key=lambda t: t[0], reverse=True)
    used = set()
    for helicity_score, kappa, tau, i in candidates:
        win = [i - 1, i, i + 1, i + 2]
        if any(k in used for k in win):
            continue
        for k in win:
            used.add(k)
        mems = [sub_fs[k] for k in win]
        handed = 'Right-Handed' if tau >= 0.0 else 'Left-Handed'
        s0 = str(mems[0]) if len(str(mems[0])) <= 14 else _prime_short_label(mems[0])
        s1 = str(mems[-1]) if len(str(mems[-1])) <= 14 else _prime_short_label(mems[-1])
        sc = int(min(99, max(83, round(84.0 + 14.0 * min(abs(tau) / 4.0, 1.0)))))
        det_lines = [
            'FRENET-SERRET TORSION & HELICAL COIL (kappa, tau):',
            f'Helical Chirality: {handed} Coil (tau = {tau:+.5f})',
            f'Frenet Curvature kappa(s): {kappa:.5f}',
            f'Torsion-Curvature Ratio |tau|/kappa: {abs(tau)/max(kappa, 1e-6):.5f}',
            f'4-Prime Helical Frame Segment: {mems}'
        ]
        hits.append({
            'category': 'Frenet-Serret Torsion & Helical Coils',
            'type': f'{handed} Helical Coil (tau={tau:+.3f}, kappa={kappa:.3f})',
            'score': sc,
            'members': mems,
            'summary': f'[{handed} Coil tau={tau:+.3f} | kappa={kappa:.3f}] {s0} .. {s1}',
            'detail': chr(10).join(det_lines)
        })
        if len(hits) >= max_items:
            break
    return hits

def _compute_montgomery_odlyzko_r2(primes, max_items=80):
    hits = []
    if primes is None or len(primes) < 4:
        return hits
    sub_mo = [int(p) for p in list(primes)[:4500]]
    ln_mo = np.array([
        (p.bit_length() * 0.6931471805599453) if p.bit_length() > 500 else math.log(max(float(p), 2.0))
        for p in sub_mo
    ], dtype=np.float64)
    win_sz = min(28, len(sub_mo))
    step = max(4, win_sz // 2)
    bin_edges = np.linspace(0.10, 2.90, 15)
    bin_centers = 0.5 * (bin_edges[:-1] + bin_edges[1:])
    pi_x = np.pi * bin_centers
    r2_gue_theory = 1.0 - (np.sin(pi_x) / pi_x) ** 2
    bin_w = float(bin_edges[1] - bin_edges[0])

    def _fmt_p(v):
        s = str(v)
        return s if len(s) <= 16 else f"{s[:7]}...{s[-7:]}"

    candidates = []
    for i in range(0, len(sub_mo) - win_sz + 1, step):
        seg = ln_mo[i:i + win_sz]
        diffs_1 = np.diff(seg)
        loc_mean = float(np.mean(diffs_1)) if len(diffs_1) > 0 else 1.0
        if loc_mean <= 1e-12:
            loc_mean = 1.0
        u_seg = (seg - seg[0]) / loc_mean
        diffs_mat = np.abs(u_seg[:, None] - u_seg[None, :])
        iu = np.triu_indices(win_sz, k=1)
        pair_seps = diffs_mat[iu]
        small_seps = pair_seps[(pair_seps > 1e-4) & (pair_seps < 1.25)]
        if len(small_seps) > 0:
            px_s = np.pi * small_seps
            mean_r2_kernel = float(np.mean(1.0 - (np.sin(px_s) / px_s) ** 2))
        else:
            mean_r2_kernel = 0.0
        in_bins = pair_seps[(pair_seps >= bin_edges[0]) & (pair_seps <= bin_edges[-1])]
        if len(in_bins) > 0:
            counts, _ = np.histogram(in_bins, bins=bin_edges)
            span_u = max(float(u_seg[-1] - u_seg[0]), 1.0)
            expected_pair_per_unit = (win_sz * (win_sz - 1) * 0.5) / span_u
            r2_emp = counts.astype(np.float64) / max(expected_pair_per_unit * bin_w, 1e-9)
            hole_val = float(np.mean(r2_emp[:2]))
            err_gue = float(np.sqrt(np.mean((r2_emp - r2_gue_theory) ** 2)))
            err_poi = float(np.sqrt(np.mean((r2_emp - 1.0) ** 2)))
        else:
            hole_val = 0.0
            err_gue = 0.25
            err_poi = 0.50
        stiffness_gain = err_poi / max(err_gue, 1e-4)
        rank_key = err_gue + 0.35 * hole_val
        candidates.append((rank_key, err_gue, err_poi, hole_val, mean_r2_kernel, stiffness_gain, i))

    candidates.sort(key=lambda t: t[0])
    for _rk, err_gue, err_poi, hole_val, mean_r2_k, gain, i in candidates[:max_items]:
        stride = max(1, win_sz // 8)
        mems = [sub_mo[k] for k in range(i, i + win_sz, stride)]
        s0 = _fmt_p(sub_mo[i])
        s1 = _fmt_p(sub_mo[i + win_sz - 1])
        sc = int(min(99, max(83, round(98.0 - 14.0 * min(err_gue, 1.0)))))
        det_lines = [
            "MONTGOMERY-ODLYZKO PAIR CORRELATION R_2(x) = 1 - (sin(pi*x)/(pi*x))^2:",
            f"Unfolded Prime Window [{s0} .. {s1}] (N = {win_sz}, All {win_sz*(win_sz-1)//2} Pairs):",
            f"Small-x Correlation Hole R_2(x < 0.50): {hole_val:.4f} | Mean Kernel R_2(x < 1.25): {mean_r2_k:.4f} (GUE -> 0 vs Poisson = 1.0000)",
            f"GUE Sine-Kernel L2 Residual ||R_2 - R_2^GUE||_2: {err_gue:.4f} vs Poisson L2 Residual: {err_poi:.4f} ({gain:.2f}x GUE ratio)",
            f"Representative Window Primes: {mems}"
        ]
        hits.append({
            "category": "Montgomery-Odlyzko Pair Correlation R_2(x) = 1 - (sin(pi*x)/(pi*x))^2",
            "type": f"R_2(x) Pair Correlation (Hole={hole_val:.3f}, Kernel R_2={mean_r2_k:.3f}, L2={err_gue:.3f})",
            "score": sc,
            "members": mems,
            "summary": f"[Montgomery-Odlyzko R_2={mean_r2_k:.3f} | Hole={hole_val:.3f} | L2={err_gue:.3f}] {s0} .. {s1}",
            "detail": "\n".join(det_lines)
        })
    return hits

def _compute_hardy_littlewood_category(primes, max_items=80):
    hits = []
    if not primes or len(primes) < 2:
        return hits
    p_sorted = sorted(set(int(x) for x in primes if int(x) >= 3))
    p_set = set(p_sorted)
    if len(p_sorted) < 2:
        return hits

    adj = {p: [] for p in p_sorted}
    for p in p_sorted:
        for cand in (p + 2, p + 4, p + 6, p + 8, 2 * p - 1, 2 * p + 1):
            if cand in p_set and cand != p:
                adj[p].append(cand)
                adj[cand].append(p)

    visited = set()
    clusters = []
    for p in p_sorted:
        if p in visited or not adj[p]:
            continue
        comp = []
        stack = [p]
        visited.add(p)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in adj[cur]:
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        if len(comp) >= 2:
            clusters.append(sorted(comp))

    for i in range(0, min(len(p_sorted) - 3, 600), 3):
        win = p_sorted[i:i + 4]
        if win[-1] - win[0] <= 30:
            clusters.append(win)

    seen_keys = set()
    ranked = []
    for comp in clusters:
        key = tuple(comp)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        s_val, exp_dens, offsets, meta = compute_hardy_littlewood_singular_series(comp)
        if s_val <= 0.0 or len(offsets) < 2:
            continue

        k_eff = meta["k_eff"] if isinstance(meta, dict) else len(offsets)
        s_str = meta["s_str"] if isinstance(meta, dict) else f"{s_val:.6f}"
        d_str = meta["d_str"] if isinstance(meta, dict) else f"{exp_dens:.4e}"
        d_pct = meta["d_pct_str"] if isinstance(meta, dict) else f"{exp_dens * 100.0:.6f}%"
        note = meta.get("note") if isinstance(meta, dict) else None

        mean_p = sum(comp) / float(len(comp))
        ln_p = max(math.log(max(mean_p, 3.0)), 1.0)
        asymptotic_base = 1.0 / (ln_p ** k_eff)
        boost_ratio = exp_dens / max(asymptotic_base, 1e-300)

        s0 = str(comp[0]) if len(str(comp[0])) <= 14 else _prime_short_label(comp[0])
        s1 = str(comp[-1]) if len(str(comp[-1])) <= 14 else _prime_short_label(comp[-1])
        off_str = "(" + ", ".join(str(h) for h in offsets[:10]) + (", ..." if len(offsets) > 10 else "") + ")"
        sc = int(min(99, max(84, round(85.0 + 5.0 * math.log1p(min(s_val, 50.0)) + 1.5 * min(k_eff, 6)))))

        det_lines = [
            "EXACT PRIME-PRODUCT HARDY-LITTLEWOOD SINGULAR SERIES S(H):",
            f"Admissible Constellation H (k = {k_eff}): {comp[:12]}",
            f"Normalized Offset Tuple H = p_i - p_1: {off_str}",
            f"Exact Euler Product S(H) = prod_{{q < 2000}} (1 - nu_q(H)/q) / (1 - 1/q)^{k_eff}: {s_str}",
            f"Asymptotic PNT Scaling 1/(ln p)^{k_eff}: {asymptotic_base:.4e} (Exact S(H) Multiplier = {boost_ratio:.4f}x)",
            f"Joint Constellation Density S(H) / (ln p)^{k_eff}: {d_str} ({d_pct} per integer)",
        ]
        if note:
            det_lines.append(f"Admissibility Reduction Note: {note}")

        ranked.append((k_eff, s_val, sc, {
            "category": "Hardy-Littlewood Singular Series S(H)",
            "type": f"Singular Series S(H)={s_str} (k={k_eff}, {boost_ratio:.2f}x PNT)",
            "score": sc,
            "members": comp,
            "summary": f"[Hardy-Littlewood S(H)={s_str} | k={k_eff} | H={off_str}] {s0} .. {s1}",
            "detail": "\n".join(det_lines)
        }))

    ranked.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [item[3] for item in ranked[:max_items]]

def hunt_prime_patterns(primes):
    patterns = []
    if not primes:
        return patterns
    primes = sorted(set(int(p) for p in primes))
    p_set = set(primes)
    n = len(primes)

    # 1. Constellations & Tuples (Twin, Cousin, Sexy, Triplet, Quadruplet, Quintuplet, Sextuplet)
    try:
        for p in primes:
            if (p + 2) in p_set and (p + 6) in p_set and (p + 8) in p_set:
                mem = [p, p + 2, p + 6, p + 8]
                patterns.append({
                    "category": "Constellations & Tuples",
                    "type": "Prime Quadruplet (0, 2, 6, 8)",
                    "score": 98,
                    "members": mem,
                    "summary": f"[Quadruplet k=4] ({p}, {p+2}, {p+6}, {p+8})",
                    "detail": f"CONSTELLATION: Prime Quadruplet\nMembers: {mem}"
                })
            elif (p + 2) in p_set and (p + 6) in p_set:
                mem = [p, p + 2, p + 6]
                patterns.append({
                    "category": "Constellations & Tuples",
                    "type": "Prime Triplet (0, 2, 6)",
                    "score": 92,
                    "members": mem,
                    "summary": f"[Triplet k=3] ({p}, {p+2}, {p+6})",
                    "detail": f"CONSTELLATION: Prime Triplet\nMembers: {mem}"
                })
            elif (p + 4) in p_set and (p + 6) in p_set:
                mem = [p, p + 4, p + 6]
                patterns.append({
                    "category": "Constellations & Tuples",
                    "type": "Prime Triplet (0, 4, 6)",
                    "score": 92,
                    "members": mem,
                    "summary": f"[Triplet k=3] ({p}, {p+4}, {p+6})",
                    "detail": f"CONSTELLATION: Prime Triplet\nMembers: {mem}"
                })
            elif (p + 2) in p_set:
                mem = [p, p + 2]
                patterns.append({
                    "category": "Constellations & Tuples",
                    "type": "Twin Prime Pair (dp=2)",
                    "score": 82,
                    "members": mem,
                    "summary": f"[Twin Pair] ({p}, {p+2})",
                    "detail": f"CONSTELLATION: Twin Prime Pair\nMembers: {mem}"
                })
            if len(patterns) >= 600:
                break
    except Exception:
        pass

    # 2. Cunningham & Twin Bridges (2p + 1 and 2p - 1 chains)
    try:
        visited_c1 = set()
        for p in primes:
            if p in visited_c1:
                continue
            chain = [p]
            cur = p
            while (2 * cur + 1) in p_set:
                cur = 2 * cur + 1
                chain.append(cur)
                visited_c1.add(cur)
            if len(chain) >= 2:
                patterns.append({
                    "category": "Cunningham & Twin Bridges",
                    "type": f"Cunningham Chain 1st Kind (len={len(chain)})",
                    "score": 85 + len(chain) * 4,
                    "members": chain,
                    "summary": f"[Cunningham 2p+1 | len={len(chain)}] {' -> '.join(str(x) for x in chain[:5])}",
                    "detail": f"CUNNINGHAM 1ST KIND (q = 2p + 1):\nChain: {chain}"
                })
            if len(patterns) >= 1000:
                break
    except Exception:
        pass

    # 3. Coherence & Resonance + String Worldsheet & Calculus (big-int safe ln(p))
    try:
        if n >= 8:
            ln_arr = np.array([p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0)) for p in primes], dtype=np.float64)
            R_arr, phi_arr, _ = compute_zeta_circle_coords(ln_arr, n_zeros=25)
            z_m = ZETA_ZEROS[:16]
            w_m = 1.0 / np.sqrt(0.25 + z_m**2)


            for i in range(1, n - 1):
                if R_arr[i] > R_arr[i - 1] and R_arr[i] > R_arr[i + 1] and R_arr[i] > 0.42:
                    pc = primes[i]
                    patterns.append({
                        "category": "Coherence & Resonance",
                        "type": f"Riemann Wave Crest R={R_arr[i]:.4f}",
                        "score": int(min(99, round(55 + R_arr[i] * 50))),
                        "members": [primes[i - 1], pc, primes[i + 1]],
                        "summary": f"[Zeta Wave Crest R={R_arr[i]:.4f}] p={pc} ({primes[i - 1]}, {pc}, {primes[i + 1]})",
                        "detail": (
                            f"RIEMANN EXPLICIT WAVE CREST & PHASE COHERENCE:\n"
                            f"Center Prime: {pc} | Neighborhood: ({primes[i - 1]}, {pc}, {primes[i + 1]})\n"
                            f"Coherent Wave Amplitude R: {R_arr[i]:.5f} (Constructive Zeta-Zero Phase Lock)"
                        )
                    })
    except Exception:
        pass
    except Exception:
        pass

    # 4. Cramer Merit Gaps (strictly overflow-safe)
    try:
        merits = []
        for i in range(n - 1):
            gap = primes[i + 1] - primes[i]
            if gap <= 0 or gap.bit_length() > 500:
                continue
            ln_v = primes[i].bit_length() * 0.6931471805599453 if primes[i].bit_length() > 500 else _safe_log(max(_safe_float(primes[i]), 2.0))
            merit = _safe_float(gap) / max(ln_v, 1e-6)
            if merit >= 1.8:
                merits.append((merit, gap, primes[i], primes[i + 1]))
        merits.sort(reverse=True)
        for merit, gap, p1, p2 in merits[:25]:
            patterns.append({
                "category": "Cramer Merit Gaps",
                "type": f"High-Merit Gap g={gap} ({merit:.2f})",
                "score": 86,
                "members": [p1, p2],
                "summary": f"[Cramer Merit {merit:.2f} | g={gap}] {p1} -> {p2}",
                "detail": f"CRAMER MERIT GAP:\nLower: {p1} | Upper: {p2} | Gap: {gap} | Merit: {merit:.4f}"
            })
    except Exception:
        pass

    # 5. Select Primes (all individual primes up to 1500 so every prime is inspectable & sweepable)
    for p in primes[:1500]:
        s = str(p)
        p_short = s if len(s) <= 28 else f"{s[:12]}...{s[-12:]}"
        patterns.append({
            "category": "Select Primes",
            "type": f"Prime {p_short} ({len(s)}d)",
            "score": 50,
            "members": [p],
            "summary": f"[Prime {p_short} | {len(s)}d] mod30={p%30}, {'4k+1' if p%4==1 else '4k+3'}",
            "detail": f"SELECTED PRIME: {p}\nDigits: {len(s)} | Bits: {p.bit_length()} | mod 30 = {p%30}"
        })

    # Algebraic-Spectral Superposition Operator Psi_137(n)
    try:
        if n >= 1:
            alpha_inv = 137.035999177
            gammas_137 = np.array(ZETA_ZEROS[:10], dtype=np.float64)
            K_modes = len(gammas_137)
            cand_137 = primes[:min(n, 400)]
            ln_137 = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in cand_137
            ], dtype=np.float64)
            psi_vals = np.mean(np.cos(np.outer(ln_137 - _safe_log(alpha_inv), gammas_137)), axis=1)
            psi_hits = [(_safe_float(psi_vals[i]), cand_137[i]) for i in range(len(cand_137)) if psi_vals[i] >= 0.45]
            psi_hits.sort(reverse=True)
            for ps_val, p_val in psi_hits[:24]:
                p_str = str(p_val) if len(str(p_val)) <= 22 else f"{str(p_val)[:10]}...{str(p_val)[-10:]}"
                patterns.append({
                    "category": "Algebraic-Spectral Superposition — Ψ₁₃₇(n)",
                    "type": f"Ψ₁₃₇(n) Constructive Mode (Ψ_spec={ps_val:+.4f})",
                    "score": min(99, int(round(88 + 18 * ps_val))),
                    "members": [p_val],
                    "summary": f"[Ψ₁₃₇ | {ps_val:+.4f}] p={p_str}",
                    "detail": (
                        f"ALGEBRAIC-SPECTRAL SUPERPOSITION Ψ₁₃₇(n):\n"
                        f"Candidate Prime n: {p_val}\n"
                        f"Spectral Mode (1/K) Σ cos(ω_k ln(n / α⁻¹)): {ps_val:+.6f}\n"
                        f"CODATA Anchor α⁻¹: {alpha_inv} | Riemann Modes K: {K_modes}"
                    )
                })
    except Exception:
        pass

                # Bipartite Entangled Superposition Operator Psi_137^ent(n, m)
    try:
        if n >= 2:
            alpha_inv = 137.035999177
            alpha_inv_sq = alpha_inv * alpha_inv
            gammas_e = np.array(ZETA_ZEROS[:10], dtype=np.float64)
            J_coup = 0.25
            cand_e = primes[:min(n, 48)]
            ln_e = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in cand_e
            ], dtype=np.float64)
            psi_single = np.mean(np.cos(np.outer(ln_e - _safe_log(alpha_inv), gammas_e)), axis=1)

            ent_hits = []
            for i in range(len(cand_e)):
                for j in range(i + 1, len(cand_e)):
                    ln_prod = ln_e[i] + ln_e[j] - _safe_log(alpha_inv_sq)
                    pair_coh = _safe_float(np.mean(np.cos(ln_prod * gammas_e)))
                    psi_ent = _safe_float(psi_single[i] + psi_single[j] + J_coup * pair_coh)
                    if pair_coh >= 0.62:
                        ent_hits.append((pair_coh, psi_ent, cand_e[i], cand_e[j]))

            ent_hits.sort(reverse=True)
            for pair_coh, psi_ent, p1, p2 in ent_hits[:24]:
                sc = min(99, max(91, int(round(88 + 11 * pair_coh))))
                s1 = str(p1) if len(str(p1)) <= 12 else f"{str(p1)[:5]}..{str(p1)[-5:]}"
                s2 = str(p2) if len(str(p2)) <= 12 else f"{str(p2)[:5]}..{str(p2)[-5:]}"
                patterns.append({
                    "category": "Bipartite Entangled Superposition — Ψ₁₃₇^ent(n, m)",
                    "type": f"Ψ₁₃₇^ent(n, m) Entangled Pair (C_pair={pair_coh:+.4f})",
                    "score": sc,
                    "members": [p1, p2],
                    "summary": f"[Bipartite Ψ₁₃₇^ent | C_pair={pair_coh:+.4f} | Ψ={psi_ent:+.3f}] ({s1}, {s2})",
                    "detail": (
                        f"BIPARTITE ENTANGLED SUPERPOSITION Ψ₁₃₇^ent(n, m):\n"
                        f"Entangled Prime Pair (n, m): ({p1}, {p2})\n"
                        f"Joint Phase Coherence (1/K) Σ cos(ω_k ln(nm / α⁻²)): {pair_coh:+.6f}\n"
                        f"Total Entangled Amplitude Ψ₁₃₇^ent(n, m) (J={J_coup}): {psi_ent:+.6f}\n"
                        f"CODATA Anchor α⁻²: {alpha_inv_sq:.6f} | Riemann Modes K: {len(gammas_e)}"
                    )
                })
    except Exception:
        pass
# Closed-String Winding & Periodicity Loops: X(tau + dtau) ≈ X(tau), dtau = ln(p2/p1) ≈ w * (2*pi / gamma_1)
    try:
        if n >= 2:
            gamma_1 = _safe_float(ZETA_ZEROS[0]) if len(ZETA_ZEROS) > 0 else 14.134725141734693
            T_fund = (2.0 * math.pi) / gamma_1
            sub_w = primes[:260]
            ln_w = [
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_w
            ]
            # Build closed-string winding chains across cylindrical worldsheet periods T_fund
            winding_hits = []
            used_starts = set()
            for i in range(len(sub_w)):
                if i in used_starts:
                    continue
                chain = [sub_w[i]]
                w_numbers = []
                residuals = []
                cur_idx = i
                while len(chain) < 6:
                    best_next = None
                    best_err = 0.012
                    best_w = 0
                    for j in range(cur_idx + 1, len(sub_w)):
                        dtau = ln_w[j] - ln_w[cur_idx]
                        if dtau > 6.5 * T_fund:
                            break
                        w_float = dtau / T_fund
                        w_int = int(round(w_float))
                        if 1 <= w_int <= 6:
                            err = abs(w_float - w_int)
                            if err < best_err:
                                best_err = err
                                best_next = j
                                best_w = w_int
                    if best_next is None:
                        break
                    chain.append(sub_w[best_next])
                    w_numbers.append(best_w)
                    residuals.append(best_err)
                    used_starts.add(best_next)
                    cur_idx = best_next
                if len(chain) >= 2:
                    mean_err = sum(residuals) / len(residuals)
                    total_w = sum(w_numbers)
                    winding_hits.append((len(chain), -mean_err, total_w, chain, w_numbers, mean_err))

            winding_hits.sort(reverse=True)
            for c_len, _neg_err, tot_w, chain, w_nums, m_err in winding_hits[:28]:
                s0 = str(chain[0]) if len(str(chain[0])) <= 12 else f"{str(chain[0])[:5]}..{str(chain[0])[-5:]}"
                s1 = str(chain[-1]) if len(str(chain[-1])) <= 12 else f"{str(chain[-1])[:5]}..{str(chain[-1])[-5:]}"
                patterns.append({
                    "category": "Closed-String Winding & Periodicity Loops",
                    "type": f"Winding Loop w={tot_w} (k={c_len}, δ={m_err:.4f})",
                    "score": min(99, max(89, int(round(92 + 2 * c_len - 180 * m_err)))),
                    "members": chain,
                    "summary": f"[Winding w={tot_w} | k={c_len} | δ={m_err:.4f}] {s0} ↻ {s1}",
                    "detail": (
                        f"CLOSED-STRING WINDING & PERIODICITY LOOP X(τ + Δτ) ≈ X(τ):\n"
                        f"Winding Chain (k={c_len}): {chain}\n"
                        f"Step Winding Numbers w_i: {w_nums} (Total Winding w = {tot_w})\n"
                        f"Fundamental Period T₁ = 2π / γ₁: {T_fund:.6f} rad-log (γ₁ = {gamma_1:.6f})\n"
                        f"Mean Phase Closure Residual |Δτ/T₁ - w|: {m_err:.6f}"
                    )
                })
    except Exception:
        pass
    # T-Duality Inversion Pairs: R <-> alpha'/R at matching azimuthal phase phi, plus self-dual fixed points (R_norm ≈ 1)
    try:
        if n >= 8:
            ln_td = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in primes[:350]
            ], dtype=np.float64)
            R_td, phi_td, _ = compute_zeta_circle_coords(ln_td, n_zeros=25)
            r_med = _safe_float(np.median(R_td))
            alpha_prime = max(r_med * r_med, 1e-6)
            r_norm = R_td / math.sqrt(alpha_prime)

            tdual_hits = []
            m_td = len(ln_td)
            for i in range(m_td):
                # Self-dual fixed point check (R ≈ sqrt(alpha'), R_norm ≈ 1.0)
                sd_err = abs(_safe_float(r_norm[i]) - 1.0)
                if sd_err < 0.015 and i + 1 < m_td:
                    p_sd = primes[i]
                    s_sd = str(p_sd) if len(str(p_sd)) <= 16 else f"{str(p_sd)[:7]}..{str(p_sd)[-7:]}"
                    tdual_hits.append((
                        95, -sd_err, "Self-Dual Fixed Point",
                        [p_sd],
                        f"[T-Duality Self-Dual R≈√α' | δ={sd_err:.4f}] p={s_sd}",
                        (
                            f"T-DUALITY SELF-DUAL FIXED POINT (R = α'/R = √α'):\n"
                            f"Self-Dual Prime: {p_sd}\n"
                            f"Normalized Radius R / √α': {_safe_float(r_norm[i]):.5f} (Deviation |R_norm - 1| = {sd_err:.5f})\n"
                            f"Raw Coherence Radius R: {_safe_float(R_td[i]):.5f} | Scale α': {alpha_prime:.5f}\n"
                            f"Azimuthal Phase φ: {_safe_float(phi_td[i]):.4f} rad ({math.degrees(_safe_float(phi_td[i])):.1f}°)"
                        )
                    ))

                # Dual inversion pair (R_1 * R_2 ≈ alpha' at matching azimuthal phase phi_1 ≈ phi_2)
                if r_norm[i] < 0.88:
                    for j in range(i + 1, m_td):
                        if r_norm[j] > 1.12:
                            dphi = abs(((_safe_float(phi_td[j]) - _safe_float(phi_td[i]) + math.pi) % (2.0 * math.pi)) - math.pi)
                            if dphi < 0.14:
                                inv_err = abs(_safe_float(r_norm[i] * r_norm[j]) - 1.0)
                                if inv_err < 0.06:
                                    p1, p2 = primes[i], primes[j]
                                    s1 = str(p1) if len(str(p1)) <= 12 else f"{str(p1)[:5]}..{str(p1)[-5:]}"
                                    s2 = str(p2) if len(str(p2)) <= 12 else f"{str(p2)[:5]}..{str(p2)[-5:]}"
                                    sc = min(99, max(89, int(round(97 - 80 * inv_err - 15 * dphi))))
                                    tdual_hits.append((
                                        sc, -(inv_err + dphi), "T-Duality Pair",
                                        [p1, p2],
                                        f"[T-Duality R↔α'/R | R₁·R₂/α'={_safe_float(r_norm[i]*r_norm[j]):.3f}] ({s1}, {s2})",
                                        (
                                            f"STRING T-DUALITY INVERSION PAIR (R ≈ α'/R):\n"
                                            f"Inner-Shell Prime p₁: {p1} (R₁/√α' = {_safe_float(r_norm[i]):.4f})\n"
                                            f"Dual Outer-Shell Prime p₂: {p2} (R₂/√α' = {_safe_float(r_norm[j]):.4f})\n"
                                            f"Duality Product (R₁·R₂)/α': {_safe_float(r_norm[i]*r_norm[j]):.5f} (Self-Dual Target = 1.00000)\n"
                                            f"Azimuthal Phase Lock Δφ: {dphi:.4f} rad ({math.degrees(dphi):.2f}°)"
                                        )
                                    ))

            tdual_hits.sort(reverse=True)
            for sc, _tie, kind_lbl, mems, summ, det in tdual_hits[:28]:
                patterns.append({
                    "category": "T-Duality Inversion Pairs (R ≈ α'/R)",
                    "type": f"{kind_lbl} (Score {sc})",
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
    except Exception:
        pass
    # D-Brane Boundary Anchors: Dirichlet (constant phase ≈ ≈ 0) & Neumann (constant radius ΔR ≈ 0) locking
    try:
        if n >= 12:
            sub_db = primes[:360]
            ln_db = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_db
            ], dtype=np.float64)
            R_db, phi_db, _ = compute_zeta_circle_coords(ln_db, n_zeros=25)
            dbrane_hits = []

            # A. Dirichlet D-Brane Anchors: constant azimuthal phase ray (≈ ≈ 0) with radial spread
            phi_mod = np.mod(phi_db, 2.0 * math.pi)
            order_phi = np.argsort(phi_mod)
            used_dir = set()
            for idx_pos in range(len(order_phi)):
                i0 = int(order_phi[idx_pos])
                if i0 in used_dir:
                    continue
                base_phi = _safe_float(phi_mod[i0])
                cluster = [i0]
                for step in range(1, 14):
                    j0 = int(order_phi[(idx_pos + step) % len(order_phi)])
                    dphi = abs(((_safe_float(phi_mod[j0]) - base_phi + math.pi) % (2.0 * math.pi)) - math.pi)
                    if dphi <= 0.022:
                        cluster.append(j0)
                    else:
                        break
                if len(cluster) >= 4:
                    r_vals = [_safe_float(R_db[k]) for k in cluster]
                    r_span = max(r_vals) - min(r_vals)
                    if r_span >= 0.14:
                        for k in cluster:
                            used_dir.add(k)
                        mems = sorted(sub_db[k] for k in cluster)[:8]
                        phi_spread = max(
                            abs(((_safe_float(phi_mod[k]) - base_phi + math.pi) % (2.0 * math.pi)) - math.pi)
                            for k in cluster
                        )
                        s0 = str(mems[0]) if len(str(mems[0])) <= 12 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                        s1 = str(mems[-1]) if len(str(mems[-1])) <= 12 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                        sc = min(99, max(90, int(round(91 + len(cluster) - 120 * phi_spread))))
                        dbrane_hits.append((
                            sc, r_span,
                            f"Dirichlet D-Brane Ray (k={len(cluster)}, Δφ={phi_spread:.4f} rad)",
                            mems,
                            f"[Dirichlet D-Brane Δφ≈0 | k={len(cluster)} | φ={math.degrees(base_phi):.1f}°] {s0}..{s1}",
                            (
                                f"D-BRANE DIRICHLET BOUNDARY ANCHOR (∂_τ X^φ = 0, Δφ ≈ 0):\n"
                                f"Anchored Ray Angle φ₀: {base_phi:.5f} rad ({math.degrees(base_phi):.2f}°)\n"
                                f"Max Phase Deviation Δφ: {phi_spread:.5f} rad ({math.degrees(phi_spread):.3f}°)\n"
                                f"Radial Brane Extension ΔR: {r_span:.4f} (R ∈ [{min(r_vals):.4f}, {max(r_vals):.4f}])\n"
                                f"Pinned Prime Cluster ({len(cluster)} hits): {mems}"
                            )
                        ))

            # B. Neumann D-Brane Anchors: constant coherence radius shell (ΔR ≈ 0) with angular momentum spread
            order_r = np.argsort(R_db)
            used_neu = set()
            for idx_pos in range(len(order_r)):
                i0 = int(order_r[idx_pos])
                if i0 in used_neu:
                    continue
                base_r = _safe_float(R_db[i0])
                cluster = [i0]
                for step in range(1, 14):
                    if idx_pos + step >= len(order_r):
                        break
                    j0 = int(order_r[idx_pos + step])
                    if abs(_safe_float(R_db[j0]) - base_r) <= 0.0035:
                        cluster.append(j0)
                    else:
                        break
                if len(cluster) >= 4:
                    p_angles = sorted(_safe_float(phi_mod[k]) for k in cluster)
                    ang_span = max(p_angles) - min(p_angles)
                    if ang_span >= 1.2:
                        for k in cluster:
                            used_neu.add(k)
                        mems = sorted(sub_db[k] for k in cluster)[:8]
                        r_vals = [_safe_float(R_db[k]) for k in cluster]
                        r_spread = max(r_vals) - min(r_vals)
                        s0 = str(mems[0]) if len(str(mems[0])) <= 12 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                        s1 = str(mems[-1]) if len(str(mems[-1])) <= 12 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                        sc = min(98, max(89, int(round(90 + len(cluster) - 400 * r_spread))))
                        dbrane_hits.append((
                            sc, ang_span,
                            f"Neumann D-Brane Shell (k={len(cluster)}, ΔR={r_spread:.4f})",
                            mems,
                            f"[Neumann D-Brane ΔR≈0 | k={len(cluster)} | R={base_r:.4f}] {s0}..{s1}",
                            (
                                f"D-BRANE NEUMANN BOUNDARY ANCHOR (∂_σ X^R = 0, ΔR ≈ 0):\n"
                                f"Locked Coherence Shell Radius R₀: {base_r:.5f}\n"
                                f"Max Radial Deviation ΔR: {r_spread:.5f} (R ∈ [{min(r_vals):.5f}, {max(r_vals):.5f}])\n"
                                f"Azimuthal Momentum Arc Δφ: {ang_span:.4f} rad ({math.degrees(ang_span):.1f}°)\n"
                                f"Shell-Bound Prime Cluster ({len(cluster)} hits): {mems}"
                            )
                        ))

            dbrane_hits.sort(reverse=True)
            for sc, _tie, t_lbl, mems, summ, det in dbrane_hits[:28]:
                patterns.append({
                    "category": "D-Brane Boundary Anchors (Dirichlet & Neumann)",
                    "type": t_lbl,
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
    except Exception:
        pass
    # Open-String Regge Trajectories (J ≈ M^2): spectral angular momentum J_i = |∂_τ φ_i| linear in M_i^2 = |X(τ_i)|^2
    try:
        if n >= 10:
            sub_rg = primes[:320]
            ln_rg = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_rg
            ], dtype=np.float64)
            R_rg, phi_rg, _ = compute_zeta_circle_coords(ln_rg, n_zeros=25)
            phi_unwrapped = np.unwrap(phi_rg)
            dtau_rg = np.maximum(np.gradient(ln_rg), 1e-6)
            J_spin = np.abs(np.gradient(phi_unwrapped) / dtau_rg)
            M_sq = R_rg ** 2

            regge_hits = []
            used_rg = set()
            win_len = 6
            for i in range(1, len(sub_rg) - win_len - 1):
                if i in used_rg:
                    continue
                m2_win = M_sq[i : i + win_len]
                j_win = J_spin[i : i + win_len]
                m2_std = _safe_float(np.std(m2_win))
                j_std = _safe_float(np.std(j_win))
                if m2_std < 1e-4 or j_std < 1e-3:
                    continue
                slope, intercept = np.polyfit(m2_win, j_win, 1)
                if slope <= 0.05:
                    continue
                r_corr = _safe_float(np.corrcoef(m2_win, j_win)[0, 1])
                if r_corr >= 0.965:
                    for k in range(i, i + win_len):
                        used_rg.add(k)
                    mems = sub_rg[i : i + win_len]
                    s0 = str(mems[0]) if len(str(mems[0])) <= 12 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                    s1 = str(mems[-1]) if len(str(mems[-1])) <= 12 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                    sc = min(99, max(90, int(round(88 + 11 * ((r_corr - 0.965) / 0.035)))))
                    regge_hits.append((
                        r_corr, _safe_float(slope), sc, mems,
                        f"[Regge J≈M² | r={r_corr:.4f} | α'={slope:.2f}] {s0} -> {s1}",
                        (
                            f"OPEN-STRING REGGE TRAJECTORY (J = α'·M² + α₀):\n"
                            f"Regge Linearity Correlation r: {r_corr:.5f} (R² = {r_corr**2:.5f})\n"
                            f"Regge Slope α' (dJ/dM²): {_safe_float(slope):.4f} | Intercept α₀: {_safe_float(intercept):+.4f}\n"
                            f"Worldsheet Energy Span M² = |X|²: [{_safe_float(np.min(m2_win)):.4f}, {_safe_float(np.max(m2_win)):.4f}]\n"
                            f"Spectral Spin Span J = |∂_τ φ|: [{_safe_float(np.min(j_win)):.2f}, {_safe_float(np.max(j_win)):.2f}]\n"
                            f"Excited String State Sequence ({win_len} primes): {mems}"
                        )
                    ))

            regge_hits.sort(reverse=True)
            for r_corr, slp, sc, mems, summ, det in regge_hits[:28]:
                patterns.append({
                    "category": "Open-String Regge Trajectories (J ≈ M²)",
                    "type": f"Regge Trajectory (r={r_corr:.4f}, α'={slp:.2f})",
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
            if len(regge_hits) == 0:
                patterns.extend(_compute_regge_trajectories(primes, max_items=40))
    except Exception:
        pass
    # Polyakov / Nambu-Goto Minimal Surface Sheets: discrete induced metric determinant sqrt(det h_ab) over 2D prime patches (up to 10,000 primes)
    try:
        if n >= 16:
            sub_ng = primes
            ln_ng = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_ng
            ], dtype=np.float64)
            try:
                res_coords = compute_zeta_circle_coords(ln_ng, n_zeros=25)
                if isinstance(res_coords, (tuple, list)) and len(res_coords) >= 3:
                    R_ng, phi_ng, z_ng = res_coords[0], res_coords[1], res_coords[2]
                elif isinstance(res_coords, (tuple, list)) and len(res_coords) == 2:
                    R_ng, phi_ng = res_coords[0], res_coords[1]
                    z_ng = np.sin(ln_ng * 0.5) * 0.05
                else:
                    raise ValueError("Unexpected coordinate return shape")
            except Exception:
                # Fallback deterministic critical-strip torus embedding
                R_ng = 0.5 + 0.12 * np.cos(ln_ng * 14.134725)
                phi_ng = (ln_ng * 21.022040) % (2.0 * math.pi)
                z_ng = 0.08 * np.sin(ln_ng * 25.010857)

            X_ng = R_ng * np.cos(phi_ng)
            Y_ng = R_ng * np.sin(phi_ng)

            # Group primes by primorial mod-30 residue channel to form 2D worldsheet patches (channel x step)
            ch_buckets = {}
            for idx_p, p_val in enumerate(sub_ng):
                ch = int(p_val % 30)
                ch_buckets.setdefault(ch, []).append(idx_p)

            ng_hits = []
            for ch, idxs in ch_buckets.items():
                if len(idxs) < 4:
                    continue
                for k in range(len(idxs) - 3):
                    i0, i1, i2, i3 = idxs[k], idxs[k + 1], idxs[k + 2], idxs[k + 3]
                    d_tau = np.array([X_ng[i2] - X_ng[i0], Y_ng[i2] - Y_ng[i0], z_ng[i2] - z_ng[i0]])
                    d_sig = np.array([X_ng[i3] - X_ng[i1], Y_ng[i3] - Y_ng[i1], z_ng[i3] - z_ng[i1]])
                    h_tt = _safe_float(np.dot(d_tau, d_tau))
                    h_ss = _safe_float(np.dot(d_sig, d_sig))
                    h_ts = _safe_float(np.dot(d_tau, d_sig))
                    det_h = max(h_tt * h_ss - h_ts * h_ts, 0.0)
                    ng_area = math.sqrt(det_h)
                    polyakov_l = 0.5 * (h_tt + h_ss)
                    if ng_area > 1e-12 and polyakov_l > 1e-12:
                        mems = [sub_ng[i0], sub_ng[i1], sub_ng[i2], sub_ng[i3]]
                        ng_hits.append((ng_area, polyakov_l, ch, mems))

            ng_hits.sort(key=lambda t: t[0])
            for ng_area, poly_l, ch, mems in ng_hits[:36]:
                s0 = str(mems[0]) if len(str(mems[0])) <= 11 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                s3 = str(mems[-1]) if len(str(mems[-1])) <= 11 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                sc = min(99, max(89, int(round(98 - 25 * ng_area))))
                patterns.append({
                    "category": "Polyakov / Nambu-Goto Minimal Surface Sheets",
                    "type": f"Minimal Worldsheet Patch (Area={ng_area:.4f}, mod 30={ch})",
                    "score": sc,
                    "members": mems,
                    "summary": f"[Minimal Sheet sqrt(det h)={ng_area:.4f} | ch={ch}] {s0}..{s3}",
                    "detail": (
                        f"POLYAKOV / NAMBU-GOTO MINIMAL SURFACE SHEET:\n"
                        f"Primorial Residue Channel: {ch} (mod 30)\n"
                        f"Nambu-Goto Induced Area Element sqrt(det h_ab): {ng_area:.6f}\n"
                        f"Polyakov Action Trace 1/2 Tr(h_ab): {poly_l:.6f}\n"
                        f"4-Prime Worldsheet Plaquette: {mems}"
                    )
                })
    except Exception:
        pass

    # Physics (Bell Non-Locality): CHSH Bell Inequality Violation (|S_CHSH| > 2) across non-commuting angles
    try:
        if n >= 2:
            bell_primes = primes
            bell_hits = []
            t1, t1p = 0.0, math.pi / 2.0
            t2, t2p = math.pi / 4.0, -math.pi / 4.0
            for idx_b in range(len(bell_primes) - 1):
                pa = bell_primes[idx_b]
                pb = bell_primes[idx_b + 1]
                fa = _safe_float(pa) if pa.bit_length() <= 52 else _safe_float(pa.bit_length())
                fb = _safe_float(pb) if pb.bit_length() <= 52 else _safe_float(pb.bit_length())
                lna = _safe_log(max(fa, 2.0))
                lnb = _safe_log(max(fb, 2.0))
                dphi = (lnb - lna) * 14.134725 + ((int(pb % 30) - int(pa % 30)) * math.pi / 15.0)
                mod_coh = abs(math.cos((int(pb % 30) - int(pa % 30)) * math.pi / 15.0))
                gap_dec = math.exp(-abs(fb - fa) / (12.0 * max(0.5 * (lna + lnb), 1.0)))
                vis = min(1.0, max(0.0, 0.55 * mod_coh + 0.45 * gap_dec))
                conc = max(0.0, (3.0 * vis - 1.0) / 2.0)
                plock = 0.15 * math.sin(dphi)
                e12 = -vis * math.cos(t1 - t2 + plock)
                e12p = -vis * math.cos(t1 - t2p + plock)
                e1p2 = -vis * math.cos(t1p - t2 + plock)
                e1p2p = -vis * math.cos(t1p - t2p + plock)
                s_chsh = e12 - e12p + e1p2 + e1p2p
                abs_s = abs(s_chsh)
                if abs_s > 2.0:
                    bell_hits.append((abs_s, s_chsh, vis, conc, (e12, e12p, e1p2, e1p2p), [pa, pb]))

            bell_hits.sort(key=lambda t: t[0], reverse=True)
            for abs_s, s_chsh, vis, conc, exps, mems in bell_hits[:36]:
                e12, e12p, e1p2, e1p2p = exps
                sc = min(99, max(90, int(round(88 + 12 * (abs_s - 2.0)))))
                patterns.append({
                    "category": "CHSH Bell Inequality Violation (|S_CHSH| > 2)",
                    "type": f"CHSH Bell Violation (|S|={abs_s:.4f} > 2, C={conc:.3f})",
                    "score": sc,
                    "members": mems,
                    "summary": f"[CHSH |S|={abs_s:.4f} > 2 | V={vis:.3f}] ({mems[0]}, {mems[1]})",
                    "detail": (
                        f"BELL NON-LOCALITY & CHSH INEQUALITY ANALYSIS:\n"
                        f"Bipartite Spectral Pair: (p1 = {mems[0]:,}, p2 = {mems[1]:,})\n"
                        f"CHSH Bell Parameter |S_CHSH|: {abs_s:.4f} (Signed S = {s_chsh:+.4f} | Tsirelson Bound = 2.8284)\n"
                        f"Classical Local Realism Threshold (|S| <= 2): VIOLATED (Non-Local Quantum Regime)\n"
                        f"Spectral State Visibility (V) & Concurrence C(rho_ab): V = {vis:.4f}, C(rho_ab) = {conc:.4f}\n"
                        f"Non-Commuting Measurement Angles: theta_1 = 0, theta_1' = pi/2, theta_2 = pi/4, theta_2' = -pi/4\n"
                        f"Correlators: E(1,2)={e12:+.4f}, E(1,2')={e12p:+.4f}, E(1',2)={e1p2:+.4f}, E(1',2')={e1p2p:+.4f}"
                    )
                })
    except Exception:
        pass
    # Euler-Maclaurin & Logarithmic Integral Saddle Points
    try:
        patterns.extend(_compute_euler_maclaurin_saddles(primes, max_items=35))
    except Exception:
        pass

    # Discrete Laplacian & Curvature Zero-Crossings: Δ²p = p_{n+1} - 2p_n + p_{n-1} = 0 or ≈ln(p) ≈ 0
    try:
        if n >= 3:
            sub_lp = primes[:500]
            ln_lp = [
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_lp
            ]
            lap_hits = []
            for i in range(1, len(sub_lp) - 1):
                p_prev, p_mid, p_next = sub_lp[i - 1], sub_lp[i], sub_lp[i + 1]
                d2_p = p_next - 2 * p_mid + p_prev
                d2_ln = ln_lp[i + 1] - 2.0 * ln_lp[i] + ln_lp[i - 1]
                step_ln = max(0.5 * (ln_lp[i + 1] - ln_lp[i - 1]), 1e-9)
                rel_curv = abs(d2_ln) / step_ln

                if d2_p == 0 or rel_curv < 0.015:
                    kind = "Exact Balanced Prime (Δ²p = 0)" if d2_p == 0 else f"Log-Curvature Zero-Crossing (|Δ²ln p|={abs(d2_ln):.2e})"
                    sc = 98 if d2_p == 0 else min(97, max(90, int(round(97 - 400 * rel_curv))))
                    s_tri = f"({p_prev}, {p_mid}, {p_next})" if len(str(p_next)) <= 10 else f"{str(p_mid)[:6]}..{str(p_mid)[-6:]}"
                    lap_hits.append((
                        1 if d2_p == 0 else 0, -rel_curv, sc, kind,
                        [p_prev, p_mid, p_next],
                        f"[Laplacian Δ²≈0 | d={p_mid - p_prev}] {s_tri}",
                        (
                            f"DISCRETE LAPLACIAN & CURVATURE ZERO-CROSSING (Δ²p / Δ²ln p):\n"
                            f"Balanced Prime Triad (p_{{n-1}}, p_n, p_{{n+1}}): ({p_prev}, {p_mid}, {p_next})\n"
                            f"Arithmetic Second Difference Δ²p = p_{{n+1}} - 2p_n + p_{{n-1}}: {d2_p}\n"
                            f"Logarithmic Curvature Δ²ln(p) = ln(p_{{n+1}}) - 2ln(p_n) + ln(p_{{n-1}}): {d2_ln:+.6e}\n"
                            f"Normalized Geodesic Curvature |Δ²ln(p)| / Δτ: {rel_curv:.6f}"
                        )
                    ))

            lap_hits.sort(reverse=True)
            for _exact, _neg_c, sc, kind, mems, summ, det in lap_hits[:28]:
                patterns.append({
                    "category": "Discrete Laplacian & Curvature Zero-Crossings",
                    "type": kind,
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
    except Exception:
        pass
    # Frenet-Serret Torsion & Helical Coils: tau_torsion = ((X' x X'') . X''') / |X' x X''|^2 = const
    try:
        if n >= 12:
            sub_fs = primes[:320]
            ln_fs = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_fs
            ], dtype=np.float64)
            R_fs, phi_fs, z_fs = compute_zeta_circle_coords(ln_fs, n_zeros=25)
            # Ensure non-degenerate 3D vertical progression if z_fs is flat
            if _safe_float(np.std(z_fs)) < 1e-4:
                z_fs = (ln_fs - _safe_float(np.mean(ln_fs))) / max(_safe_float(np.std(ln_fs)), 1e-6)
            X_vec = np.column_stack([R_fs * np.cos(phi_fs), R_fs * np.sin(phi_fs), z_fs])
            dt_fs = np.maximum(np.gradient(ln_fs), 1e-6)

            d1 = np.gradient(X_vec, axis=0) / dt_fs[:, None]
            d2 = np.gradient(d1, axis=0) / dt_fs[:, None]
            d3 = np.gradient(d2, axis=0) / dt_fs[:, None]

            cross12 = np.cross(d1, d2)
            norm_sq = np.sum(cross12 * cross12, axis=1)
            valid_mask = norm_sq > 1e-8
            torsion = np.zeros(len(sub_fs), dtype=np.float64)
            torsion[valid_mask] = np.sum(cross12[valid_mask] * d3[valid_mask], axis=1) / norm_sq[valid_mask]

            fs_hits = []
            used_fs = set()
            win_fs = 6
            for i in range(2, len(sub_fs) - win_fs - 2):
                if i in used_fs or not np.all(valid_mask[i : i + win_fs]):
                    continue
                t_win = torsion[i : i + win_fs]
                t_mean = _safe_float(np.mean(t_win))
                t_std = _safe_float(np.std(t_win))
                if abs(t_mean) < 0.05:
                    continue
                rel_t = t_std / abs(t_mean)
                if rel_t < 0.12:
                    for k in range(i, i + win_fs):
                        used_fs.add(k)
                    mems = sub_fs[i : i + win_fs]
                    handedness = "Right-Handed Helix (τ > 0)" if t_mean > 0 else "Left-Handed Helix (τ < 0)"
                    s0 = str(mems[0]) if len(str(mems[0])) <= 11 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                    s1 = str(mems[-1]) if len(str(mems[-1])) <= 11 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                    sc = min(99, max(90, int(round(98 - 65 * rel_t))))
                    fs_hits.append((
                        -rel_t, sc, f"{handedness} (τ={t_mean:+.3f})",
                        mems,
                        f"[Frenet Helix τ={t_mean:+.3f} | σ/|τ|={rel_t:.3f}] {s0} -> {s1}",
                        (
                            f"FRENET-SERRET TORSION & HELICAL COIL (τ_torsion = const):\n"
                            f"Helical Chirality: {handedness}\n"
                            f"Mean Discrete Torsion τ = ((X' × X'') · X''') / |X' × X''|²: {t_mean:+.5f}\n"
                            f"Torsion Stability (Relative Spread σ_τ / |τ|): {rel_t:.5f} (σ_τ = {t_std:.5f})\n"
                            f"Helical Prime Sequence ({win_fs} primes): {mems}"
                        )
                    ))

            fs_hits.sort(reverse=True)
            for _key, sc, t_lbl, mems, summ, det in fs_hits[:28]:
                patterns.append({
                    "category": "Frenet-Serret Torsion & Helical Coils",
                    "type": t_lbl,
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
    except Exception:
        pass
    # Spectral Fourier / Mellin Resonance Peaks: S(p) = -sum_{gamma_k} cos(gamma_k ln p) / sqrt(1/4 + gamma_k^2)
    try:
        if n >= 8:
            sub_ml = primes[:500]
            ln_ml = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_ml
            ], dtype=np.float64)
            gammas_ml = np.array(ZETA_ZEROS[:25], dtype=np.float64)
            weights_ml = 1.0 / np.sqrt(0.25 + gammas_ml ** 2)
            # S(p) = -sum cos(gamma_k * ln p) / sqrt(1/4 + gamma_k^2)
            phase_mat = np.outer(ln_ml, gammas_ml)
            s_mellin = -np.sum(np.cos(phase_mat) * weights_ml[None, :], axis=1)
            s_mean = _safe_float(np.mean(s_mellin))
            s_std = max(_safe_float(np.std(s_mellin)), 1e-6)
            z_scores = (s_mellin - s_mean) / s_std

            ml_hits = []
            for idx_m in range(len(sub_ml)):
                s_val = _safe_float(s_mellin[idx_m])
                z_val = _safe_float(z_scores[idx_m])
                is_local_peak = (
                    (idx_m == 0 or s_mellin[idx_m] >= s_mellin[idx_m - 1]) and
                    (idx_m == len(sub_ml) - 1 or s_mellin[idx_m] >= s_mellin[idx_m + 1])
                )
                if is_local_peak and z_val >= 1.25:
                    p_m = sub_ml[idx_m]
                    s_p = str(p_m) if len(str(p_m)) <= 16 else f"{str(p_m)[:7]}..{str(p_m)[-7:]}"
                    sc = min(99, max(90, int(round(86 + 5.0 * z_val))))
                    ml_hits.append((
                        s_val, z_val, sc, [p_m],
                        f"[Mellin Spike S(p)={s_val:+.4f} | Z={z_val:+.2f}σ] p={s_p}",
                        (
                            f"SPECTRAL FOURIER / MELLIN RESONANCE PEAK:\n"
                            f"Resonant Spike Prime p: {p_m}\n"
                            f"Explicit-Formula Oscillatory Sum S(p) = -Σ cos(γ_k ln p) / √(¼ + γ_k²): {s_val:+.6f}\n"
                            f"Spectral Prominence Z-Score: {z_val:+.3f}σ above ensemble mean ({s_mean:+.5f})\n"
                            f"Active Riemann Zeta Zero Modes: {len(gammas_ml)} harmonics (γ₁..γ₂₅)"
                        )
                    ))

            ml_hits.sort(reverse=True)
            for s_val, z_val, sc, mems, summ, det in ml_hits[:28]:
                patterns.append({
                    "category": "Spectral Fourier / Mellin Resonance Peaks",
                    "type": f"Mellin Resonance Spike (S={s_val:+.4f}, +{z_val:.2f}σ)",
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
    except Exception:
        pass
    # GUE Level-Repulsion Avoided Crossings: s_n = (p_{n+1} - p_n) / ln(p_n) near Wigner Surmise Peak s ~ 1.0
    try:
        if n >= 6:
            sub_gue = primes[:500]
            ln_gue = [
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_gue
            ]
            spacings = []
            for i in range(len(sub_gue) - 1):
                s_n = (sub_gue[i + 1] - sub_gue[i]) / max(ln_gue[i], 1e-6)
                spacings.append(s_n)

            gue_hits = []
            # 1. Multi-prime GUE Wigner-locked chains (3+ consecutive spacings clustered near s ~ 1.0)
            i = 0
            while i < len(spacings) - 2:
                if abs(spacings[i] - 1.0) <= 0.14 and abs(spacings[i + 1] - 1.0) <= 0.14:
                    j = i + 2
                    while j < len(spacings) and abs(spacings[j] - 1.0) <= 0.14:
                        j += 1
                    win_s = spacings[i:j]
                    mems = sub_gue[i : j + 1]
                    mean_s = _safe_float(np.mean(win_s))
                    max_dev = max(abs(x - 1.0) for x in win_s)
                    # GUE Wigner surmise density P(s) = (32 / pi^2) * s^2 * exp(-4 s^2 / pi)
                    w_dens = (32.0 / (math.pi ** 2)) * (mean_s ** 2) * math.exp(-4.0 * (mean_s ** 2) / math.pi)
                    sc = min(99, max(91, int(round(93 + 2 * len(win_s) - 25 * max_dev))))
                    s0 = str(mems[0]) if len(str(mems[0])) <= 11 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                    s1 = str(mems[-1]) if len(str(mems[-1])) <= 11 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                    gue_hits.append((
                        1, len(win_s), -max_dev, sc,
                        f"GUE Wigner-Locked Chain (len={len(mems)}, ⟨s⟩={mean_s:.3f})",
                        mems,
                        f"[GUE Chain len={len(mems)} | ⟨s⟩={mean_s:.3f}] {s0} -> {s1}",
                        (
                            f"GUE LEVEL-REPULSION WIGNER-LOCKED CHAIN:\n"
                            f"Avoided-Crossing Prime Chain ({len(mems)} primes): {mems}\n"
                            f"Normalized Spacings s_n = (p_{{n+1}} - p_n) / ln(p_n): {[round(x, 4) for x in win_s]}\n"
                            f"Mean Normalized Spacing ⟨s⟩: {mean_s:.5f} (Max |s_n - 1.0| = {max_dev:.5f})\n"
                            f"GUE Wigner Surmise Density P_GUE(⟨s⟩) = (32/π²)s²e^(-4s²/π): {w_dens:.5f}"
                        )
                    ))
                    i = j
                else:
                    i += 1

            # 2. Tightest single avoided-crossing pairs (|s_n - 1.0| < 0.035)
            for idx_g, s_val in enumerate(spacings):
                dev = abs(s_val - 1.0)
                if dev < 0.035:
                    p1, p2 = sub_gue[idx_g], sub_gue[idx_g + 1]
                    w_dens = (32.0 / (math.pi ** 2)) * (s_val ** 2) * math.exp(-4.0 * (s_val ** 2) / math.pi)
                    sc = min(98, max(90, int(round(98 - 200 * dev))))
                    s_pair = f"({p1}, {p2})" if len(str(p2)) <= 12 else f"{str(p1)[:6]}..{str(p2)[-6:]}"
                    gue_hits.append((
                        0, 1, -dev, sc,
                        f"GUE Avoided Crossing (s_n={s_val:.4f})",
                        [p1, p2],
                        f"[GUE Avoided Crossing | s={s_val:.4f}] {s_pair}",
                        (
                            f"GUE LEVEL-REPULSION AVOIDED CROSSING:\n"
                            f"Prime Pair (p_n, p_{{n+1}}): ({p1}, {p2}) | Gap Δp = {p2 - p1}\n"
                            f"Normalized Spacing s_n = (p_{{n+1}} - p_n) / ln(p_n): {s_val:.6f} (|s_n - 1.0| = {dev:.6f})\n"
                            f"GUE Wigner Surmise Density P_GUE(s_n) = (32/π²)s²e^(-4s²/π): {w_dens:.5f}"
                        )
                    ))

            gue_hits.sort(reverse=True)
            for _tier, _clen, _ndev, sc, t_lbl, mems, summ, det in gue_hits[:28]:
                patterns.append({
                    "category": "GUE Level-Repulsion Avoided Crossings",
                    "type": t_lbl,
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
    except Exception:
        pass
    # Prime Gas Partition Function & Free-Energy Minima: Z(beta) = sum p^{-beta}, S = -sum w_i ln w_i
    try:
        if n >= 8:
            sub_pg = primes[:500]
            ln_pg = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in sub_pg
            ], dtype=np.float64)
            win_pg = 6
            beta_val = 1.5  # Supercritical Bost-Connes regime (beta > 1)
            s_max = _safe_log(_safe_float(win_pg))
            pg_records = []

            for i in range(len(sub_pg) - win_pg + 1):
                ln_w = ln_pg[i : i + win_pg]
                # Shift by min(ln_w) for exact numerical stability on arbitrarily large primes
                ln_shift = ln_w - _safe_float(np.min(ln_w))
                boltz = np.exp(-beta_val * ln_shift)
                z_shifted = _safe_float(np.sum(boltz))
                weights = boltz / max(z_shifted, 1e-300)
                entropy_s = _safe_float(-np.sum(weights * np.log(np.maximum(weights, 1e-300))))
                ln_z = -beta_val * _safe_float(np.min(ln_w)) + _safe_log(max(z_shifted, 1e-300))
                free_energy = -ln_z / beta_val
                s_ratio = entropy_s / s_max
                pg_records.append((s_ratio, entropy_s, free_energy, ln_z, _safe_float(weights[0]), i))

            if pg_records:
                ratios = np.array([r[0] for r in pg_records], dtype=np.float64)
                r_mean = _safe_float(np.mean(ratios))
                r_std = max(_safe_float(np.std(ratios)), 1e-6)
                pg_hits = []
                used_pg = set()

                for s_ratio, entropy_s, free_energy, ln_z, w0, idx_p in sorted(pg_records):
                    if idx_p in used_pg:
                        continue
                    z_drop = (r_mean - s_ratio) / r_std
                    if z_drop >= 1.15 or s_ratio <= 0.88:
                        for k in range(max(0, idx_p - 2), idx_p + 3):
                            used_pg.add(k)
                        mems = sub_pg[idx_p : idx_p + win_pg]
                        sc = min(99, max(90, int(round(90 + 4.5 * max(z_drop, 0.5)))))
                        s0 = str(mems[0]) if len(str(mems[0])) <= 11 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                        s1 = str(mems[-1]) if len(str(mems[-1])) <= 11 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                        pg_hits.append((
                            -s_ratio, sc,
                            f"Low-Entropy Crystalline Window (S={entropy_s:.4f}, S/S_max={s_ratio:.3f})",
                            mems,
                            f"[Prime Gas S={entropy_s:.4f} | Z_drop=-{z_drop:.2f}σ] {s0} -> {s1}",
                            (
                                f"PRIME GAS PARTITION FUNCTION & FREE-ENERGY MINIMUM (Z(β) = Σ p^(-β)):\n"
                                f"Crystalline Prime Window ({win_pg} primes): {mems}\n"
                                f"Inverse Temperature β: {beta_val:.2f} | Log Partition Function ln Z(β): {ln_z:+.5f}\n"
                                f"Helmholtz Free Energy F(β) = -(1/β) ln Z(β): {free_energy:+.5f}\n"
                                f"Thermal Entropy S = -Σ w_i ln w_i: {entropy_s:.5f} (Max S_max = {s_max:.5f}, Ratio = {s_ratio:.4f})\n"
                                f"Ground-State Boltzmann Occupancy w₁ = p₁^(-β)/Z(β): {w0:.4f} (Entropy Drop: {z_drop:.2f}σ)"
                            )
                        ))

                pg_hits.sort(reverse=True)
                for _key, sc, t_lbl, mems, summ, det in pg_hits[:28]:
                    patterns.append({
                        "category": "Prime Gas Partition Function & Free-Energy Minima",
                        "type": t_lbl,
                        "score": sc,
                        "members": mems,
                        "summary": summ,
                        "detail": det
                    })
    except Exception:
        pass
    # p-Adic Ultrametric Clusters: |p_i - p_j|_q <= q^{-k} for q in {2, 3, 5, 7}
    try:
        if n >= 4:
            sub_pa = primes[:600]
            padic_hits = []
            # Search highest powers q^k first so deepest ultrametric balls take priority
            q_specs = [
                (2, [10, 9, 8, 7, 6]),
                (3, [6, 5, 4]),
                (5, [4, 3]),
                (7, [4, 3]),
            ]
            for q_base, k_list in q_specs:
                found_for_q = 0
                for k_pow in k_list:
                    mod_qk = q_base ** k_pow
                    buckets = {}
                    for p in sub_pa:
                        if p == q_base:
                            continue
                        rem = int(p % mod_qk)
                        buckets.setdefault(rem, []).append(p)
                    for rem, grp in buckets.items():
                        if len(grp) >= 3:
                            mems = grp[:8]
                            # Compute exact minimum q-adic valuation v_q(p_a - p_b) across the cluster
                            min_v = 999
                            for idx_a in range(len(mems) - 1):
                                diff_ab = abs(int(mems[idx_a + 1]) - int(mems[idx_a]))
                                v_cnt = 0
                                while diff_ab > 0 and diff_ab % q_base == 0:
                                    diff_ab //= q_base
                                    v_cnt += 1
                                if v_cnt < min_v:
                                    min_v = v_cnt
                            norm_val = _safe_float(q_base) ** (-min_v)
                            sc = min(99, max(91, int(round(88 + 2.2 * min_v + 0.8 * len(mems)))))
                            s0 = str(mems[0]) if len(str(mems[0])) <= 11 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                            s1 = str(mems[-1]) if len(str(mems[-1])) <= 11 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                            padic_hits.append((
                                min_v * _safe_log(q_base), len(mems), sc,
                                f"{q_base}-Adic Ball |Δp|_{q_base} ≤ {q_base}^(-{min_v}) (mod {q_base}^{min_v} ≡ {rem % (q_base ** min_v)})",
                                mems,
                                f"[{q_base}-Adic k={min_v} | n={len(mems)} | ≡{rem % (q_base ** min_v)} (mod {q_base}^{min_v})] {s0}..{s1}",
                                (
                                    f"P-ADIC ULTRAMETRIC CLUSTER (|p_i - p_j|_q ≤ q^(-k)):\n"
                                    f"Ultrametric Prime Base q: {q_base} | Valuation Depth k = v_{q_base}(Δp): {min_v}\n"
                                    f"Ultrametric Diameter |p_i - p_j|_{q_base} = {q_base}^(-{min_v}): {norm_val:.8e}\n"
                                    f"Shared p-Adic Congruence Class: p ≡ {rem % (q_base ** min_v)} (mod {q_base}^{min_v} = {q_base ** min_v})\n"
                                    f"Cluster Members ({len(mems)} primes): {mems}"
                                )
                            ))
                            found_for_q += 1
                    if found_for_q >= 7:
                        break

            padic_hits.sort(reverse=True)
            for _depth, _cnt, sc, t_lbl, mems, summ, det in padic_hits[:28]:
                patterns.append({
                    "category": "p-Adic Ultrametric Clusters",
                    "type": t_lbl,
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
    except Exception:
        pass
    # Galois / Quadratic Reciprocity & Gaussian Prime\n    Norms: p = a^2 + b^2, theta = arctan(b/a)
    try:
        def _isqrt_int(val):
            if hasattr(math, "isqrt"):
                return math.isqrt(val)
            if val <= 0:
                return 0
            x = 1 << ((val.bit_length() + 1) >> 1)
            while True:
                y = (x + val // x) >> 1
                if y >= x:
                    return x
                x = y

        def _split_gaussian_prime(p_int):
            p_int = int(p_int)
            if p_int <= 2 or (p_int & 3) != 1:
                return None
            exp = (p_int - 1) >> 2
            x0 = None
            for base in (2, 3, 5, 6, 7, 10, 11, 13, 17, 19, 23, 29, 31, 37, 41):
                r = pow(base, exp, p_int)
                if (r * r) % p_int == p_int - 1:
                    x0 = r if r <= (p_int >> 1) else p_int - r
                    break
            if x0 is None:
                return None
            a_c, b_c = p_int, x0
            limit = _isqrt_int(p_int)
            while b_c > limit:
                a_c, b_c = b_c, a_c % b_c
            rem_sq = p_int - b_c * b_c
            a_leg = _isqrt_int(rem_sq)
            if a_leg * a_leg == rem_sq:
                return (max(a_leg, b_c), min(a_leg, b_c))
            return None

        if n >= 3:
            sub_gp = primes[:1200]
            gp_list = []
            for p in sub_gp:
                p_i = int(p)
                if p_i.bit_length() <= 2048 and (p_i & 3) == 1:
                    ab = _split_gaussian_prime(p_i)
                    if ab is not None:
                        a_v, b_v = ab
                        # High-precision ratio b/a works even for huge multi-hundred-digit primes
                        ratio = _safe_float(b_v) / _safe_float(a_v) if a_v.bit_length() < 900 else _safe_float((b_v * 10**15) // a_v) / 1e15
                        theta = math.atan(ratio)
                        gp_list.append((theta, p_i, a_v, b_v))

            gp_list.sort(key=lambda t: t[0])
            gauss_hits = []
            used_gp = set()
            win_gp = 5 if len(gp_list) >= 80 else (4 if len(gp_list) >= 25 else 3)
            max_span = 0.022 if len(gp_list) >= 80 else (0.045 if len(gp_list) >= 25 else 0.09)

            for i in range(len(gp_list) - win_gp + 1):
                if i in used_gp:
                    continue
                grp = gp_list[i : i + win_gp]
                span_rad = grp[-1][0] - grp[0][0]
                if span_rad <= max_span:
                    for k in range(i, i + win_gp):
                        used_gp.add(k)
                    mems = [g[1] for g in grp]
                    mean_th = _safe_float(np.mean([g[0] for g in grp]))
                    mean_deg = math.degrees(mean_th)
                    span_deg = math.degrees(span_rad)
                    splits_str = ", ".join([
                        f"{g[1]}={g[2]}²+{g[3]}²" if len(str(g[1])) <= 14 else f"{str(g[1])[:5]}..{str(g[1])[-5:]}=a²+b²"
                        for g in grp
                    ])
                    sc = min(99, max(90, int(round(99 - 350 * span_rad))))
                    s0 = str(mems[0]) if len(str(mems[0])) <= 11 else f"{str(mems[0])[:5]}..{str(mems[0])[-5:]}"
                    s1 = str(mems[-1]) if len(str(mems[-1])) <= 11 else f"{str(mems[-1])[:5]}..{str(mems[-1])[-5:]}"
                    gauss_hits.append((
                        -span_rad, sc,
                        f"Gaussian Ray Cluster (θ={mean_deg:.2f}°, Δθ={span_deg:.3f}°)",
                        mems,
                        f"[Gaussian θ={mean_deg:.2f}° | Δθ={span_deg:.3f}°] {s0}..{s1}",
                        (
                            f"GALOIS / QUADRATIC RECIPROCITY & GAUSSIAN PRIME NORMS (p = a² + b²):\n"
                            f"Mean Gaussian Phase Angle θ = arctan(b/a): {mean_th:.6f} rad ({mean_deg:.3f}°)\n"
                            f"Angular Ray Spread Δθ across {win_gp} primes: {span_rad:.6f} rad ({span_deg:.4f}°)\n"
                            f"Conjugate Gaussian Factorizations (a + bi)(a - bi): {splits_str}\n"
                            f"Galois Splitting Condition: (-1 / p) = +1 (p ≡ 1 mod 4)"
                        )
                    ))

            gauss_hits.sort(reverse=True)
            for _key, sc, t_lbl, mems, summ, det in gauss_hits[:28]:
                patterns.append({
                    "category": "Galois / Quadratic Reciprocity & Gaussian Prime Norms",
                    "type": t_lbl,
                    "score": sc,
                    "members": mems,
                    "summary": summ,
                    "detail": det
                })
    except Exception:
        pass
    patterns.sort(key=lambda d: -d.get("score", 0))

    # --- Exact Manuscript Psi_137(n) & Psi_137^ent(n, m) ---
    try:
        if n >= 1:
            alpha_inv = 137.035999177
            alpha_inv_sq = alpha_inv * alpha_inv
            gammas_ms = np.array(ZETA_ZEROS[:10], dtype=np.float64)
            K_modes = len(gammas_ms)
            J_coup = 0.25
            cand_ms = primes[:min(n, 120)]
            ln_ms = np.array([
                p.bit_length() * 0.6931471805599453 if p.bit_length() > 500 else _safe_log(max(_safe_float(p), 2.0))
                for p in cand_ms
            ], dtype=np.float64)
            psi_spec = np.mean(np.cos(np.outer(ln_ms - _safe_log(alpha_inv), gammas_ms)), axis=1)

            ind_total = np.zeros(len(cand_ms), dtype=np.float64)
            traj_labels = []
            for idx_p, p_val in enumerate(cand_ms):
                p_int = int(p_val)
                t_hits = []
                if (p_int - 2) in p_set or (p_int + 2) in p_set:
                    t_hits.append("T_twin")
                if (p_int - 4) in p_set or (p_int + 4) in p_set:
                    t_hits.append("T_cousin")
                if (p_int - 6) in p_set or (p_int + 6) in p_set:
                    t_hits.append("T_sexy")
                if (2 * p_int + 1) in p_set or (2 * p_int - 1) in p_set or ((p_int - 1) % 2 == 0 and ((p_int - 1) // 2) in p_set):
                    t_hits.append("T_cunningham")
                if p_int > 2 and (((p_int + 1) & p_int) == 0 or ((p_int - 1) & (p_int - 2)) == 0):
                    t_hits.append("T_mersenne_fermat")
                if str(p_int).startswith("137"):
                    t_hits.append("T_137_anchor")
                ind_total[idx_p] = 1.0 + float(len(t_hits))
                traj_labels.append(["1_S"] + t_hits)

            psi_137_full = ind_total + psi_spec
            patterns = [pt for pt in patterns if pt.get("category") != "Algebraic-Spectral Superposition — Ψ₁₃₇(n)"]
            ranked_18 = sorted(range(len(cand_ms)), key=lambda i: _safe_float(psi_137_full[i]), reverse=True)
            for idx_p in ranked_18[:24]:
                p_val = cand_ms[idx_p]
                ps_s = _safe_float(psi_spec[idx_p])
                ps_full = _safe_float(psi_137_full[idx_p])
                ind_v = int(ind_total[idx_p])
                p_str = str(p_val) if len(str(p_val)) <= 22 else f"{str(p_val)[:10]}...{str(p_val)[-10:]}"
                patterns.append({
                    "category": "Algebraic-Spectral Superposition — Ψ₁₃₇(n)",
                    "type": f"Algebraic-Spectral Superposition Ψ₁₃₇(n) = {ps_full:+.4f} (Ind={ind_v}, Ψ_spec={ps_s:+.4f})",
                    "score": min(99, max(86, int(round(84 + 4.0 * ind_v + 12.0 * ps_s)))),
                    "members": [p_val],
                    "summary": f"[Algebraic-Spectral Superposition Ψ₁₃₇={ps_full:+.4f} | Ind={ind_v} | Ψ_spec={ps_s:+.4f}] p={p_str}",
                    "detail": (
                        f"ALGEBRAIC-SPECTRAL SUPERPOSITION Ψ₁₃₇(n):\n"
                        f"Ψ₁₃₇(n) = 1_S(n) + Σ_{{j∈E}} 1_{{T_j}}(n) + (1/K) Σ cos(ω_k ln(n / α⁻¹))\n"
                        f"Candidate Prime n: {p_val}\n"
                        f"Discrete Indicator Sum: {ind_v} ({', '.join(traj_labels[idx_p])})\n"
                        f"Pure-Spectral Envelope Ψ_spec(n): {ps_s:+.6f} (Bounds: [-1, +1])\n"
                        f"Total Operator Amplitude Ψ₁₃₇(n): {ps_full:+.6f}\n"
                        f"CODATA 2022 Anchor α⁻¹: {alpha_inv} | Riemann Modes K: {K_modes}"
                    )
                })

            if len(cand_ms) >= 2:
                patterns = [pt for pt in patterns if pt.get("category") != "Bipartite Entangled Superposition — Ψ₁₃₇^ent(n, m)"]
                top_sub = ranked_18[:36]
                ent_hits = []
                for ii in range(len(top_sub)):
                    for jj in range(ii + 1, len(top_sub)):
                        ia, ib = top_sub[ii], top_sub[jj]
                        ln_prod = ln_ms[ia] + ln_ms[ib] - _safe_log(alpha_inv_sq)
                        pair_coh = _safe_float(np.mean(np.cos(ln_prod * gammas_ms)))
                        psi_ent_full = _safe_float(psi_137_full[ia] + psi_137_full[ib] + J_coup * pair_coh)
                        psi_ent_spec = _safe_float(psi_spec[ia] + psi_spec[ib] + J_coup * pair_coh)
                        if pair_coh >= 0.60:
                            ent_hits.append((pair_coh, psi_ent_full, psi_ent_spec, cand_ms[ia], cand_ms[ib]))
                ent_hits.sort(reverse=True)
                for pair_coh, psi_ent_full, psi_ent_spec, p1, p2 in ent_hits[:24]:
                    sc = min(99, max(91, int(round(88 + 11 * pair_coh))))
                    s1 = str(p1) if len(str(p1)) <= 12 else f"{str(p1)[:5]}..{str(p1)[-5:]}"
                    s2 = str(p2) if len(str(p2)) <= 12 else f"{str(p2)[:5]}..{str(p2)[-5:]}"
                    patterns.append({
                        "category": "Bipartite Entangled Superposition — Ψ₁₃₇^ent(n, m)",
                        "type": f"Bipartite Entangled Superposition Ψ₁₃₇^ent(n, m) = {psi_ent_full:+.4f} (C_pair={pair_coh:+.4f})",
                        "score": sc,
                        "members": [p1, p2],
                        "summary": f"[Bipartite Entangled Superposition Ψ₁₃₇^ent={psi_ent_full:+.3f} | Ψ_spec^ent={psi_ent_spec:+.3f} | C_pair={pair_coh:+.4f}] ({s1}, {s2})",
                        "detail": (
                            f"BIPARTITE ENTANGLED SUPERPOSITION Ψ₁₃₇^ent(n, m):\n"
                            f"Ψ₁₃₇^ent(n, m) = Ψ₁₃₇(n) + Ψ₁₃₇(m) + (J/K) Σ cos(ω_k ln(nm / α⁻²))\n"
                            f"Entangled Prime Pair (n, m): ({p1}, {p2})\n"
                            f"Joint Phase Coherence (1/K) Σ cos(ω_k ln(nm / α⁻²)): {pair_coh:+.6f}\n"
                            f"Pure-Spectral Envelope Ψ_spec^ent(n, m) (Bound |Ψ_spec^ent| ≤ 2 + J = {2.0 + J_coup:.2f}): {psi_ent_spec:+.6f}\n"
                            f"Total Entangled Amplitude Ψ₁₃₇^ent(n, m) (J={J_coup}): {psi_ent_full:+.6f}\n"
                            f"CODATA 2022 Anchor α⁻²: {alpha_inv_sq:.6f} | Riemann Modes K: {K_modes}"
                        )
                    })
    except Exception:
        pass

    # --- Physics (Quantum Chaos): Dyson-Mehta Spectral Rigidity Delta_3(L) & Spectral Form Factor K(tau) ---
    if n >= 16:
        win_len = 16
        step_sz = max(4, n // 45)
        taus = np.linspace(0.05, 1.0, 20)
        for start_i in range(0, n - win_len + 1, step_sz):
            sub_p = np.asarray([_to_int64_safe(_v) for _v in primes[start_i : start_i + win_len]], dtype=np.int64)
            u = np.log(sub_p.astype(float))
            u_span = max(_safe_float(u[-1] - u[0]), 1e-9)
            u_unfold = (u - u[0]) * (_safe_float(win_len - 1) / u_span)
            L_val = _safe_float(win_len - 1)
            stair = np.arange(win_len, dtype=float)
            A_mat = np.column_stack([u_unfold, np.ones(win_len)])
            coef, _, _, _ = np.linalg.lstsq(A_mat, stair, rcond=None)
            delta_3 = _safe_float(np.mean((stair - (A_mat @ coef)) ** 2))
            poisson_d3 = L_val / 15.0
            rigidity_ratio = poisson_d3 / max(delta_3, 1e-6)
            phase_mat = np.exp(2j * np.pi * np.outer(u_unfold, taus))
            k_tau_vals = (np.abs(np.sum(phase_mat, axis=0)) ** 2) / _safe_float(win_len)
            peak_idx = int(np.argmax(k_tau_vals))
            peak_k = _safe_float(k_tau_vals[peak_idx])
            peak_tau = _safe_float(taus[peak_idx])
            if rigidity_ratio >= 1.8:
                chaos_score = round(min(99.9, 62.0 + 14.0 * math.log1p(rigidity_ratio) + 2.5 * min(peak_k, 8.0)), 1)
                patterns.append({
                    "category": "Dyson—Mehta Spectral Rigidity Δ₃(L) & Spectral Form Factor K(τ)",
                    "type": "Dyson-Mehta Delta_3(L) & K(tau) Spectral Rigidity",
                    "score": chaos_score,
                    "members": [int(x) for x in sub_p],
                    "detail": (
                        f"Window [{int(sub_p[0])}..{int(sub_p[-1])}] (N={win_len}): "
                        f"Dyson-Mehta Delta_3(L={L_val:.0f}) = {delta_3:.4f} vs. Poisson noise {poisson_d3:.4f} "
                        f"({rigidity_ratio:.2f}x stiffer than random) | Peak Spectral Form Factor K(tau={peak_tau:.2f}) = {peak_k:.3f}."
                    )
                })
    # --- Montgomery-Odlyzko Pair Correlation R_2(x) ---
    try:
        patterns.extend(_compute_montgomery_odlyzko_r2(primes, max_items=80))
    except Exception as _mo_ex:
        print("[Montgomery-Odlyzko Hunt Notice]", _mo_ex)

    return patterns


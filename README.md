# Prime Spectral Workbench

[![Latest Release](https://shields.io/github/v/release/Eb0nyR0se/Prime-Spectral-Workbench)](https://github.com/Eb0nyR0se/Prime-Spectral-Workbench/releases/latest) [![Python](https://shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://python.org) [![License: CC BY 4.0](https://shields.io/badge/License-CC_BY_4.0-lightgrey.svg)](https://creativecommons.org)
![Prime Spectral Workbench](docs/Prime_Workbench.png)

An interactive 3D Riemann-Zeta sphere, prime constellation explorer, spectral coherence analyzer, and probable-primality (PRP) verification workbench built with Python, PyQt6, PyQtGraph, NumPy, and SciPy.

## Features

- **Interactive 3D Projections:** Explore prime distributions across Riemann-Zeta Prime Circles, Mod-30 Wheel Circles, Sacks Quadratic Spirals, Golden-Angle Phyllotaxis (Vogel Spirals), String Worldsheets, and Zeta Longitude/Latitude maps.
- **Live Riemann Zero Modulation:** Sweep `N_zeros` (`1..100`) in real time to observe constructive and destructive interference across non-trivial Riemann zeta zero harmonics.
- **Coherence & Physics Pattern Hunter:** Detect prime constellations (`k >= 2`), Cunningham chains (`2p +/- 1`), Hardy-Littlewood singular series `S(H)`, Montgomery-Odlyzko pair correlations `R_2(x)`, Berry-Keating eigenstates, Dyson-Mehta spectral rigidity `Delta_3(L)`, CHSH Bell inequality violations, GUE level-repulsion chains, and `p`-adic ultrametric clusters.
- **Live PRP Candidate Scanner:** Screen single integers, `k*b^n +/- c` expressions, or candidate files with trial division, Miller-Rabin / `gmpy2`, and external FFT provers (`pfgw64` / `prst`) with real-time complexity estimation.
- **Harmonic Audio & Capture Tools:** Synthesize just-intonation chords from prime clusters and export cropped PNG screenshots, MP4/GIF recordings, and CSV pattern reports.

## Project Structure

- `prime_workbench.py` - Application entry point
- `prime_workbench/math_engine.py` - Symbolic MegaPrime arithmetic, Zeta projections & Hardy-Littlewood math
- `prime_workbench/prp_scanner.py` - Wheel pre-sieve, Miller-Rabin & external FFT PRP runner
- `prime_workbench/pattern_hunt.py` - Algebraic, spectral & quantum-chaos pattern solvers
- `prime_workbench/audio_engine.py` - Harmonic chord synthesis & async playback
- `prime_workbench/ui_window.py` - PyQt6 / PyQtGraph 3D GUI, dossiers & interactive controls
- `prime_vault.db` - Preloaded prime database

## Quick Start

1. Install dependencies: `pip install -r requirements.txt`
2. Launch the workbench: `python prime_workbench.py`

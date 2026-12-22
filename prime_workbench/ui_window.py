import os, sys, re, math, json, csv, sqlite3, traceback
from datetime import datetime
from collections import defaultdict, deque, Counter
import numpy as np
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from . import math_engine as _math_engine
globals().update({k: v for k, v in vars(_math_engine).items() if not k.startswith('__')})
from . import prp_scanner as _prp_scanner
globals().update({k: v for k, v in vars(_prp_scanner).items() if not k.startswith('__')})
from . import audio_engine as _audio_engine
globals().update({k: v for k, v in vars(_audio_engine).items() if not k.startswith('__')})
from . import pattern_hunt as _pattern_hunt
globals().update({k: v for k, v in vars(_pattern_hunt).items() if not k.startswith('__')})
class PrimeLoaderWorker(QtCore.QThread):
    @staticmethod
    def _fast_is_prime(n):
        if n < 2:
            return False
        if n in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
            return True
        if (n & 1) == 0 or (n % 3) == 0 or (n % 5) == 0:
            return False
        if n < 2**64:
            d = n - 1
            s = (d & -d).bit_length() - 1
            d >>= s
            for a in (2, 325, 9375, 28178, 450775, 9780504, 1795265022):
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
        return pow(2, n - 1, n) == 1
    progress = QtCore.pyqtSignal(int, str)
    finished_data = QtCore.pyqtSignal(object, list, dict, list)
    failed = QtCore.pyqtSignal(str)

    def __init__(self, filepaths, max_primes, n_zeros):
        super().__init__()
        self.filepaths = filepaths
        self.max_primes = max_primes
        self.n_zeros = n_zeros

    def run(self):
        import os, sys, time, pickle, tempfile, subprocess
        req_fd, req_path = tempfile.mkstemp(prefix="ph_req_", suffix=".pkl")
        res_fd, res_path = tempfile.mkstemp(prefix="ph_res_", suffix=".pkl")
        stat_path = res_path + ".status"
        os.close(req_fd)
        os.close(res_fd)
        try:
            with open(req_path, "wb") as f:
                pickle.dump({
                    "filepaths": list(self.filepaths),
                    "max_primes": int(self.max_primes),
                    "n_zeros": int(self.n_zeros),
                    "stat_path": stat_path,
                }, f)

            creationflags = 0x08000000 if os.name == "nt" else 0
            proc = subprocess.Popen(
                [sys.executable, "-u", os.path.abspath(__file__), "--child-worker", req_path, res_path],
                creationflags=creationflags
            )

            t0 = time.monotonic()
            last_pct = 8
            last_msg = f"Loading {len(self.filepaths)} file(s)..."
            self.progress.emit(last_pct, last_msg)

            while proc.poll() is None:
                time.sleep(0.08)
                if os.path.exists(stat_path):
                    try:
                        with open(stat_path, "r", encoding="utf-8") as sf:
                            raw = sf.read().strip()
                        if "|" in raw:
                            p_str, m_str = raw.split("|", 1)
                            last_pct = max(last_pct, min(98, int(p_str)))
                            last_msg = m_str
                    except Exception:
                        pass
                else:
                    if last_pct < 40:
                        last_pct += 2
                self.progress.emit(last_pct, last_msg)
                if (time.monotonic() - t0) > 600.0:
                    proc.kill()
                    self.failed.emit(f"File loader timed out after 600s at stage: {last_msg}")
                    return

            if not os.path.exists(res_path) or os.path.getsize(res_path) == 0:
                self.failed.emit(f"Background loader exited early (rc={proc.returncode}) at stage: {last_msg}")
                return

            with open(res_path, "rb") as f:
                out = pickle.load(f)

            if not out.get("ok"):
                self.failed.emit(out.get("err", "Unknown error while loading prime files."))
                return

            self.progress.emit(100, "Finalizing 3D prime sphere...")
            self.finished_data.emit(out["data"], out["filepaths"], out["counts"], out["patterns"])
        except Exception as exc:
            import traceback as _tb
            self.failed.emit(f"{exc}\n\n{_tb.format_exc()[-600:]}")
        finally:
            for tmp_p in (req_path, res_path, stat_path):
                try:
                    if os.path.exists(tmp_p):
                        os.remove(tmp_p)
                except Exception:
                    pass

class FileLoadWorker(QtCore.QThread):
    progress_sig = QtCore.pyqtSignal(str)
    finished_sig = QtCore.pyqtSignal(object, str)
    error_sig = QtCore.pyqtSignal(str)

    def __init__(self, loader_fn, paths, parent=None):
        super().__init__(parent)
        self.loader_fn = loader_fn
        self.paths = list(paths)

    def run(self):
        try:
            self.progress_sig.emit(f"Uploading {len(self.paths)} file(s) in background...")
            res = self.loader_fn(self.paths)
            self.finished_sig.emit(res, f"Loaded {len(self.paths)} file(s).")
        except Exception as exc:
            self.error_sig.emit(str(exc))

class PrimeWorkbenchWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self._ui_ready = False
        self.setWindowTitle("PRIME NUMBERS & PHYSICS LAB")
        self.resize(1640, 960)
        self.setStyleSheet("""
            QMainWindow, QWidget { background-color: #090d16; color: #e2e8f0; font-family: 'Segoe UI'; }
            QPushButton { background-color: #1e293b; border: 1px solid #334155; padding: 7px 10px; border-radius: 5px; color: #f8fafc; font-weight: bold; }
            QPushButton:hover { background-color: #2563eb; border-color: #3b82f6; }
            QLineEdit, QSpinBox, QComboBox { background-color: #1e293b; border: 1px solid #334155; padding: 6px; border-radius: 5px; color: #f8fafc; }
            QTextEdit { background-color: #0f172a; border: 1px solid #334155; border-radius: 6px; color: #fef08a; font-family: 'Consolas'; font-size: 14px; padding: 10px; line-height: 1.35; }
            QProgressBar { background-color: #0f172a; border: 1px solid #334155; border-radius: 4px; text-align: center; color: #f8fafc; height: 16px; }
            QProgressBar::chunk { background-color: #0284c7; }
        """)

        self.files = []
        self.data = None
        self.worker = None
        self.vis_pts = None
        self.visible_indices = np.array([], dtype=int)
        self.hovered_idx = None
        self.pinned_idx = None
        self.pattern_members = []
        self.prp_beacons = []
        self.globe_yaw = 0.0
        self.globe_pitch = 1.45
        self.hunted_patterns = []
        for btn_name in ("btn_hunt", "hunt_btn", "action_hunt"):
            if hasattr(self, btn_name):
                b = getattr(self, btn_name)
                b.blockSignals(True)
                if b.isCheckable():
                    b.setChecked(False)
                b.setEnabled(True)
                b.blockSignals(False)
        self._sync_category_dropdown()
        self.filtered_patterns = []

        self._build_ui()
        self._install_360_globe_orbit()
        if QtWidgets.QApplication.instance() is not None:
            QtWidgets.QApplication.instance().setStyleSheet((QtWidgets.QApplication.instance().styleSheet() or "") + "\nQToolTip { background-color: #000000; color: #ffffff; border: 1px solid #38bdf8; padding: 5px 8px; }")
        target_audio_w = getattr(self, "chk_audio", None)
        if target_audio_w is None:
            for cb in self.findChildren(QtWidgets.QCheckBox):
                if "Audio" in cb.text() or "Audio" in cb.text():
                    target_audio_w = cb
                    self.chk_audio = cb
                    break
        if target_audio_w is None:
            for pb in self.findChildren(QtWidgets.QPushButton):
                if "Sweep Hunt" in pb.text():
                    target_audio_w = pb
                    break
        if target_audio_w is not None and not hasattr(self, "btn_play_chord"):
            self.btn_play_chord = QtWidgets.QPushButton("Play Chord")
            self.btn_play_chord.setToolTip("Play the active Polychord Cluster as a simultaneous chord + ascending arpeggio")
            self.btn_play_chord.setStyleSheet("QPushButton { background-color: #0284c7; color: #f8fafc; font-weight: bold; padding: 3px 8px; border-radius: 4px; } QPushButton:hover { background-color: #0ea5e9; }")
            self.btn_play_chord.clicked.connect(lambda: self._play_cluster_chord())
            placed = False
            for lay in self.findChildren(QtWidgets.QLayout):
                idx_a = lay.indexOf(target_audio_w)
                if idx_a >= 0:
                    lay.insertWidget(idx_a + 1, self.btn_play_chord)
                    if not hasattr(self, "slider_audio_vol"):
                        self.slider_audio_vol = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
                        self.slider_audio_vol.setRange(0, 100)
                        self.slider_audio_vol.setValue(60)
                        self.slider_audio_vol.setFixedWidth(58)
                        self.slider_audio_vol.setToolTip("Harmonic Audio & Play Chord Volume (0% - 100%)")
                        def _on_vol_changed(val):
                            global _AUDIO_GAIN
                            _AUDIO_GAIN = (val / 100.0) * 0.45
                        self.slider_audio_vol.valueChanged.connect(_on_vol_changed)
                        lay.insertWidget(idx_a + 2, self.slider_audio_vol)
                    placed = True
                    break
            if not placed and getattr(self, "info_panel", None) is not None:
                p_box = self.info_panel.parentWidget()
                if p_box is not None and p_box.layout() is not None:
                    p_box.layout().insertWidget(1, self.btn_play_chord)
        if hasattr(self, "cat_combo"):
            for c_opt in ["All Prime Clusters (k>=3)", "Large Clusters (k>=10)"]:
                if self.cat_combo.findText(c_opt) < 0:
                    self.cat_combo.addItem(c_opt)
        if hasattr(self, "class_filter"):
            def _on_left_cluster_desc(sel_txt):
                if sel_txt == "Titanic Prime (>=1000d)" and hasattr(self, "chk_baseline") and self.chk_baseline.isChecked():
                    if hasattr(self, "chk_show_all_primes"):
                        self.chk_show_all_primes.setChecked(True)
                        return
                if sel_txt == "Isolated Prime" and hasattr(self, "chk_isolated") and not self.chk_isolated.isChecked():
                    self.chk_isolated.blockSignals(True)
                    self.chk_isolated.setChecked(True)
                    self.chk_isolated.blockSignals(False)
                if getattr(self, "info_panel", None) is None or not self.data:
                    return
                if sel_txt in ("All Primes & Bridges", "All Prime Classes"):
                    if hasattr(self, "_refresh_startup_dossier"):
                        self._refresh_startup_dossier()
                    return
                m = self._match_custom_prime_class(sel_txt)
                matched_p = [self.data["primes"][k] for k in np.flatnonzero(m)]
                cnt = len(matched_p)
                self.pinned_idx = None
                title_hdr, math_def = CLASS_FILTER_DESCRIPTIONS.get(
                    sel_txt,
                    (sel_txt.upper(), f"Primes matching the {sel_txt} algebraic and spectral filter.")
                )
                preview_items = [
                    _prime_short_label(x) if (hasattr(x, "exact_digits") or _prime_digit_count(x) > 24) else f"{int(x):,}"
                    for x in matched_p[:40]
                ]
                preview = ", ".join(preview_items) + (" ..." if cnt > 40 else "")
                nl = chr(10)
                desc_txt = (
                    f"{title_hdr}{nl}"
                    f"Highlighted Nodes on Sphere: {cnt:,} / {len(m):,} primes{nl}{nl}"
                    f"MATHEMATICAL DEFINITIONS:{nl}"
                    f"{math_def}{nl}{nl}"
                    f"MATCHED {title_hdr} ({cnt:,}):{nl}"
                    f"{preview or 'None in active set'}"
                )
                self._opening_info_text = desc_txt
                self.info_panel.setText(desc_txt)
                if hasattr(self, "status_lbl"):
                    self.status_lbl.setText(f"{sel_txt}: {cnt:,} / {len(m):,} prime(s) highlighted.")

            self._cf_redraw_timer = QtCore.QTimer(self)
            self._cf_redraw_timer.setSingleShot(True)
            self._cf_redraw_timer.timeout.connect(self.redraw)
            self.class_filter.currentTextChanged.connect(_on_left_cluster_desc)
            self.class_filter.currentTextChanged.connect(lambda _t="": self._cf_redraw_timer.start(20))
        if hasattr(self, "class_filter"):
            existing_items = [self.class_filter.itemText(i) for i in range(self.class_filter.count())]
            for extra_cls in [
                "Entangled / Connected Cluster (k>=4)", "Percolation Web (k>=10)",
                "Palindromic/Emirp Prime",
                "Woodall / Pierpont Prime",
                "Wagstaff / Carol / Kynea Prime",
                "Fibonacci / Lucas / Pell Prime",
                "Balanced / Interprime (GUE Midpoint)",
                "Chen / Ramanujan Prime",
                "Wieferich / Wilson / Wolstenholme",
                "D-Brane / GUE Shell Bridge",
            ]:
                if extra_cls not in existing_items:
                    self.class_filter.addItem(extra_cls)
        self.hover_timer = QtCore.QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self._process_hover)
        self.last_mouse_scene_pos = None

        # [DISABLED AUTO-LOAD] self._auto_load()
        self.loaded_paths = []
        if getattr(self, 'files_box', None) is not None:
            self.files_box.clear()
        if getattr(self, 'lbl_status', None) is not None:
            self.lbl_status.setText("Ready — click 'Open File(s)...' or 'Merge File(s)...' to load primes.")
        self.files = []
        self.active_files = []
        self.loaded_paths = []
        if getattr(self, 'files_box', None) is not None:
            self.files_box.clear()
        if getattr(self, 'lbl_status', None) is not None:
            self.lbl_status.setText("Ready — click 'Open File(s)...' or 'Merge File(s)...' to load files.")
        self._ui_ready = True
        _s10k = os.path.join(BASE_DIR, '_startup_10000_primes.txt')
        _cache_10k = os.path.join(BASE_DIR, '_startup_10000_cache.pkl')
        if os.path.isfile(_cache_10k):
            try:
                import pickle as _pkl
                with open(_cache_10k, 'rb') as _cf:
                    _out = _pkl.load(_cf)
                if isinstance(_out, dict) and _out.get('ok'):
                    self._on_worker_finished(_out['data'], _out['filepaths'], _out['counts'], _out['patterns'])
                    if getattr(self, 'prog_bar', None) is not None:
                        self.prog_bar.setValue(100)
                        self.prog_bar.hide()
            except Exception:
                pass
        if hasattr(self, '_start_bg_folder_prime_import'):
            pass
    def _build_ui(self):
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        layout = QtWidgets.QHBoxLayout(central)
        layout.setContentsMargins(8, 8, 8, 8)

        sidebar = QtWidgets.QWidget()
        sidebar.setFixedWidth(375)
        sb = QtWidgets.QVBoxLayout(sidebar)
        sb.setContentsMargins(4, 2, 8, 2)
        sb.setSpacing(2)

        title = QtWidgets.QLabel("PRIME NUMBERS & PHYSICS LAB")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #38bdf8; margin: 0px; padding: 0px;")
        title.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        sb.addWidget(title)

        self.status_lbl = QtWidgets.QLabel("Ready")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("color: #94a3b8; font-size: 12px; margin: 0px; padding: 0px;")
        self.status_lbl.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        sb.addWidget(self.status_lbl)

        self.prog_bar = QtWidgets.QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.hide()
        sb.addWidget(self.prog_bar)

        cap_row = QtWidgets.QHBoxLayout()
        cap_row.addWidget(QtWidgets.QLabel("Max Primes Cap:"))
        self.cap_spin = QtWidgets.QSpinBox()
        self.cap_spin.setRange(500, 100000000)
        self.cap_spin.setSingleStep(5000)
        self.cap_spin.setValue(1000000)
        cap_row.addWidget(self.cap_spin)
        sb.addLayout(cap_row)
        self.chk_baseline = QtWidgets.QCheckBox("Show First 100 Small Primes (2 to 541)")
        self.chk_baseline.setChecked(True)
        self.chk_baseline.toggled.connect(self._on_baseline_toggled)
        sb.addWidget(self.chk_baseline)
        self.chk_show_all_primes = QtWidgets.QCheckBox("Show All Primes")
        self.chk_show_all_primes.setEnabled(True)
        self.chk_show_all_primes.setChecked(False)
        self.chk_show_all_primes.setToolTip("Display all primes up to Max Primes Cap instead of limiting small primes to the first 10,000")
        self.chk_show_all_primes.toggled.connect(self._on_show_all_primes_toggled)
        sb.addWidget(self.chk_show_all_primes)
        self.chk_file_primes = QtWidgets.QCheckBox("Show Primes in File(s)")
        self.chk_file_primes.setEnabled(True)
        self.chk_file_primes.setChecked(False)
        self.chk_file_primes.setToolTip("Display only the verified primes from your uploaded / merged file(s)")
        self.chk_file_primes.toggled.connect(self._on_file_primes_toggled)
        sb.addWidget(self.chk_file_primes)

        btn_row = QtWidgets.QHBoxLayout()
        self.btn_open = QtWidgets.QPushButton("Open File(s)...")
        self.btn_open.clicked.connect(lambda _chk=False: self.open_files(False))
        self.btn_merge = QtWidgets.QPushButton("Merge File(s)...")
        self.btn_merge.clicked.connect(lambda _chk=False: self.open_files(True))
        btn_row.addWidget(self.btn_open)
        btn_row.addWidget(self.btn_merge)
        sb.addLayout(btn_row)

        lbl_files = QtWidgets.QLabel("Active Merged Files (Verified Primes):")
        lbl_files.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        sb.addWidget(lbl_files)
        self.files_box = QtWidgets.QTextEdit()
        self.files_box.setReadOnly(True)
        self.files_box.setFixedHeight(88)
        self.files_box.setStyleSheet("font-size: 13px; font-weight: bold; color: #38bdf8; padding: 6px;")
        sb.addWidget(self.files_box)

        cap_row = QtWidgets.QHBoxLayout()
        self.btn_screenshot = QtWidgets.QPushButton("📷 Screenshot")
        self.btn_screenshot.setToolTip("Save high-res PNG of the 3D sphere to C:\\PrimeHunt\\captures (Shift+Click for full window)")
        self.btn_screenshot.clicked.connect(self._capture_screenshot)
        cap_row.addWidget(self.btn_screenshot)

        self.btn_record_video = QtWidgets.QPushButton("⏺ Record Video")
        self.btn_record_video.setCheckable(True)
        self.btn_record_video.setToolTip("Record live 3D sphere rotation & interactions to MP4/AVI video in C:\\PrimeHunt\\captures")
        self.btn_record_video.toggled.connect(self._toggle_video_capture)
        cap_row.addWidget(self.btn_record_video)
        sb.addLayout(cap_row)

        z_row = QtWidgets.QHBoxLayout()
        self.lbl_zeros = QtWidgets.QLabel("Riemann Zeros (N_zeros): 25")
        self.lbl_zeros.setStyleSheet("color: #f59e0b; font-weight: bold;")
        self.btn_sweep = QtWidgets.QPushButton("Sweep")
        self.btn_sweep.setFixedWidth(72)
        self.btn_sweep.setStyleSheet("background-color: #92400e; border-color: #f59e0b; padding: 3px 6px; font-size: 12px;")
        self.btn_sweep.clicked.connect(self._toggle_zero_sweep)
        z_row.addWidget(self.lbl_zeros)
        z_row.addStretch(1)
        z_row.addWidget(self.btn_sweep)
        sb.addLayout(z_row)

        self.sweep_timer = QtCore.QTimer(self)
        self.sweep_timer.timeout.connect(self._step_zero_sweep)
        self.hunt_sweep_timer = QtCore.QTimer(self)
        self.hunt_sweep_timer.timeout.connect(self._step_hunt_sweep)

        self.zero_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.zero_slider.setRange(1, 100)
        self.zero_slider.setValue(25)
        def _refresh_dbrane_dossier_on_zero_change(_val=0):
            if getattr(self, "_in_dbrane_refresh", False):
                return
            if hasattr(self, "class_filter") and self.class_filter.currentText() == "D-Brane / GUE Shell Bridge":
                self._in_dbrane_refresh = True
                try:
                    self.class_filter.currentTextChanged.emit("D-Brane / GUE Shell Bridge")
                finally:
                    self._in_dbrane_refresh = False
        self.zero_slider.valueChanged.connect(_refresh_dbrane_dossier_on_zero_change)
        self.zero_slider.valueChanged.connect(self._on_zero_slider_changed)
        sb.addWidget(self.zero_slider)
        z_prog_row = QtWidgets.QHBoxLayout()
        self.lbl_riemann_prog = QtWidgets.QLabel(f"Riemann Sweep: {self.zero_slider.value()} / {self.zero_slider.maximum()}")
        self.lbl_riemann_prog.setStyleSheet("font-size: 12px; color: #38bdf8; font-weight: bold;")
        self.riemann_sweep_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.riemann_sweep_slider.setRange(self.zero_slider.minimum(), self.zero_slider.maximum())
        self.riemann_sweep_slider.setValue(self.zero_slider.value())
        self.riemann_sweep_slider.valueChanged.connect(self._on_riemann_slider_scrubbed)
        z_prog_row.addWidget(self.lbl_riemann_prog)
        z_prog_row.addWidget(self.riemann_sweep_slider, stretch=1)
        sb.addLayout(z_prog_row)

        vt_row = QtWidgets.QHBoxLayout()
        vt_row.setSpacing(6)
        v_col = QtWidgets.QVBoxLayout()
        v_col.setSpacing(2)
        lbl_pv = QtWidgets.QLabel("Projection View:")
        lbl_pv.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        v_col.addWidget(lbl_pv)
        self.view_combo = QtWidgets.QComboBox()
        self.view_combo.addItems([
            "Riemann-Zeta Prime Circle",
            "Mod-30 Wheel Circle",
            "Sacks Quadratic Spiral",
            "Golden-Angle Phyllotaxis (Vogel Spiral)",
            "Zeta Longitude / Latitude Map"
        ])
        self.view_combo.setCurrentText("Golden-Angle Phyllotaxis (Vogel Spiral)")
        self.view_combo.currentTextChanged.connect(self._on_view_changed)
        v_col.addWidget(self.view_combo)
        vt_row.addLayout(v_col, stretch=1)
        self.chk_3d_all = QtWidgets.QCheckBox("3D 360° Mode (Uncheck for 2D Flat View)")
        self.chk_3d_all.setChecked(True)
        self.enable_3d_all = True
        self.chk_3d_all.toggled.connect(lambda c: (setattr(self, "enable_3d_all", bool(c)), self.plot.getPlotItem().getViewBox().setMouseEnabled(x=not bool(c), y=not bool(c)), self.redraw()))
        sb.addWidget(self.chk_3d_all)

        self.chk_heat = QtWidgets.QCheckBox("Show Solar-Ember Heatmap")
        self.chk_heat.setChecked(True)
        self.chk_heat.toggled.connect(self.redraw)
        sb.addWidget(self.chk_heat)

        t_col = QtWidgets.QVBoxLayout()
        t_col.setSpacing(2)
        lbl_st = QtWidgets.QLabel("Sphere Theme:")
        lbl_st.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        t_col.addWidget(lbl_st)
        self.theme_combo = QtWidgets.QComboBox()
        self.theme_combo.addItems(list(SPHERE_THEMES.keys()))
        self.theme_combo.setCurrentText("Quantum Biolume (Aqua / Ultraviolet)")
        self.theme_combo.setToolTip("Switch 3D sphere plasma & harmonic wave color palette")
        def _on_sphere_theme_changed(_idx=0):
            if hasattr(self, "chk_heat") and not self.chk_heat.isChecked():
                self.chk_heat.blockSignals(True)
                self.chk_heat.setChecked(True)
                self.chk_heat.blockSignals(False)
            self.redraw()
        self.theme_combo.currentIndexChanged.connect(_on_sphere_theme_changed)
        t_col.addWidget(self.theme_combo)
        vt_row.addLayout(t_col, stretch=1)
        sb.addLayout(vt_row)


        self.chk_spiral = QtWidgets.QCheckBox("Show Inner Sacks Spiral")
        self.chk_spiral.setChecked(True)
        self.chk_spiral.toggled.connect(self.redraw)
        sb.addWidget(self.chk_spiral)
        self.chk_discrete_spectral_lines = QtWidgets.QCheckBox("Discrete Spectral Lines")
        self.chk_discrete_spectral_lines.setStyleSheet("QCheckBox { color: #a855f7; font-weight: 600; }")
        self.chk_discrete_spectral_lines.setChecked(False)
        self.chk_discrete_spectral_lines.setToolTip("Overlay discrete Riemann-zero & prime harmonic spectral lines on the Riemann Circle / Projection View")
        self.chk_discrete_spectral_lines.toggled.connect(self.redraw)
        sb.addWidget(self.chk_discrete_spectral_lines)

        self.chk_quantum_jumps = QtWidgets.QCheckBox("Quantized Energy Jumps (\u0394E = h\u03bd)")
        self.chk_quantum_jumps.setStyleSheet("QCheckBox { color: #22c55e; font-weight: 600; }")
        self.chk_quantum_jumps.setChecked(False)
        self.chk_quantum_jumps.setToolTip("Project quantized prime energy level transitions dE = |ln(q) - ln(p)| = hv locked to Riemann zero harmonics")
        self.chk_quantum_jumps.toggled.connect(self._on_toggle_quantum_jumps)
        sb.addWidget(self.chk_quantum_jumps)

        self.chk_absorption_lines = QtWidgets.QCheckBox("Absorption Lines (Dark Spectral Gaps)")
        self.chk_absorption_lines.setStyleSheet("QCheckBox { color: #ef4444; font-weight: 600; }")
        self.chk_absorption_lines.setChecked(False)
        self.chk_absorption_lines.setToolTip("Show sharp dark/crimson Fraunhofer-style absorption notches and optical spectrum bar where dE * gamma_n locks out of phase")
        self.chk_absorption_lines.toggled.connect(self._on_toggle_absorption_lines)
        sb.addWidget(self.chk_absorption_lines)

        try:
            if hasattr(self, "gue_label") and self.gue_label is not None:
                self.gue_label.setContentsMargins(4, 2, 4, 2)
                if hasattr(self.gue_label, "document"):
                    self.gue_label.document().setDocumentMargin(3)
                cur_ss = self.gue_label.styleSheet() or ""
                self.gue_label.setStyleSheet(
                    cur_ss + "\nborder: 1px solid #38bdf8; border-radius: 6px; padding: 5px 7px; margin: 0px; background-color: rgba(15, 23, 42, 180);"
                )
                p_w = self.gue_label.parentWidget()
                if p_w is not None and p_w.layout() is not None:
                    p_w.layout().setContentsMargins(4, 3, 4, 3)
                    p_w.layout().setSpacing(2)
            if hasattr(self, "info_panel") and self.info_panel is not None:
                self.info_panel.document().setDocumentMargin(4)
        except Exception:
            pass

        try:
            if hasattr(self, "chk_edges"):
                self.chk_edges.setStyleSheet("QCheckBox { color: #60a5fa; font-weight: 600; }")
            if hasattr(self, "chk_spiral"):
                self.chk_spiral.setStyleSheet("QCheckBox { color: #fbbf24; font-weight: 600; }")
            if hasattr(self, "chk_quantum_jumps"):
                self.chk_quantum_jumps.setStyleSheet("QCheckBox { color: #a3e635; font-weight: 600; }")
            if hasattr(self, "chk_absorption_lines"):
                self.chk_absorption_lines.setStyleSheet("QCheckBox { color: #fb7185; font-weight: 600; }")
            if hasattr(self, "chk_discrete_spectral_lines"):
                self.chk_discrete_spectral_lines.setStyleSheet("QCheckBox { color: #c084fc; font-weight: 600; }")
        except Exception:
            pass

        cf_row = QtWidgets.QHBoxLayout()
        cf_row.setSpacing(6)
        cf_row.addWidget(QtWidgets.QLabel("Class Filter:"))
        self.class_filter = QtWidgets.QComboBox()
        self.class_filter.addItems([
            "All Primes & Bridges",
            "Titanic Prime (>=1000d)",
            "Mersenne Prime (2^p-1)",
            "Proth / Fermat / Cullen",
            "Sophie Germain / Safe",
            "Quadruplet / Quintuplet+",
            "Triplet / Twin Cluster",
            "Cousin / Sexy Cluster",
            "Cunningham 2p+-1 Bridge",
            "137-Anchored Frontier",
            "Isolated Prime"
        ])
        self.class_filter.currentTextChanged.connect(lambda _t="": getattr(self, "_cf_redraw_timer", None).start(20) if getattr(self, "_cf_redraw_timer", None) else self.redraw())
        cf_row.addWidget(self.class_filter, stretch=1)
        sb.addLayout(cf_row)

        self.chk_isolated = QtWidgets.QCheckBox("Show Isolated Primes (k=1)")
        self.chk_isolated.setChecked(True)
        self.chk_isolated.toggled.connect(self.redraw)
        sb.addWidget(self.chk_isolated)

        self.chk_edges = QtWidgets.QCheckBox("Show Coupling Chords / Bridges")
        self.chk_edges.setChecked(False)
        self.chk_edges.toggled.connect(self.redraw)
        sb.addWidget(self.chk_edges)

        self.chk_rings = QtWidgets.QCheckBox("Show Reference Circle Rings")
        self.chk_rings.setChecked(True)
        self.chk_rings.toggled.connect(self.redraw)
        sb.addWidget(self.chk_rings)

        zoom_row = QtWidgets.QHBoxLayout()
        zoom_row.setSpacing(4)
        self.btn_zoom_out = QtWidgets.QPushButton("Zoom -")
        self.btn_zoom_out.setFixedWidth(62)
        self.btn_zoom_out.clicked.connect(lambda: self._step_zoom_factor(1.45))
        self.zoom_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.zoom_slider.setRange(25, 5000)
        self.zoom_slider.setSingleStep(25)
        self.zoom_slider.setPageStep(150)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setToolTip("Drag to zoom smoothly from 25% to 2500%")
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider_changed)
        self.btn_zoom_in = QtWidgets.QPushButton("Zoom +")
        self.btn_zoom_in.setFixedWidth(62)
        self.btn_zoom_in.clicked.connect(lambda: self._step_zoom_factor(1.0 / 1.45))
        zoom_row.addWidget(self.btn_zoom_out)
        zoom_row.addWidget(self.zoom_slider, stretch=1)
        zoom_row.addWidget(self.btn_zoom_in)
        sb.addLayout(zoom_row)

        reset_unpin_row = QtWidgets.QHBoxLayout()
        reset_unpin_row.setSpacing(6)
        btn_reset = QtWidgets.QPushButton("Reset Zoom / Center")
        btn_reset.clicked.connect(self.reset_zoom)
        self.btn_unpin = QtWidgets.QPushButton("Unpin Cluster")
        self.btn_unpin.setToolTip("Clear any pinned prime cluster, pattern highlight, or PRP beacon (or press Esc / Right-Click)")
        self.btn_unpin.setStyleSheet("QPushButton { background-color: #7f1d1d; border-color: #ef4444; } QPushButton:hover { background-color: #b91c1c; }")
        self.btn_unpin.clicked.connect(self.unpin_selection)
        QtGui.QShortcut(QtGui.QKeySequence("Escape"), self, activated=self.unpin_selection)
        reset_unpin_row.addWidget(btn_reset, stretch=1)
        reset_unpin_row.addWidget(self.btn_unpin)
        sb.addLayout(reset_unpin_row)

        s_row = QtWidgets.QHBoxLayout()
        self.search_box = QtWidgets.QLineEdit()
        self.search_box.setPlaceholderText("Jump to prime...")
        self.search_box.returnPressed.connect(self.jump_to_prime)
        btn_go = QtWidgets.QPushButton("Zoom In")
        btn_go.clicked.connect(self.jump_to_prime)
        s_row.addWidget(self.search_box)
        s_row.addWidget(btn_go)
        sb.addLayout(s_row)

        lbl_gue = QtWidgets.QLabel("GUE Quantum Chaos & Mod-30 Symmetry:")
        lbl_gue.setStyleSheet("font-size: 13px; font-weight: bold; color: #34d399; margin: 0px; padding: 0px;")
        lbl_gue.setContentsMargins(0, 0, 0, 0)
        lbl_gue.setFixedHeight(18)
        lbl_gue.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        sb.addWidget(lbl_gue)
        self.stats_box = QtWidgets.QTextEdit()
        self.gue_label = self.stats_box
        self.stats_box.setReadOnly(True)
        self.stats_box.setFixedHeight(138)
        self.stats_box.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        self.stats_box.setContentsMargins(0, 0, 0, 0)
        self.stats_box.document().setDocumentMargin(3)
        self.stats_box.setStyleSheet("""
            QTextEdit {
                font-size: 13px; font-weight: bold; color: #34d399;
                background-color: rgba(15, 23, 42, 220); border: 1.5px solid #38bdf8;
                border-radius: 6px; padding: 4px 6px; margin: 0px;
            }
            QScrollBar:vertical {
                background: #0f172a; width: 9px; margin: 2px 1px 2px 1px; border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: #10b981; min-height: 20px; border-radius: 4px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: #0f172a; }
        """)
        sb.addWidget(self.stats_box)

        lbl_prp = QtWidgets.QLabel("Live PRP Candidate Scanner (Lights Up Globe):")
        lbl_prp.setStyleSheet("font-size: 13px; font-weight: bold; color: #22d3ee; margin: 0px; padding: 0px;")
        lbl_prp.setContentsMargins(0, 0, 0, 0)
        lbl_prp.setFixedHeight(18)
        lbl_prp.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        sb.addWidget(lbl_prp)
        prp_row = QtWidgets.QHBoxLayout()
        self.prp_input = QtWidgets.QLineEdit()
        self.prp_input.setPlaceholderText("Blank = Pick File | Or type k*b^n+c")
        self.prp_input.returnPressed.connect(self.run_prp_probe)
        self.btn_prp = QtWidgets.QPushButton("Scan PRPs")
        self.btn_prp.setStyleSheet("background-color: #0e7490; border-color: #22d3ee; padding: 6px 8px;")
        self.btn_prp.clicked.connect(self.run_prp_probe)
        prp_row.addWidget(self.prp_input, stretch=1)
        prp_row.addWidget(self.btn_prp)
        self.btn_export_prp = QtWidgets.QPushButton("Export PRP")
        self.btn_export_prp.setStyleSheet("background-color: #1e3a5f; border-color: #38bdf8; padding: 6px 8px;")
        self.btn_export_prp.clicked.connect(self.export_prp_csv)
        prp_row.addWidget(self.btn_export_prp)
        self.btn_stop_prp = QtWidgets.QPushButton("Stop PRP")
        self.btn_stop_prp.setEnabled(False)
        self.btn_stop_prp.setToolTip("Abort the currently running PRP / PFGW64 scan immediately")
        self.btn_stop_prp.setStyleSheet("QPushButton { background-color: #991b1b; border-color: #ef4444; padding: 6px 8px; } QPushButton:disabled { background-color: #1e293b; border-color: #334155; color: #64748b; }")
        self.btn_stop_prp.clicked.connect(self._stop_prp_scan)
        prp_row.addWidget(self.btn_stop_prp)
        sb.addLayout(prp_row)
        self.prp_results_box = QtWidgets.QTextEdit()
        self.prp_results_box.setReadOnly(True)
        self.prp_results_box.setMinimumHeight(86)
        self.prp_results_box.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        self.prp_results_box.setStyleSheet("""
            QTextEdit {
                font-size: 12px; font-weight: bold; color: #22d3ee;
                background-color: #0b1324; border: 1px solid #164e63;
                border-radius: 6px; padding: 5px;
            }
            QScrollBar:vertical {
                background: #0f172a; width: 10px; margin: 2px 1px 2px 1px; border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: #0284c7; min-height: 22px; border-radius: 4px;
            }
            QScrollBar::handle:vertical:hover {
                background: #38bdf8;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: #0b1324;
            }
        """)
        self.prp_results_box.setText("PRP LIVE SCAN & RESULTS:\nReady — click 'Scan PRPs' (blank = pick file, or enter seed / k*b^n+c).")
        self.prp_results_box.setToolTip("Click here anytime to restore the full PRP scan dossier and re-light PRP beacons on the sphere")
        self.prp_results_box.setCursor(QtCore.Qt.PointingHandCursor)
        self.prp_results_box.viewport().setCursor(QtCore.Qt.PointingHandCursor)

        class _PrpBoxClickFilter(QtCore.QObject):
            def __init__(flt, win):
                super().__init__(win)
                flt.win = win
            def eventFilter(flt, obj, ev):
                ev_rel = QtCore.QEvent.Type.MouseButtonRelease if hasattr(QtCore.QEvent, "Type") else QtCore.QEvent.MouseButtonRelease
                if ev.type() == ev_rel and ev.button() == QtCore.Qt.LeftButton:
                    flt.win._restore_prp_dossier_view()
                return False

        self._prp_box_click_filter = _PrpBoxClickFilter(self)
        self.prp_results_box.installEventFilter(self._prp_box_click_filter)
        self.prp_results_box.viewport().installEventFilter(self._prp_box_click_filter)
        sb.addWidget(self.prp_results_box, stretch=1)
        layout.addWidget(sidebar)
        pg.setConfigOptions(antialias=True, useOpenGL=False)
        self.plot = pg.PlotWidget()
        self.plot.setBackground("#090d16")
        self.plot.setAspectLocked(True)
        self.plot.showGrid(x=True, y=True, alpha=0.12)
        _vb0 = self.plot.getPlotItem().getViewBox()
        _vb0.setMouseMode(pg.ViewBox.PanMode)
        _vb0.enableAutoRange(enable=False)
        layout.addWidget(self.plot, stretch=1)

        right_panel = QtWidgets.QWidget()
        right_panel.setFixedWidth(540)
        rp = QtWidgets.QVBoxLayout(right_panel)
        rp.setContentsMargins(8, 4, 4, 4)

        lbl_info = QtWidgets.QLabel("LIVE PRIME DOSSIER & PHYSICS INVARIANTS")
        lbl_info.setStyleSheet("font-size: 18px; font-weight: bold; color: #38bdf8; padding-bottom: 4px;")
        rp.addWidget(lbl_info)

        self.info_panel = QtWidgets.QTextEdit()
        self.info_panel.setReadOnly(True)

        class _DossierPrpClickFilter(QtCore.QObject):
            def __init__(flt, win):
                super().__init__(win)
                flt.win = win
            def eventFilter(flt, obj, ev):
                ev_rel = QtCore.QEvent.Type.MouseButtonRelease if hasattr(QtCore.QEvent, "Type") else QtCore.QEvent.MouseButtonRelease
                ev_mov = QtCore.QEvent.Type.MouseMove if hasattr(QtCore.QEvent, "Type") else QtCore.QEvent.MouseMove
                if ev.type() == ev_mov and hasattr(flt.win, "_dossier_line_to_prp"):
                    pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
                    cur = flt.win.info_panel.cursorForPosition(pos)
                    blk_txt = cur.block().text().strip()
                    if flt.win._match_prp_from_line(blk_txt) is not None:
                        flt.win.info_panel.viewport().setCursor(QtCore.Qt.PointingHandCursor)
                    else:
                        flt.win.info_panel.viewport().setCursor(QtCore.Qt.IBeamCursor)
                elif ev.type() == ev_rel and ev.button() == QtCore.Qt.LeftButton:
                    pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
                    cur = flt.win.info_panel.cursorForPosition(pos)
                    if not cur.hasSelection():
                        blk_txt = cur.block().text().strip()
                        target_prp = flt.win._match_prp_from_line(blk_txt)
                        if target_prp is not None:
                            flt.win._focus_and_pin_prp(target_prp)
                            return True
                return False

        self._dossier_prp_click_filter = _DossierPrpClickFilter(self)
        self.info_panel.viewport().setMouseTracking(True)
        self.info_panel.viewport().installEventFilter(self._dossier_prp_click_filter)
        self.info_panel.setText(
            "PRIME CIRCLE, PHYSICS & CONSTELLATION WORKBENCH\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "• 3D 360° Orbit & Zoom:\n"
            "  Left-Drag to rotate sphere | Scroll Wheel to zoom | Double-Click or Reset button to center.\n\n"
            "• Live Prime Inspection:\n"
            "  Hover any prime for floating tooltip | Left-Click a prime to open & pin its full dossier | Right-Click empty space to unpin.\n\n"
            "• Riemann Zeros (N_zeros):\n"
            "  Drag slider or click Sweep to animate 1..100 non-trivial zeta zeros live.\n\n"
            "• Spectral & Quantum Overlays:\n"
            "  Toggle Inner Sacks Spiral, Reference Rings, Discrete Spectral Lines, Quantized Energy Jumps (ΔE = hν), and Absorption Lines.\n\n"
            "• Live PRP Candidate Scanner:\n"
            "  Click 'Scan PRPs' to test files or expressions, click any #rank line in the PRP dossier to zoom & pin on the sphere, or click the bottom-left PRP box anytime to recall the PRP list.\n\n"
            "• Coherence Hunt & Harmonic Audio:\n"
            "  Click 'Hunt' or 'Sweep Hunt' to explore 20+ algebraic & quantum-chaos categories, and toggle 'Audio' / 'Play Chord' to hear prime harmonics."
        )
        rp.addWidget(self.info_panel, stretch=1)

        hunt_row = QtWidgets.QHBoxLayout()
        lbl_hunt = QtWidgets.QLabel("DISCOVERED COHERENCE PATTERNS")
        lbl_hunt.setStyleSheet("font-size: 15px; font-weight: bold; color: #f59e0b; padding-top: 4px;")
        rp.addWidget(lbl_hunt)
        self.btn_hunt = QtWidgets.QPushButton("Hunt")
        self.btn_hunt.setEnabled(True)
        self.btn_hunt.clicked.connect(self.run_pattern_hunt)
        try:
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(300, self._run_startup_hunt)
        except Exception:
            try:
                from PySide6.QtCore import QTimer
                QTimer.singleShot(300, self._run_startup_hunt)
            except Exception:
                pass
        self.btn_hunt.setStyleSheet("background-color: #b45309; border-color: #f59e0b; font-size: 13px; padding: 5px 10px;")
        btn_export = QtWidgets.QPushButton("Export CSV")
        btn_export.setStyleSheet("background-color: #065f46; border-color: #10b981; font-size: 13px; padding: 5px 10px;")
        btn_export.clicked.connect(self.export_patterns_csv)
        hunt_row.addWidget(self.btn_hunt)
        self.btn_hunt_sweep = QtWidgets.QPushButton("Sweep Hunt")
        self.btn_hunt_sweep.setStyleSheet("background-color: #7c2d12; border-color: #fb923c; font-size: 13px; padding: 5px 8px; font-weight: bold;")
        self.btn_hunt_sweep.clicked.connect(self._toggle_hunt_sweep)
        self.chk_hunt_music = QtWidgets.QCheckBox("Audio")
        self.chk_hunt_music.setChecked(False)
        self.audio_enabled = False
        self.chk_hunt_music.setChecked(False)
        self.chk_hunt_music.setStyleSheet("color: #fde047; font-weight: bold; font-size: 12px;")
        def _on_harmonic_audio_toggled(checked):
            self.audio_enabled = bool(checked)
            if not self.audio_enabled:
                if hasattr(self, '_harmonic_sweep_timer') and self._harmonic_sweep_timer.isActive():
                    self._harmonic_sweep_timer.stop()
                stop_prime_audio_immediately()
            elif hasattr(self, 'hunt_sweep_timer') and self.hunt_sweep_timer is not None and self.hunt_sweep_timer.isActive():
                self._step_hunt_sweep()
        self.chk_hunt_music.toggled.connect(_on_harmonic_audio_toggled)

        def _bind_all_harmonic_checkboxes():
            try:
                cbs = [
                    cb for cb in self.findChildren(QtWidgets.QCheckBox)
                    if "harmonic" in (cb.text() or "").lower() or "audio" in (cb.text() or "").lower()
                ]
                for cb in cbs:
                    if getattr(cb, "_harmonic_wired", False):
                        continue
                    cb._harmonic_wired = True
                    def _make_handler(src_cb):
                        def _on_any_harmonic_toggled(checked):
                            self.audio_enabled = bool(checked)
                            for other_cb in cbs:
                                if other_cb is not src_cb and other_cb.isChecked() != bool(checked):
                                    other_cb.blockSignals(True)
                                    other_cb.setChecked(bool(checked))
                                    other_cb.blockSignals(False)
                            if not self.audio_enabled:
                                if hasattr(self, '_harmonic_sweep_timer') and self._harmonic_sweep_timer.isActive():
                                    self._harmonic_sweep_timer.stop()
                                stop_prime_audio_immediately()

                        return _on_any_harmonic_toggled
                    cb.toggled.connect(_make_handler(cb))
            except Exception as _he:
                print(f"[Harmonic Wire Notice] {_he}")
        QtCore.QTimer.singleShot(250, _bind_all_harmonic_checkboxes)
        QtCore.QTimer.singleShot(1200, _bind_all_harmonic_checkboxes)
        hunt_row.addWidget(self.btn_hunt_sweep)
        hunt_row.addWidget(self.chk_hunt_music)
        hunt_row.addWidget(btn_export)
        rp.addLayout(hunt_row)

        filter_row = QtWidgets.QHBoxLayout()
        self.pat_filter = QtWidgets.QComboBox()
        self.pat_filter.addItems([
            "All Categories",
            "Montgomery-Odlyzko Pair Correlation R_2(x) = 1 - (sin(pi*x)/(pi*x))^2",
            "Regularized Berry-Keating Operator (H = 1/2(xp + px))",
            "Coherence & Resonance",
            "Constellations & Tuples",
            "Entangled Primes",
            "Cunningham & Twin Bridges",
            "Cramer Merit Gaps",
            "Musical Motifs",
            "Select Primes"
        , "Harmonic Chords & Acoustic Resonance"])
        self.pat_filter.currentTextChanged.connect(self._on_category_changed)
        self.chk_auto_zoom = QtWidgets.QCheckBox("Auto-Zoom on Click")
        self.chk_auto_zoom.setChecked(True)
        filter_row.addWidget(self.pat_filter, stretch=1)
        filter_row.addWidget(self.chk_auto_zoom)
        rp.addLayout(filter_row)

        self.pattern_list = QtWidgets.QListWidget()
        self.pattern_list.itemClicked.connect(self._on_pattern_selected)
        self.pattern_list.currentRowChanged.connect(lambda row: self._on_pattern_selected(self.pattern_list.item(row)) if row >= 0 else None)
        self.pattern_list.setStyleSheet("background-color: #0f172a; border: 1px solid #334155; border-radius: 6px; color: #fde68a; font-family: 'Consolas'; font-size: 14px; padding: 6px;")
        self.pattern_list.currentItemChanged.connect(lambda cur, prev: self._on_pattern_selected(cur) if cur is not None else None)
        prog_row = QtWidgets.QHBoxLayout()
        self.lbl_hunt_prog = QtWidgets.QLabel("Hunt Sweep: 0 / 0")
        self.lbl_hunt_prog.setStyleSheet("font-size: 12px; color: #fb923c; font-weight: bold;")
        self.hunt_progress_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.hunt_progress_slider.setRange(0, 0)
        self.hunt_progress_slider.valueChanged.connect(self._on_hunt_slider_scrubbed)
        prog_row.addWidget(self.lbl_hunt_prog)
        prog_row.addWidget(self.hunt_progress_slider, stretch=1)
        rp.addLayout(prog_row)
        hunt_scrub_row = QtWidgets.QHBoxLayout()
        self.lbl_hunt_user = QtWidgets.QLabel("Sweep Hunt Scrub: 0 / 0")
        self.lbl_hunt_user.setStyleSheet("font-size: 12px; color: #f59e0b; font-weight: bold;")
        self.hunt_user_scrub = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.hunt_user_scrub.setRange(0, 0)
        self.hunt_user_scrub.valueChanged.connect(self._on_hunt_slider_scrubbed)
        hunt_scrub_row.addWidget(self.lbl_hunt_user)
        hunt_scrub_row.addWidget(self.hunt_user_scrub, stretch=1)
        rp.addLayout(hunt_scrub_row)
        rp.addWidget(self.pattern_list, stretch=1)

        layout.addWidget(right_panel)

        self.tooltip = pg.TextItem(anchor=(0, 1), color="#fef08a", fill=pg.mkBrush(10, 15, 30, 252), border=pg.mkPen("#38bdf8", width=1.6))
        self.tooltip.setFont(QtGui.QFont("Consolas", 13, QtGui.QFont.Bold))
        self.tooltip.setZValue(250)
        self.tooltip.hide()
        self.plot.addItem(self.tooltip)
        self.plot.getPlotItem().getViewBox().setMouseEnabled(x=False, y=False)
        class _WheelZoomFilter(QtCore.QObject):
            def __init__(self, pw, win):
                super().__init__(pw)
                self._pw = pw
                self._win = win
                self._pan_last = None
                self._rot_last = None
                self._drag_moved = False

            def eventFilter(self, obj, ev):
                t = ev.type()
                vb = self._pw.getPlotItem().getViewBox()
                ev_wheel = QtCore.QEvent.Type.Wheel if hasattr(QtCore.QEvent, "Type") else QtCore.QEvent.Wheel
                ev_press = QtCore.QEvent.Type.MouseButtonPress if hasattr(QtCore.QEvent, "Type") else QtCore.QEvent.MouseButtonPress
                ev_move = QtCore.QEvent.Type.MouseMove if hasattr(QtCore.QEvent, "Type") else QtCore.QEvent.MouseMove
                ev_rel = QtCore.QEvent.Type.MouseButtonRelease if hasattr(QtCore.QEvent, "Type") else QtCore.QEvent.MouseButtonRelease
                ev_dbl = QtCore.QEvent.Type.MouseButtonDblClick if hasattr(QtCore.QEvent, "Type") else QtCore.QEvent.MouseButtonDblClick
                if t == ev_wheel:
                    delta = ev.angleDelta().y()
                    if delta != 0:
                        steps = max(1.0, abs(delta) / 120.0)
                        base_f = 0.68 if delta > 0 else (1.0 / 0.68)
                        factor = base_f ** steps
                        pos = ev.position() if hasattr(ev, "position") else (ev.posF() if hasattr(ev, "posF") else QtCore.QPointF(ev.pos()))
                        scene_pt = self._pw.mapToScene(int(pos.x()), int(pos.y()))
                        view_pt = vb.mapSceneToView(scene_pt)
                        vb.scaleBy((factor, factor), center=view_pt)
                        if hasattr(self._win, "_sync_zoom_slider_from_view"):
                            self._win._sync_zoom_slider_from_view()
                    ev.accept()
                    return True
                elif t == ev_dbl:
                    if hasattr(self._win, "reset_zoom"):
                        self._win.reset_zoom()
                    ev.accept()
                    return True
                elif t == ev_press:
                    btn = ev.button()
                    mods = ev.modifiers()
                    pos = ev.position() if hasattr(ev, "position") else (ev.posF() if hasattr(ev, "posF") else QtCore.QPointF(ev.pos()))
                    scene_pt = self._pw.mapToScene(int(pos.x()), int(pos.y()))
                    self._drag_moved = False
                    if btn == QtCore.Qt.RightButton:
                        if getattr(self._win, "pinned_idx", None) is not None:
                            self._win.pinned_idx = None
                            self._win.pattern_members = []
                            if hasattr(self._win, "_reset_gue_panel"):
                                self._win._reset_gue_panel()
                            if getattr(self._win, "_opening_info_text", None) and getattr(self._win, "info_panel", None):
                                self._win.info_panel.setText(self._win._opening_info_text)
                            self._win.redraw()
                        return False
                    is_3d = bool(getattr(self._win, "enable_3d_all", False))
                    want_pan = (btn == QtCore.Qt.MiddleButton) or bool(mods & QtCore.Qt.ShiftModifier) or (not is_3d and btn == QtCore.Qt.LeftButton)
                    if want_pan:
                        self._pan_last = scene_pt
                        self._win._is_panning_bg = True
                        ev.accept()
                        return True
                    elif is_3d and btn == QtCore.Qt.LeftButton:
                        self._rot_last = pos
                        return False
                elif t == ev_move:
                    pos = ev.position() if hasattr(ev, "position") else (ev.posF() if hasattr(ev, "posF") else QtCore.QPointF(ev.pos()))
                    cur_scene = self._pw.mapToScene(int(pos.x()), int(pos.y()))
                    self._win.last_mouse_scene_pos = cur_scene
                    if self._pan_last is not None:
                        p1 = vb.mapSceneToView(self._pan_last)
                        p2 = vb.mapSceneToView(cur_scene)
                        vb.translateBy(x=p1.x() - p2.x(), y=p1.y() - p2.y())
                        self._pan_last = cur_scene
                        self._drag_moved = True
                        ev.accept()
                        return True
                    if self._rot_last is not None:
                        dx = float(pos.x() - self._rot_last.x())
                        dy = float(pos.y() - self._rot_last.y())
                        if abs(dx) > 0.2 or abs(dy) > 0.2:
                            self._drag_moved = True
                            self._rot_last = pos
                            yaw_attr = "rot_yaw" if hasattr(self._win, "rot_yaw") else ("view_yaw" if hasattr(self._win, "view_yaw") else "yaw")
                            pitch_attr = "rot_pitch" if hasattr(self._win, "rot_pitch") else ("view_pitch" if hasattr(self._win, "view_pitch") else "pitch")
                            setattr(self._win, yaw_attr, (float(getattr(self._win, yaw_attr, 0.0)) + dx * 0.0085) % (2.0 * math.pi))
                            setattr(self._win, pitch_attr, (float(getattr(self._win, pitch_attr, 0.0)) + dy * 0.0085) % (2.0 * math.pi))
                            self._win.redraw()
                            ev.accept()
                            return True
                    if hasattr(self._win, "hover_timer") and self._win.hover_timer is not None:
                        if not self._win.hover_timer.isActive():
                            self._win.hover_timer.start(28)
                    return False
                elif t == ev_rel:
                    was_drag = self._drag_moved
                    self._pan_last = None
                    self._rot_last = None
                    self._drag_moved = False
                    self._win._is_panning_bg = False
                    if was_drag:
                        ev.accept()
                        return True
                return False
        self._wheel_zoom_filter = _WheelZoomFilter(self.plot, self)
        self.plot.setMouseTracking(True)
        if self.plot.viewport() is not None:
            self.plot.viewport().installEventFilter(self._wheel_zoom_filter)
            self.plot.viewport().setMouseTracking(True)
        self.plot.getPlotItem().getViewBox().setMouseEnabled(x=False, y=False)

        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self.plot.scene().sigMouseClicked.connect(self._on_mouse_clicked)
        self.plot.viewport().installEventFilter(self)
    def _auto_load(self):
        # Generate exact first 10,000 primes (2 to 104,729) on startup so the 3D Sphere populates immediately
        primes_10000 = get_first_10000_primes()
        seed_path = os.path.join(BASE_DIR, "_startup_10000_primes.txt")
        try:
            with open(seed_path, "w", encoding="utf-8") as f:
                f.write("\n".join(str(p) for p in primes_10000) + "\n")
            if hasattr(self, "chk_small_primes"):
                self.chk_small_primes.blockSignals(True)
                self.chk_small_primes.setChecked(True)
                self.chk_small_primes.blockSignals(False)
            self._start_worker([seed_path])
            self._startup_hunt_timer = QtCore.QTimer(self)
            self._startup_hunt_timer.setInterval(200)
            def _trigger_startup_hunt():
                if self.data and not getattr(self, "_startup_hunt_done", False):
                    self._startup_hunt_done = True
                    self._startup_hunt_timer.stop()
                    self.btn_hunt.click()
                    self.pattern_members = []
                    self.redraw()
            self._startup_hunt_timer.timeout.connect(_trigger_startup_hunt)
            self._startup_hunt_timer.start()
        except Exception:
            pass
    def open_files(self, merge=False):
        try:
            if getattr(self, "worker", None) is not None and hasattr(self.worker, "isRunning") and self.worker.isRunning():
                QtWidgets.QMessageBox.information(self, "Busy", "Please wait for the current file load to finish.")
                return
            dlg_opt = getattr(QtWidgets.QFileDialog, "DontUseNativeDialog", None)
            if dlg_opt is None:
                dlg_opt = QtWidgets.QFileDialog.Option.DontUseNativeDialog
            picked, _ = QtWidgets.QFileDialog.getOpenFileNames(
                self,
                "Merge Prime / Constellation File(s)" if merge else "Open Prime / Constellation File(s)",
                BASE_DIR,
                "Prime & Data Files (*.txt *.csv *.in *.out *.log);;All Files (*.*)",
                options=dlg_opt,
            )
            if not picked:
                return
            prev = list(getattr(self, "files", []) or []) if merge else []
            merged = []
            seen = set()
            for p in prev + list(picked):
                norm = os.path.normcase(os.path.abspath(p))
                if norm not in seen and os.path.isfile(p):
                    seen.add(norm)
                    merged.append(p)
            if not merged:
                return
            self.files = list(merged)
            self._manual_files = list(merged)
            self._current_merged_files = list(merged)
            self.active_files = list(merged)
            self.loaded_paths = list(merged)
            if getattr(self, "files_box", None) is not None:
                self.files_box.setPlainText("\n".join(f"Loading {os.path.basename(p)}..." for p in merged))
            for _cb_attr, _state in (('chk_baseline', False), ('chk_show_all_primes', False), ('chk_file_primes', True)):
                _cb_obj = getattr(self, _cb_attr, None)
                if _cb_obj is not None:
                    _cb_obj.blockSignals(True)
                    _cb_obj.setChecked(_state)
                    _cb_obj.blockSignals(False)
            self._user_file_action = True
            self._allow_manual_load = True
            self._start_worker(list(merged))
        except Exception as _merge_err:
            import traceback
            traceback.print_exc()
            QtWidgets.QMessageBox.warning(self, "Open / Merge Error", f"Could not load file(s): {_merge_err}")

    def _start_worker(self, flist):
        self._allow_manual_load = False
        self._user_file_action = False
        self._last_hover_rendered_idx = None
        if hasattr(self, "plot") and self.plot is not None:
            try:
                self.plot.setMouseTracking(True)
                if self.plot.viewport() is not None:
                    self.plot.viewport().setMouseTracking(True)
            except Exception:
                pass
        if hasattr(self, "hover_timer") and self.hover_timer is not None:
            try:
                if not self.hover_timer.isActive():
                    self.hover_timer.start()
            except Exception:
                pass
        self.prog_bar.setValue(0)
        self.prog_bar.show()
        self.status_lbl.setText("Loading & verifying primes in background (hover active)...")
        self.worker = PrimeLoaderWorker(flist, self.cap_spin.value(), self.zero_slider.value())
        self.worker.progress.connect(self._on_worker_progress)
        self.worker.finished_data.connect(self._on_worker_finished)
        self.worker.failed.connect(self._on_worker_failed)
        self.worker.start()

    def _on_worker_progress(self, pct, msg):
        pct_i = max(0, min(100, int(pct)))
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(pct_i)
        if msg:
            self.status_lbl.setText(str(msg))
        self.prog_bar.repaint()

    def _on_worker_failed(self, msg):
        import traceback as _tb
        self.prog_bar.hide()
        self.status_lbl.setText("Load failed.")
        tb_txt = _tb.format_exc()
        if tb_txt and "NoneType: None" not in tb_txt:
            msg = f"{msg}\n\n{tb_txt[-600:]}"
        import traceback as _tb; print("FILE_LOAD_ERR:", msg, _tb.format_exc()); QtWidgets.QMessageBox.warning(self, "File Load Notice", msg)

    def _on_worker_finished(self, data, file_list, counts, patterns):
        self._last_hover_rendered_idx = None

        self.prog_bar.setValue(100)
        self.prog_bar.repaint()
        self.prog_bar.hide()
        self.files = list(file_list or [])
        if file_list and any('startup_10000' not in str(fp).lower() for fp in file_list):
            self._current_merged_files = list(file_list)
            self._file_primes_cache = {
                "files": list(file_list),
                "primes": list(data.get("primes", [])),
                "source_map": {k: list(v) for k, v in (data.get("source_map") or {}).items()},
                "counts": dict(counts or {}),
            }
            for _cb_attr, _state in (('chk_baseline', False), ('chk_show_all_primes', False), ('chk_file_primes', True)):
                _cb_obj = getattr(self, _cb_attr, None)
                if _cb_obj is not None:
                    _cb_obj.blockSignals(True)
                    _cb_obj.setChecked(_state)
                    _cb_obj.blockSignals(False)
        self.pinned_idx = None
        self.hovered_idx = None
        self.pattern_members = []
        self.prp_beacons = []
        self.data = data
        self.hunted_patterns = patterns
        for btn_name in ("btn_hunt", "hunt_btn", "action_hunt"):
            if hasattr(self, btn_name):
                b = getattr(self, btn_name)
                b.blockSignals(True)
                if b.isCheckable():
                    b.setChecked(False)
                b.setEnabled(True)
                b.blockSignals(False)
        self._sync_category_dropdown()

        self.status_lbl.setText(f"Verified Primes Active: {len(data['primes']):,} across {len(file_list)} file(s)")
        lines = [f"• {fname}: {cnt:,} primes" for fname, cnt in counts.items()]
        self.files_box.setText("\n".join(lines))

        g_mean, g_var, rep = data["gue_stats"]
        top_gaps = ", ".join(f"dp={g}:{c}" for g, c in data["gap_counts"].most_common(3)) or "N/A"
        ent30 = data.get("mod30_entropy", 0.0)
        cheb = data.get("chebyshev_bias", 0)
        self.stats_box.setText(
            f"GUE Mean: {g_mean:.3f} | Var: {g_var:.3f} (0.178)\n"
            f"Level Repulsion (<0.25): {rep*100:.1f}%\n"
            f"Mod-30 Entropy: {ent30:.3f} / 3.000 bits\n"
            f"Chebyshev Bias (3v1): {cheb:+d} | {top_gaps}"
        )

        
        self._apply_pattern_filter("All Categories")
        if hasattr(self, '_update_active_files_box') and isinstance(getattr(self, 'data', None), dict):
            _tag_counts = {}
            for _tags in (self.data.get('source_map') or {}).values():
                for _t in (_tags or []):
                    _tag_counts[_t] = _tag_counts.get(_t, 0) + 1
            self._update_active_files_box(getattr(self, 'files', None), _tag_counts, fallback_note=f'Active Dataset ({len(self.data.get("primes", [])):,} primes)')
        self.redraw()
        self.reset_zoom()

    def _on_zero_slider_changed(self, val):
        self.lbl_zeros.setText(f"Riemann Zeros (N_zeros): {val}")
        if not self.data:
            return
        ln_p = self.data["ln_p"]
        R, phi, pts_circle = compute_zeta_circle_coords(ln_p, n_zeros=val)
        self.data["R"] = R
        self.data["phi"] = phi
        self.data["views"]["Riemann-Zeta Prime Circle"] = pts_circle

        # Modulate Mod-30 Wheel Circle & Sacks Quadratic Spiral radially with Riemann-Zeta wave R (fixed angles, zero rotation)
        n = len(ln_p)
        if n > 0:
            r_scale = R / 0.55
            if "base_mod30" not in self.data:
                self.data["base_mod30"] = self.data["views"]["Mod-30 Wheel Circle"].copy()
            if "base_sacks" not in self.data:
                self.data["base_sacks"] = self.data["views"]["Sacks Quadratic Spiral"].copy()
            if "base_vogel" not in self.data and "Golden-Angle Phyllotaxis (Vogel Spiral)" in self.data["views"]:
                self.data["base_vogel"] = self.data["views"]["Golden-Angle Phyllotaxis (Vogel Spiral)"].copy()
            self.data["views"]["Mod-30 Wheel Circle"] = self.data["base_mod30"] * r_scale[:, None]
            self.data["views"]["Sacks Quadratic Spiral"] = self.data["base_sacks"] * r_scale[:, None]
            if "base_vogel" in self.data:
                self.data["views"]["Golden-Angle Phyllotaxis (Vogel Spiral)"] = self.data["base_vogel"] * r_scale[:, None]

        k_modes = max(2, min(int(val), len(ZETA_ZEROS)))
        z_m = ZETA_ZEROS[:k_modes]
        w_m = 1.0 / np.sqrt(0.25 + z_m**2)
        ws_x = np.sum(np.cos(np.outer(ln_p, z_m)) * w_m, axis=1)
        ws_y = np.sum(np.sin(np.outer(ln_p, z_m)) * w_m, axis=1)
        ws_scale = max(_safe_float(np.max(np.hypot(ws_x, ws_y))), 1e-6)
        self.data["views"]["String Worldsheet (X, tau)"] = np.column_stack([ws_x / ws_scale, ws_y / ws_scale])

        lat_rad = (R - 0.55) * (np.pi / 0.85)
        lat_rad = np.clip(lat_rad, -0.48 * np.pi, 0.48 * np.pi)
        lon_deg = ((np.degrees(phi) + 180.0) % 360.0) - 180.0
        lat_deg = np.degrees(lat_rad)
        self.data["lon_deg"] = lon_deg
        self.data["lat_deg"] = lat_deg
        self.data["views"]["Zeta Longitude / Latitude Map"] = np.column_stack([lon_deg, lat_deg])

        self.redraw()
    def _on_view_changed(self, _txt):
        if _txt == "Zeta Longitude / Latitude Map":
            self.globe_yaw = 0.0
            self.globe_pitch = 0.22
        self.redraw()
        self.reset_zoom()

    def _toggle_zero_sweep(self):
        if self.sweep_timer.isActive():
            self.sweep_timer.stop()
            stop_prime_audio_immediately()
            self.btn_sweep.setText("Sweep")
            self.prefix_frac = 1.0
            self.redraw()
        else:
            self.btn_sweep.setText("Stop")
            smode = self.sweep_mode.currentText() if hasattr(self, "sweep_mode") else ""
            interval = 1200 if ("Views" in smode or "Classes" in smode) else 240
            self.sweep_timer.start(interval)

    def _step_zero_sweep(self):
        if not self.data:
            return
        try:
            smode = self.sweep_mode.currentText() if hasattr(self, "sweep_mode") else "Sweep: N_zeros (1..100)"
            if "N_zeros" in smode:
                self.prefix_frac = 1.0
                nxt = self.zero_slider.value() + 1
                if nxt > 100:
                    nxt = 1
                self.zero_slider.setValue(nxt)
            elif "Prefix Wave" in smode:
                self.prefix_frac = getattr(self, "prefix_frac", 1.0) + 0.04
                if self.prefix_frac > 1.02:
                    self.prefix_frac = 0.08
                self.status_lbl.setText(f"Prefix Wave Sweep: {min(self.prefix_frac, 1.0)*100:.0f}% of primes")
                self.redraw()
            elif "All Circle/Projection Views" in smode:
                self.prefix_frac = 1.0
                nxt_v = (self.view_combo.currentIndex() + 1) % self.view_combo.count()
                self.view_combo.setCurrentIndex(nxt_v)
                self.status_lbl.setText(f"View Sweep: {self.view_combo.currentText()}")
            elif "All Prime Classes" in smode and hasattr(self, "class_filter"):
                self.prefix_frac = 1.0
                nxt_c = (self.class_filter.currentIndex() + 1) % self.class_filter.count()
                self.class_filter.setCurrentIndex(nxt_c)
                self.status_lbl.setText(f"Class Sweep: {self.class_filter.currentText()}")
            else:
                self.prefix_frac = 1.0
                self.sweep_phase = (getattr(self, "sweep_phase", 0.0) + 0.14) % (2.0 * math.pi)
                k_modes = max(2, min(int(self.zero_slider.value()), len(ZETA_ZEROS)))
                z_m = ZETA_ZEROS[:k_modes]
                w_m = 1.0 / np.sqrt(0.25 + z_m**2)
                arg = np.outer(self.data["ln_p"], z_m) + self.sweep_phase
                ws_x = np.sum(np.cos(arg) * w_m, axis=1)
                ws_y = np.sum(np.sin(arg) * w_m, axis=1)
                ws_scale = max(_safe_float(np.max(np.hypot(ws_x, ws_y))), 1e-6)
                self.data["views"]["String Worldsheet (X, tau)"] = np.column_stack([ws_x / ws_scale, ws_y / ws_scale])
                if self.view_combo.currentText() != "String Worldsheet (X, tau)":
                    self.view_combo.setCurrentText("String Worldsheet (X, tau)")
                else:
                    self.redraw()
        except Exception:
            traceback.print_exc()
    def _step_zoom_factor(self, factor):
        vb = self.plot.getPlotItem().getViewBox()
        vr = vb.viewRect()
        vb.scaleBy((factor, factor), center=vr.center())
        self._sync_zoom_slider_from_view()

    def _on_zoom_slider_changed(self, pct):
        if getattr(self, "_syncing_zoom_ui", False):
            return
        vb = self.plot.getPlotItem().getViewBox()
        c = vb.viewRect().center()
        half_span = 1.15 * (100.0 / max(float(pct), 10.0))
        self.plot.setXRange(c.x() - half_span, c.x() + half_span, padding=0.0)
        self.plot.setYRange(c.y() - half_span, c.y() + half_span, padding=0.0)

    def _sync_zoom_slider_from_view(self):
        if not hasattr(self, "zoom_slider"):
            return
        vr = self.plot.getPlotItem().getViewBox().viewRect()
        span = max(float(vr.width()), 1e-4)
        pct = int(round(100.0 * (2.30 / span)))
        self._syncing_zoom_ui = True
        self.zoom_slider.setValue(max(25, min(5000, pct)))
        self._syncing_zoom_ui = False

    def unpin_selection(self):
        self.pinned_idx = None
        self.hovered_idx = None
        self.pattern_members = []
        self.prp_beacons = []
        if hasattr(self, "tooltip") and self.tooltip is not None:
            self.tooltip.hide()
        if hasattr(self, "_reset_gue_panel"):
            self._reset_gue_panel()
        if hasattr(self, "class_filter") and self.class_filter.currentText() not in ("All Primes & Bridges", "All Prime Classes"):
            self.class_filter.currentTextChanged.emit(self.class_filter.currentText())
        elif hasattr(self, "_refresh_startup_dossier"):
            self._refresh_startup_dossier()
        elif getattr(self, "_opening_info_text", None) and getattr(self, "info_panel", None) is not None:
            self.info_panel.setText(self._opening_info_text)
        if hasattr(self, "status_lbl"):
            self.status_lbl.setText("Unpinned selection.")
        self.redraw()

    def reset_zoom(self):
        vb = self.plot.getPlotItem().getViewBox()
        vb.setAspectLocked(True, ratio=1.0)
        vb.setRange(QtCore.QRectF(-1.18, -1.18, 2.36, 2.36), padding=0.0, update=True)
        if hasattr(self, "zoom_slider"):
            self._syncing_zoom_ui = True
            self.zoom_slider.setValue(100)
            self._syncing_zoom_ui = False

    def showEvent(self, ev):
        super().showEvent(ev)
        QtCore.QTimer.singleShot(0, self.reset_zoom)
        QtCore.QTimer.singleShot(150, self.reset_zoom)
        QtCore.QTimer.singleShot(350, self.reset_zoom)

    def _project_3d_globe(self):
        phi = self.data["phi"]
        lat_rad = np.radians(self.data["lat_deg"])
        R = self.data["R"]
        rad_3d = 0.72 + 0.28 * (R / 1.05)

        x0 = rad_3d * np.cos(lat_rad) * np.cos(phi)
        y0 = rad_3d * np.sin(lat_rad)
        z0 = rad_3d * np.cos(lat_rad) * np.sin(phi)

        cy, sy = math.cos(self.globe_yaw), math.sin(self.globe_yaw)
        cp, sp = math.cos(self.globe_pitch), math.sin(self.globe_pitch)

        x1 = x0 * cy + z0 * sy
        z1 = -x0 * sy + z0 * cy
        y2 = y0 * cp - z1 * sp
        z2 = y0 * sp + z1 * cp

        pts_2d = np.column_stack([x1, y2])
        self.data["views"]["3D Prime Globe (360° Drag)"] = pts_2d
        return pts_2d, z2

    def _draw_3d_globe_wireframe(self):
        cy, sy = math.cos(self.globe_yaw), math.sin(self.globe_yaw)
        cp, sp = math.cos(self.globe_pitch), math.sin(self.globe_pitch)
        mode = self.view_combo.currentText() if hasattr(self, "view_combo") else "Riemann-Zeta Prime Circle"

        def rot_xyz(x, y, z):
            x1 = x * cy + z * sy
            z1 = -x * sy + z * cy
            y2 = y * cp - z1 * sp
            z2 = y * sp + z1 * cp
            persp = 4.2 / np.maximum(4.2 - z2, 1.0)
            return x1 * persp * 0.86, y2 * persp * 0.86, z2

        t_name = self.theme_combo.currentText() if hasattr(self, "theme_combo") else "Bioluminescent Plasma (Cyan / Magenta)"
        _, t_spec = get_sphere_theme_lut(t_name, max_alpha=220)
        sp_rgba = t_spec.get("spiral_rgba", (56, 232, 255, 145))
        rim_col = (sp_rgba[0], sp_rgba[1], sp_rgba[2], 215)
        eq_col = (sp_rgba[0], sp_rgba[1], sp_rgba[2], 150)
        grid_col = (max(24, sp_rgba[0] // 5), max(32, sp_rgba[1] // 5), max(48, sp_rgba[2] // 4), 125)
        t = np.linspace(0, 2 * np.pi, 160)

        if mode == "Mod-30 Wheel Circle":
            R_maj, r_tube = 0.68, 0.28
            for v_deg in range(0, 360, 45):
                vr = math.radians(v_deg)
                rad_xy = R_maj + r_tube * math.cos(vr)
                x, y, _ = rot_xyz(rad_xy * np.cos(t), np.full_like(t, r_tube * math.sin(vr)), rad_xy * np.sin(t))
                self.plot.plot(x, y, pen=pg.mkPen(rim_col if v_deg in (0, 180) else grid_col, width=1.4 if v_deg in (0, 180) else 0.9))
            for r30 in (1, 7, 11, 13, 17, 19, 23, 29):
                ang = (2.0 * math.pi * r30) / 30.0
                rad_xy = R_maj + r_tube * np.cos(t)
                x, y, _ = rot_xyz(rad_xy * math.cos(ang), r_tube * np.sin(t), rad_xy * np.sin(ang))
                self.plot.plot(x, y, pen=pg.mkPen(eq_col, width=1.2))
            return

        if mode == "Sacks Quadratic Spiral":
            for rad_p in (0.25, 0.45, 0.65, 0.82, 0.95):
                y_lev = 0.82 - 1.64 * (rad_p ** 2)
                x, y, _ = rot_xyz(rad_p * np.cos(t), np.full_like(t, y_lev), rad_p * np.sin(t))
                self.plot.plot(x, y, pen=pg.mkPen(rim_col if rad_p == 0.95 else grid_col, width=1.6 if rad_p == 0.95 else 0.95))
            r_rib = np.linspace(0.0, 0.95, 140)
            y_rib = 0.82 - 1.64 * (r_rib ** 2)
            for k_ang in range(0, 360, 45):
                ang = math.radians(k_ang)
                x, y, _ = rot_xyz(r_rib * math.cos(ang), y_rib, r_rib * np.sin(ang))
                self.plot.plot(x, y, pen=pg.mkPen(grid_col, width=0.9))
            return

        if mode == "Golden-Angle Phyllotaxis (Vogel Spiral)":
            for phi_deg in (0, 20, 40, 60, 78):
                pr = math.radians(phi_deg)
                rad_d = 0.96 * math.cos(pr)
                y_d = 0.96 * math.sin(pr) - 0.32
                x, y, _ = rot_xyz(rad_d * np.cos(t), np.full_like(t, y_d), rad_d * np.sin(t))
                self.plot.plot(x, y, pen=pg.mkPen(rim_col if phi_deg == 0 else grid_col, width=1.6 if phi_deg == 0 else 0.95))
            u_sp = np.linspace(0.0, 1.0, 220)
            phi_sp = 0.5 * np.pi * (1.0 - u_sp)
            rad_sp = 0.96 * np.cos(phi_sp)
            y_sp = 0.96 * np.sin(phi_sp) - 0.32
            golden_ang = math.pi * (3.0 - math.sqrt(5.0))
            for arm in range(5):
                th_sp = u_sp * 24.0 * golden_ang + arm * (2.0 * math.pi / 5.0)
                x, y, _ = rot_xyz(rad_sp * np.cos(th_sp), y_sp, rad_sp * np.sin(th_sp))
                self.plot.plot(x, y, pen=pg.mkPen(eq_col, width=1.1))
            return

        self.plot.plot(0.92 * np.cos(t), 0.92 * np.sin(t), pen=pg.mkPen(rim_col, width=1.8))
        for lat_d in (-60, -30, 0, 30, 60):
            lr = math.radians(lat_d)
            x, y, z = rot_xyz(np.cos(lr) * np.cos(t), np.full_like(t, np.sin(lr)), np.cos(lr) * np.sin(t))
            self.plot.plot(x, y, pen=pg.mkPen(eq_col if lat_d == 0 else grid_col, width=1.3 if lat_d == 0 else 0.9))
        for lon_d in range(0, 180, 30):
            lnr = math.radians(lon_d)
            x, y, z = rot_xyz(np.cos(t) * math.cos(lnr), np.sin(t), np.cos(t) * math.sin(lnr))
            self.plot.plot(x, y, pen=pg.mkPen("#1e293b", width=0.9))
    def _draw_3d_solar_corona(self, pts_3d):
        theme_name = self.theme_combo.currentText() if hasattr(self, "theme_combo") else "Bioluminescent Plasma (Cyan / Magenta)"
        lut, spec = get_sphere_theme_lut(theme_name, max_alpha=145)
        wave_amp = _safe_float(spec.get("wave_amp", 0.14))
        yaw = _safe_float(getattr(self, "globe_yaw", 0.48))
        pitch = _safe_float(getattr(self, "globe_pitch", 0.34))

        res = 260
        grid = np.linspace(-1.22, 1.22, res)
        gx, gy = np.meshgrid(grid, grid)
        rr = np.hypot(gx, gy)
        sphere_mask = rr <= 1.0
        z_surf = np.zeros_like(rr)
        z_surf[sphere_mask] = np.sqrt(np.maximum(0.0, 1.0 - rr[sphere_mask] ** 2))

        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        x_rot = gx * cy - z_surf * sy
        z_rot = gx * sy + z_surf * cy
        y_rot = gy * cp + z_rot * sp
        ridges = np.zeros_like(rr)
        ridges[sphere_mask] = wave_amp * (
            0.55 * np.sin(15.0 * x_rot[sphere_mask] + 5.0 * np.sin(6.0 * y_rot[sphere_mask])) +
            0.45 * np.cos(19.0 * y_rot[sphere_mask] - 4.0 * np.cos(7.0 * z_rot[sphere_mask]))
        )

        limb = np.zeros_like(rr)
        limb[sphere_mask] = 0.56 + 0.40 * (1.0 - 0.55 * z_surf[sphere_mask]) + ridges[sphere_mask]
        corona = np.exp(-((np.maximum(rr - 0.98, 0.0)) / 0.075) ** 2) * 0.54 * (rr > 0.96)
        H = np.clip(limb + corona, 0.0, 1.0)
        if len(pts_3d) > 0:
            H_pts, _, _ = np.histogram2d(pts_3d[:, 0], pts_3d[:, 1], bins=res, range=[[-1.22, 1.22], [-1.22, 1.22]])
            rad = 9
            x = np.arange(-rad, rad + 1, dtype=float)
            kern = np.exp(-0.5 * (x / 3.2) ** 2)
            kern /= kern.sum()
            H_pts = np.apply_along_axis(lambda m: np.convolve(m, kern, mode="same"), 0, H_pts)
            H_pts = np.apply_along_axis(lambda m: np.convolve(m, kern, mode="same"), 1, H_pts)
            if H_pts.max() > 0:
                H = np.clip(0.68 * H + 0.45 * np.power(H_pts / H_pts.max(), 0.55), 0.0, 1.0)
        img = pg.ImageItem(H.T)
        img.setLookupTable(lut)
        img.setRect(QtCore.QRectF(-1.22, -1.22, 2.44, 2.44))
        img.setZValue(-10)
        img.setAcceptedMouseButtons(QtCore.Qt.NoButton)
        self.plot.addItem(img)

    def _ensure_capture_dir(self, subfolder="captures"):
        cap_dir = os.path.join(BASE_DIR, subfolder)
        os.makedirs(cap_dir, exist_ok=True)
        return cap_dir

    def _grab_video_crop_pixmap(self):
        crop_rect = getattr(self, "_rec_crop_rect", None)
        if crop_rect is not None:
            screen = QtWidgets.QApplication.primaryScreen()
            if screen is not None:
                try:
                    full_pm = screen.grabWindow(0)
                    if not full_pm.isNull():
                        dpr = full_pm.devicePixelRatio()
                        scaled = QtCore.QRect(
                            int(crop_rect.x() * dpr),
                            int(crop_rect.y() * dpr),
                            int(crop_rect.width() * dpr),
                            int(crop_rect.height() * dpr),
                        )
                        return full_pm.copy(scaled)
                except Exception:
                    pass
        return self._grab_plot_pixmap(full_window=False)

    def _grab_plot_pixmap(self, full_window=False):
        target = self if full_window else self.plot
        screen = QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            try:
                pix = screen.grabWindow(int(target.winId()))
                if not pix.isNull() and pix.width() > 10 and pix.height() > 10:
                    return pix
            except Exception:
                pass
        return target.grab()

    def _run_crop_overlay(self, pixmap):
        class _ScreenCropDialog(QtWidgets.QDialog):
            def __init__(dlg, pm, parent=None):
                super().__init__(parent)
                dlg.orig_pix = pm
                dlg.cropped_pix = None
                dlg.origin = None
                frameless = getattr(QtCore.Qt, "FramelessWindowHint", None) or QtCore.Qt.WindowType.FramelessWindowHint
                ontop = getattr(QtCore.Qt, "WindowStaysOnTopHint", None) or QtCore.Qt.WindowType.WindowStaysOnTopHint
                dlg.setWindowFlags(frameless | ontop)
                cross_cur = getattr(QtCore.Qt, "CrossCursor", None) or QtCore.Qt.CursorShape.CrossCursor
                dlg.setCursor(cross_cur)
                dlg.setGeometry(0, 0, pm.width(), pm.height())
                rect_shape = getattr(QtWidgets.QRubberBand, "Rectangle", None) or QtWidgets.QRubberBand.Shape.Rectangle
                dlg.rubber = QtWidgets.QRubberBand(rect_shape, dlg)
                dlg.hint = QtWidgets.QLabel("  Drag to crop  •  Enter / Double-Click = Full Plot  •  Esc = Cancel  ", dlg)
                dlg.hint.setStyleSheet("background-color: rgba(15, 23, 42, 230); color: #38bdf8; font-weight: bold; padding: 6px 12px; border: 1px solid #38bdf8; border-radius: 6px;")
                dlg.hint.adjustSize()
                dlg.hint.move(max(16, (pm.width() - dlg.hint.width()) // 2), 18)

            def paintEvent(dlg, ev):
                p = QtGui.QPainter(dlg)
                p.drawPixmap(0, 0, dlg.orig_pix)
                p.fillRect(dlg.rect(), QtGui.QColor(0, 0, 0, 85))
                if dlg.rubber.isVisible() and dlg.rubber.width() > 2 and dlg.rubber.height() > 2:
                    r = dlg.rubber.geometry()
                    p.drawPixmap(r, dlg.orig_pix, r)
                    p.setPen(QtGui.QPen(QtGui.QColor("#38bdf8"), 2))
                    p.drawRect(r)

            def mousePressEvent(dlg, ev):
                pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
                dlg.origin = pos
                dlg.rubber.setGeometry(QtCore.QRect(dlg.origin, QtCore.QSize()))
                dlg.rubber.show()
                dlg.update()

            def mouseMoveEvent(dlg, ev):
                if dlg.origin is not None:
                    pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
                    dlg.rubber.setGeometry(QtCore.QRect(dlg.origin, pos).normalized())
                    dlg.update()

            def mouseReleaseEvent(dlg, ev):
                if dlg.origin is not None:
                    pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
                    rect = QtCore.QRect(dlg.origin, pos).normalized()
                    dlg.origin = None
                    if rect.width() >= 8 and rect.height() >= 8:
                        dpr = dlg.orig_pix.devicePixelRatio()
                        scaled = QtCore.QRect(int(rect.x() * dpr), int(rect.y() * dpr), int(rect.width() * dpr), int(rect.height() * dpr))
                        dlg.cropped_pix = dlg.orig_pix.copy(scaled)
                        dlg.accept()

            def mouseDoubleClickEvent(dlg, ev):
                dlg.cropped_pix = None
                dlg.accept()

            def keyPressEvent(dlg, ev):
                esc_k = getattr(QtCore.Qt, "Key_Escape", None) or QtCore.Qt.Key.Key_Escape
                ret_k = getattr(QtCore.Qt, "Key_Return", None) or QtCore.Qt.Key.Key_Return
                ent_k = getattr(QtCore.Qt, "Key_Enter", None) or QtCore.Qt.Key.Key_Enter
                if ev.key() == esc_k:
                    dlg.reject()
                elif ev.key() in (ret_k, ent_k):
                    dlg.cropped_pix = None
                    dlg.accept()

        dlg = _ScreenCropDialog(pixmap, self)
        dlg.selected_rect = None
        orig_release = dlg.mouseReleaseEvent
        def _wrapped_release(ev):
            if dlg.origin is not None:
                pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
                r = QtCore.QRect(dlg.origin, pos).normalized()
                if r.width() >= 8 and r.height() >= 8:
                    dlg.selected_rect = r
            orig_release(ev)
        dlg.mouseReleaseEvent = _wrapped_release
        exec_fn = getattr(dlg, "exec", None) or dlg.exec_
        res = exec_fn()
        accepted = getattr(QtWidgets.QDialog, "Accepted", None) or QtWidgets.QDialog.DialogCode.Accepted
        return (res == accepted), dlg.cropped_pix, dlg.selected_rect

    def _capture_screenshot(self):
        try:
            screen = QtWidgets.QApplication.primaryScreen()
            full_pix = screen.grabWindow(0) if screen is not None else self._grab_plot_pixmap(full_window=True)
            if full_pix.isNull():
                full_pix = self._grab_plot_pixmap(full_window=True)
            ok_dialog, cropped, _ = self._run_crop_overlay(full_pix)
            if not ok_dialog:
                return
            final_pix = cropped if cropped is not None else self._grab_plot_pixmap(full_window=False)
            cap_dir = self._ensure_capture_dir("captures")
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_path = os.path.join(cap_dir, f"prime_sphere_{ts}.png")
            ok = final_pix.save(out_path, "PNG")
            cb = QtWidgets.QApplication.clipboard()
            if cb is not None:
                cb.setPixmap(final_pix)
            msg = f"Saved cropped screenshot: {out_path}" if ok else f"Failed saving PNG to {out_path}"
            if hasattr(self, "statusBar") and self.statusBar() is not None:
                self.statusBar().showMessage(msg, 7000)
            if getattr(self, "info_panel", None) is not None:
                self.info_panel.append(f"\n[SCREENSHOT] {msg}")
            print(f"[Capture] {msg}")
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print(f"[Capture] Screenshot error: {exc}")

    def _toggle_video_capture(self, checked):
        if checked:
            screen = QtWidgets.QApplication.primaryScreen()
            full_pix = screen.grabWindow(0) if screen is not None else self._grab_plot_pixmap(full_window=True)
            if full_pix.isNull():
                full_pix = self._grab_plot_pixmap(full_window=True)
            ok_dialog, _, sel_rect = self._run_crop_overlay(full_pix)
            if not ok_dialog:
                self.btn_record_video.blockSignals(True)
                self.btn_record_video.setChecked(False)
                self.btn_record_video.blockSignals(False)
                return
            self._rec_crop_rect = sel_rect
            vid_dir = self._ensure_capture_dir("Videos")
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            pix = self._grab_video_crop_pixmap()
            w = max(2, pix.width() - (pix.width() % 2))
            h = max(2, pix.height() - (pix.height() % 2))
            self._rec_size = (w, h)
            self._rec_frames = 0
            self._rec_pil_frames = []
            self._rec_writer = None
            self._rec_mode = None

            try:
                import cv2
                out_mp4 = os.path.join(vid_dir, f"prime_sphere_{ts}.mp4")
                writer = cv2.VideoWriter(out_mp4, cv2.VideoWriter_fourcc(*"mp4v"), 20.0, self._rec_size)
                if not writer.isOpened():
                    out_mp4 = os.path.join(vid_dir, f"prime_sphere_{ts}.avi")
                    writer = cv2.VideoWriter(out_mp4, cv2.VideoWriter_fourcc(*"MJPG"), 20.0, self._rec_size)
                if writer.isOpened():
                    self._rec_writer = writer
                    self._rec_path = out_mp4
                    self._rec_mode = "cv2"
            except Exception:
                pass

            if self._rec_mode is None:
                self._rec_path = os.path.join(vid_dir, f"prime_sphere_{ts}.gif")
                self._rec_mode = "gif"

            self._rec_timer = QtCore.QTimer(self)
            self._rec_timer.timeout.connect(self._grab_video_frame)
            self._rec_timer.start(65)
            self.btn_record_video.setText("⏹ Stop Recording")
            self.btn_record_video.setStyleSheet("background-color: #dc2626; color: white; font-weight: bold;")
            msg = f"Recording ({self._rec_mode.upper()}) -> {self._rec_path}"
            if hasattr(self, "statusBar") and self.statusBar() is not None:
                self.statusBar().showMessage(msg, 0)
            print(f"[Capture] {msg}")
        else:
            if getattr(self, "_rec_timer", None) is not None:
                self._rec_timer.stop()
                self._rec_timer = None
            if getattr(self, "_rec_writer", None) is not None:
                self._rec_writer.release()
                self._rec_writer = None
            saved_path = getattr(self, "_rec_path", "")
            n_frames = getattr(self, "_rec_frames", 0)
            if getattr(self, "_rec_mode", None) == "gif" and getattr(self, "_rec_pil_frames", None):
                try:
                    frames = self._rec_pil_frames
                    frames[0].save(saved_path, save_all=True, append_images=frames[1:], duration=65, loop=0, optimize=True)
                except Exception as exc:
                    print(f"[Capture] GIF encode error: {exc}")
                self._rec_pil_frames = []
            self.btn_record_video.setText("⏺ Record Video")
            self.btn_record_video.setStyleSheet("")
            msg = f"Saved video ({n_frames} frames): {saved_path}"
            if hasattr(self, "statusBar") and self.statusBar() is not None:
                self.statusBar().showMessage(msg, 8000)
            if getattr(self, "info_panel", None) is not None:
                self.info_panel.append(f"\n[VIDEO SAVED] {msg}")
            print(f"[Capture] {msg}")

    def _grab_video_frame(self):
        if not getattr(self, "_rec_mode", None):
            return
        try:
            pix = self._grab_video_crop_pixmap()
            buf = QtCore.QBuffer()
            qiodevice_rw = getattr(QtCore.QIODevice, "ReadWrite", None)
            if qiodevice_rw is None and hasattr(QtCore.QIODevice, "OpenModeFlag"):
                qiodevice_rw = QtCore.QIODevice.OpenModeFlag.ReadWrite
            buf.open(qiodevice_rw)
            pix.save(buf, "PNG")
            raw_bytes = bytes(buf.data())
            buf.close()
            if not raw_bytes:
                return

            if self._rec_mode == "cv2" and self._rec_writer is not None:
                import cv2
                arr = np.frombuffer(raw_bytes, dtype=np.uint8)
                bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if bgr is not None:
                    tw, th = self._rec_size
                    if (bgr.shape[1], bgr.shape[0]) != (tw, th):
                        bgr = cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA)
                    self._rec_writer.write(bgr)
                    self._rec_frames = getattr(self, "_rec_frames", 0) + 1
            elif self._rec_mode == "gif":
                from PIL import Image
                import io
                im = Image.open(io.BytesIO(raw_bytes)).convert("P", palette=Image.ADAPTIVE)
                self._rec_pil_frames.append(im)
                self._rec_frames = getattr(self, "_rec_frames", 0) + 1
        except Exception as exc:
            print(f"[Capture] Frame grab error: {exc}")

    def _mollweide_project(self, lon_deg, lat_deg):
        import numpy as _np
        lam = _np.radians(lon_deg)
        phi = _np.radians(lat_deg)
        theta = phi.copy()
        target = _np.pi * _np.sin(phi)
        for _ in range(8):
            denom = 2.0 + 2.0 * _np.cos(2.0 * theta)
            denom = _np.where(_np.abs(denom) < 1e-9, 1e-9, denom)
            theta = theta - (2.0 * theta + _np.sin(2.0 * theta) - target) / denom
        x = (2.0 * math.sqrt(2.0) / math.pi) * lam * _np.cos(theta)
        y = math.sqrt(2.0) * _np.sin(theta)
        return _np.column_stack([x * (0.98 / (2.0 * math.sqrt(2.0))), y * (0.49 / math.sqrt(2.0))])

    def _draw_mollweide_graticule(self):
        import numpy as _np
        t = _np.linspace(-_np.pi / 2.0, _np.pi / 2.0, 200)
        x_rim = 0.98 * _np.cos(t)
        y_rim = 0.49 * _np.sin(t)
        self.plot.plot(x_rim, y_rim, pen=pg.mkPen("#f59e0b", width=1.8))
        self.plot.plot(-x_rim, y_rim, pen=pg.mkPen("#f59e0b", width=1.8))

        lons = _np.linspace(-180.0, 180.0, 180)
        for lat_d in (-60.0, -30.0, 0.0, 30.0, 60.0):
            pts_lat = self._mollweide_project(lons, _np.full_like(lons, lat_d))
            pen_lat = pg.mkPen("#38bdf8" if lat_d == 0.0 else "#334155", width=1.3 if lat_d == 0.0 else 0.9)
            self.plot.plot(pts_lat[:, 0], pts_lat[:, 1], pen=pen_lat)

        lats = _np.linspace(-90.0, 90.0, 140)
        for lon_d in range(-180, 181, 30):
            pts_lon = self._mollweide_project(_np.full_like(lats, float(lon_d)), lats)
            pen_lon = pg.mkPen("#38bdf8" if lon_d == 0 else "#334155", width=1.3 if lon_d == 0 else 0.9)
            self.plot.plot(pts_lon[:, 0], pts_lon[:, 1], pen=pen_lon)

        for txt_str, lx in (("270°", -0.50), ("0°", 0.0), ("90°", 0.48)):
            lbl = pg.TextItem(txt_str, color="#fde047", anchor=(0.5, 0.5))
            lbl.setFont(QtGui.QFont("Consolas", 11, QtGui.QFont.Bold))
            lbl.setPos(lx, 0.04)
            lbl.setZValue(30)
            self.plot.addItem(lbl)

    def _rot_ellipsoid_pts(self, x0, y0, z0):
        import numpy as _np
        yaw = float(getattr(self, "globe_yaw", 0.0))
        pitch = float(getattr(self, "globe_pitch", 0.0))
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        x1 = x0 * cy + z0 * sy
        z1 = -x0 * sy + z0 * cy
        y2 = y0 * cp - z1 * sp
        z2 = y0 * sp + z1 * cp
        persp = 4.2 / _np.maximum(4.2 - z2, 1.0)
        return x1 * persp, y2 * persp, z2

    def _draw_3d_zeta_ellipsoid(self):
        import numpy as _np
        # Full 360-degree latitude parallels (-60, -30, 0, +30, +60) around the closed 2:1 oblate ellipsoid
        lam_full = _np.linspace(-_np.pi, _np.pi, 240)
        for lat_d in (-60.0, -30.0, 0.0, 30.0, 60.0):
            phi_r = math.radians(lat_d)
            x0 = 0.98 * math.cos(phi_r) * _np.sin(lam_full)
            y0 = _np.full_like(lam_full, 0.49 * math.sin(phi_r))
            z0 = 0.49 * math.cos(phi_r) * _np.cos(lam_full)
            px, py, _ = self._rot_ellipsoid_pts(x0, y0, z0)
            pen_lat = pg.mkPen("#f59e0b" if lat_d == 0.0 else "#334155", width=1.6 if lat_d == 0.0 else 0.95)
            self.plot.plot(px, py, pen=pen_lat)

        # Full 360-degree longitude meridians every 30 degrees
        phi_full = _np.linspace(-_np.pi / 2.0, _np.pi / 2.0, 140)
        for lon_d in range(-180, 180, 30):
            lam_r = math.radians(lon_d)
            x0 = 0.98 * _np.cos(phi_full) * math.sin(lam_r)
            y0 = 0.49 * _np.sin(phi_full)
            z0 = 0.49 * _np.cos(phi_full) * math.cos(lam_r)
            px, py, _ = self._rot_ellipsoid_pts(x0, y0, z0)
            pen_lon = pg.mkPen("#38bdf8" if lon_d in (0, -180) else "#334155", width=1.3 if lon_d in (0, -180) else 0.95)
            self.plot.plot(px, py, pen=pen_lon)

        # 3D surface-mounted 270 / 0 / 90 degree markers on the ellipsoid equator
        for txt_str, deg_l in (("270°", -90.0), ("0°", 0.0), ("90°", 90.0)):
            lr = math.radians(deg_l)
            px, py, pz = self._rot_ellipsoid_pts(
                _np.array([0.98 * math.sin(lr)]),
                _np.array([0.04]),
                _np.array([0.49 * math.cos(lr)])
            )
            if float(pz[0]) >= -0.10:
                lbl = pg.TextItem(txt_str, color="#fde047", anchor=(0.5, 0.5))
                lbl.setFont(QtGui.QFont("Consolas", 11, QtGui.QFont.Bold))
                lbl.setPos(float(px[0]), float(py[0]))
                lbl.setZValue(30)
                self.plot.addItem(lbl)

    def _apply_3d_transform(self, pts, mode=""):
        import numpy as _np
        if pts is None or len(pts) == 0:
            return pts, None
        if mode == "Zeta Longitude / Latitude Map":
            lon_d = self.data.get("lon_deg")
            lat_d = self.data.get("lat_deg")
            if lon_d is not None and lat_d is not None and len(lon_d) == len(pts):
                lam = _np.radians(lon_d)
                phi = _np.radians(lat_d)
                x0 = 0.98 * _np.cos(phi) * _np.sin(lam)
                y0 = 0.49 * _np.sin(phi)
                z0 = 0.49 * _np.cos(phi) * _np.cos(lam)
                yaw = float(getattr(self, "globe_yaw", 0.0))
                pitch = float(getattr(self, "globe_pitch", 0.22))
                cy, sy = math.cos(yaw), math.sin(yaw)
                cp, sp = math.cos(pitch), math.sin(pitch)
                x1 = x0 * cy + z0 * sy
                z1 = -x0 * sy + z0 * cy
                y2 = y0 * cp - z1 * sp
                z2 = y0 * sp + z1 * cp
                persp = 4.2 / _np.maximum(4.2 - z2, 1.0)
                return _np.column_stack([x1 * persp, y2 * persp]), z2
            return pts, None

        arr = _np.asarray(pts, dtype=float)
        x, y, n = arr[:, 0], arr[:, 1], len(arr)
        r = _np.hypot(x, y)
        theta = _np.arctan2(y, x)
        r_norm = _np.clip(r / max(float(_np.max(r)), 1e-6), 0.0, 1.0)

        if mode == "Mod-30 Wheel Circle":
            tube_ang = 2.0 * _np.pi * r_norm - _np.pi
            R_maj, r_tube = 0.68, 0.28
            rad_xy = R_maj + r_tube * _np.cos(tube_ang)
            x0 = rad_xy * _np.cos(theta)
            y0 = r_tube * _np.sin(tube_ang)
            z0 = rad_xy * _np.sin(theta)
        elif mode == "Sacks Quadratic Spiral":
            # 3D Conical Spiral Vortex: wide base at bottom, sharp vertex at top
            rad_c = 0.94 * r_norm
            y0 = 0.86 - 1.72 * r_norm
            x0 = rad_c * _np.cos(theta)
            z0 = rad_c * _np.sin(theta)
        elif mode == "Golden-Angle Phyllotaxis (Vogel Spiral)":
            # 3D Fibonacci Pinecone / Ovule: full pole-to-pole tapered profile
            u_p = _np.clip(r_norm, 0.0, 1.0)
            y0 = 0.95 * (1.0 - 2.0 * u_p)
            taper = _np.sin(_np.pi * u_p) ** 0.72 * (1.15 - 0.35 * u_p)
            rad_p = 0.88 * taper
            x0 = rad_p * _np.cos(theta)
            z0 = rad_p * _np.sin(theta)
        elif mode == "Riemann-Zeta Prime Circle":
            R_val = self.data.get("R")
            phi_val = self.data.get("phi")
            if R_val is not None and phi_val is not None and len(R_val) == n:
                u_rank = (_np.arange(n, dtype=float) + 0.5) / max(n, 1)
                r_centered = R_val - float(_np.mean(R_val))
                r_span = max(float(_np.max(_np.abs(r_centered))), 1e-6)
                y0 = _np.clip((1.0 - 2.0 * u_rank) + 0.28 * (r_centered / r_span), -0.98, 0.98)
                ring_r = _np.sqrt(_np.maximum(0.0, 1.0 - y0 * y0)) * (0.86 + 0.06 * (r_centered / r_span))
                x0 = ring_r * _np.cos(phi_val)
                z0 = ring_r * _np.sin(phi_val)
            else:
                y0 = _np.clip(1.0 - 2.0 * r_norm, -1.0, 1.0)
                ring_r = _np.sqrt(_np.maximum(0.0, 1.0 - y0 * y0))
                x0, z0 = ring_r * _np.cos(theta), ring_r * _np.sin(theta)
        else:
            y0 = _np.clip(1.0 - 2.0 * ((_np.arange(n, dtype=float) + 0.5) / max(n, 1)), -1.0, 1.0)
            ring_r = _np.sqrt(_np.maximum(0.0, 1.0 - y0 * y0)) * (0.85 + 0.15 * r_norm)
            x0, z0 = ring_r * _np.cos(theta), ring_r * _np.sin(theta)

        yaw, pitch = float(getattr(self, "globe_yaw", 0.48)), float(getattr(self, "globe_pitch", 0.34))
        cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
        x1 = x0 * cy + z0 * sy
        z1 = -x0 * sy + z0 * cy
        y2 = y0 * cp - z1 * sp
        z2 = y0 * sp + z1 * cp
        persp = 4.2 / _np.maximum(4.2 - z2, 1.0)
        return _np.column_stack([x1 * persp * 0.86, y2 * persp * 0.86]), z2
    def _filter_indices_by_class(self, sel_cls, n_vis):
        labels = self.data["labels"][:n_vis]
        primes = self.data["primes"][:n_vis]
        if not sel_cls or sel_cls == "All Primes & Bridges":
            return list(range(n_vis))
        p_set = set(self.data["primes"])
        matched = []
        for i in range(n_vis):
            lbl = labels[i]
            p = primes[i]
            if lbl == sel_cls:
                matched.append(i)
            elif sel_cls == "Titanic Prime (>=1000d)" and len(str(p)) >= 1000:
                matched.append(i)
            elif sel_cls == "Mersenne Prime (2^p-1)" and p > 3 and ((p + 1) & p) == 0:
                matched.append(i)
            elif sel_cls == "Proth / Fermat / Cullen" and p > 2 and ((p - 1) & (p - 2)) == 0:
                matched.append(i)
            elif sel_cls == "Sophie Germain / Safe" and ((2 * p + 1) in p_set or ((p - 1) % 2 == 0 and ((p - 1) // 2) in p_set)):
                matched.append(i)
            elif sel_cls == "Quadruplet / Quintuplet+" and (
                ((p + 2) in p_set and (p + 6) in p_set and (p + 8) in p_set) or
                ((p - 2) in p_set and (p - 6) in p_set and (p - 8) in p_set)
            ):
                matched.append(i)
            elif sel_cls == "Triplet / Twin Cluster" and (
                (p + 2) in p_set or (p - 2) in p_set or "Twin" in lbl or "Triplet" in lbl
            ):
                matched.append(i)
            elif sel_cls == "Cousin / Sexy Cluster" and (
                (p + 4) in p_set or (p - 4) in p_set or (p + 6) in p_set or (p - 6) in p_set
            ):
                matched.append(i)
            elif sel_cls == "Cunningham 2p+-1 Bridge" and (
                (2 * p + 1) in p_set or (2 * p - 1) in p_set or
                ((p - 1) % 2 == 0 and ((p - 1) // 2) in p_set) or
                ((p + 1) % 2 == 0 and ((p + 1) // 2) in p_set) or
                "Cunningham" in lbl or "Bridge" in lbl
            ):
                matched.append(i)
            elif sel_cls == "137-Anchored Frontier" and str(p).startswith("137") and len(str(p)) >= 15:
                matched.append(i)
            elif sel_cls == "Isolated Prime" and lbl == "Isolated Prime (k=1)":
                matched.append(i)
        return matched


    def _on_toggle_absorption_lines(self, checked):
        self.redraw()
        if getattr(self, "pinned_idx", None) is not None and getattr(self, "info_panel", None) is not None:
            self.info_panel.setText("PINNED CLUSTER (Right-click to unpin):\n" + self._format_prime_summary(self.pinned_idx, short=False))


    def _on_toggle_quantum_jumps(self, checked):
        self.redraw()
        if getattr(self, "pinned_idx", None) is not None and getattr(self, "info_panel", None) is not None:
            self.info_panel.setText("PINNED CLUSTER (Right-click to unpin):\n" + self._format_prime_summary(self.pinned_idx, short=False))


    def _collect_outer_and_inner_front_nodes(self, pts, vis_mask=None, z_depth=None, max_nodes=240):
        n = len(pts)
        if vis_mask is None:
            vis_mask = getattr(self, "_last_vis_mask", np.ones(n, dtype=bool))
        base_idx = np.flatnonzero(vis_mask) if len(vis_mask) == n else np.arange(n)
        if base_idx.size == 0:
            return np.empty((0, 2), dtype=float), np.empty(0, dtype=float), np.empty(0, dtype=int)

        has_z = (z_depth is not None and len(z_depth) == n)
        if has_z:
            z_max = max(float(np.max(np.abs(z_depth))), 1e-4)
            outer_idx = base_idx[z_depth[base_idx] >= -0.06 * z_max]
        else:
            outer_idx = base_idx

        ln_all = np.asarray(self.data["ln_p"], dtype=np.float64) if "ln_p" in self.data else np.array([_safe_log(x) for x in self.data["primes"]], dtype=np.float64)

        use_inner = (
            getattr(self, "chk_spiral", None) is not None
            and self.chk_spiral.isChecked()
            and getattr(self, "_last_sp_3d_core", None) is not None
            and len(self._last_sp_3d_core) == n
        )

        if use_inner:
            inner_pts_all = self._last_sp_3d_core
            inner_z = getattr(self, "_last_sp_3d_z", None)
            if inner_z is not None and len(inner_z) == n:
                iz_max = max(float(np.max(np.abs(inner_z))), 1e-4)
                inner_idx = base_idx[inner_z[base_idx] >= -0.06 * iz_max]
            else:
                inner_idx = base_idx

            half_cap = max(20, max_nodes // 2)
            if outer_idx.size > half_cap:
                outer_idx = outer_idx[np.linspace(0, outer_idx.size - 1, half_cap, dtype=int)]
            if inner_idx.size > half_cap:
                inner_idx = inner_idx[np.linspace(0, inner_idx.size - 1, half_cap, dtype=int)]

            comb_pts = np.vstack([pts[outer_idx], inner_pts_all[inner_idx]])
            comb_ln = np.concatenate([ln_all[outer_idx], ln_all[inner_idx]])
            comb_pidx = np.concatenate([outer_idx, inner_idx])
            return comb_pts, comb_ln, comb_pidx

        if outer_idx.size > max_nodes:
            outer_idx = outer_idx[np.linspace(0, outer_idx.size - 1, max_nodes, dtype=int)]
        return pts[outer_idx], ln_all[outer_idx], outer_idx

    def _select_top1_per_node_pairs(self, iu, ju, errors, m_nodes, max_edges):
        if len(iu) == 0:
            return np.empty(0, dtype=int)
        order = np.argsort(errors)
        used = np.zeros(m_nodes, dtype=bool)
        chosen = []
        for idx_e in order:
            u = int(iu[idx_e])
            v = int(ju[idx_e])
            if not used[u] and not used[v]:
                used[u] = True
                used[v] = True
                chosen.append(int(idx_e))
                if len(chosen) >= max_edges:
                    break
        return np.asarray(chosen, dtype=int)

    def _draw_absorption_lines(self, pts, vis_mask=None, z_depth=None):
        """Dark Spectral Gaps: 1-to-1 primary destructive anti-resonance dE * gamma_1 ≈ (2m + 1)*pi across outer & inner sphere primes."""
        if self.data is None or pts is None or len(pts) < 2:
            return
        c_pts, c_ln, c_pidx = self._collect_outer_and_inner_front_nodes(pts, vis_mask=vis_mask, z_depth=z_depth, max_nodes=260)
        m = len(c_pts)
        if m < 2:
            return

        gamma_1 = float(ZETA_ZEROS[0]) if len(ZETA_ZEROS) > 0 else 14.1347251417
        iu, ju = np.triu_indices(m, k=1)
        de_pairs = np.abs(c_ln[iu] - c_ln[ju])
        d2d = np.hypot(c_pts[iu, 0] - c_pts[ju, 0], c_pts[iu, 1] - c_pts[ju, 1])

        cand = np.flatnonzero((c_pidx[iu] != c_pidx[ju]) & (de_pairs > 1e-4) & np.isfinite(d2d) & (d2d > 1e-5) & (d2d < 0.65))
        if cand.size == 0:
            return

        # Primary Riemann zero destructive anti-resonance: (dE * gamma_1) / (2*pi) - 0.5 ≈ integer m
        half_cycles = (de_pairs[cand] * gamma_1) / (2.0 * np.pi) - 0.5
        err = np.abs(half_cycles - np.round(half_cycles))
        strict = cand[err < 0.045]
        strict_err = err[err < 0.045]
        if strict.size == 0:
            top_k = np.argsort(err)[:min(m // 2, cand.size)]
            strict, strict_err = cand[top_k], err[top_k]

        picked = self._select_top1_per_node_pairs(iu[strict], ju[strict], strict_err, m, max_edges=max(1, m // 2))
        if picked.size == 0:
            return

        sel = strict[picked]
        p1, p2 = c_pts[iu[sel]], c_pts[ju[sel]]
        sx = np.empty(len(p1) * 2, dtype=float)
        sy = np.empty(len(p1) * 2, dtype=float)
        sx[0::2], sx[1::2] = p1[:, 0], p2[:, 0]
        sy[0::2], sy[1::2] = p1[:, 1], p2[:, 1]
        item = pg.PlotCurveItem(x=sx, y=sy, connect="pairs", pen=pg.mkPen((244, 63, 94, 225), width=1.65))
        item.setZValue(39)
        self.plot.addItem(item)

    def _draw_discrete_spectral_lines(self, pts, vis_mask, mode):
        if self.data is None or "primes" not in self.data or pts is None or len(pts) == 0:
            return
        raw_primes_sp = self.data["primes"]
        n_sp = min(len(raw_primes_sp), len(pts))
        cand_idxs = np.flatnonzero(vis_mask[:n_sp]) if (vis_mask is not None and len(vis_mask) >= n_sp) else np.arange(n_sp)
        if len(cand_idxs) == 0:
            return

        n_z_sp = int(self.zero_slider.value()) if hasattr(self, "zero_slider") else 25
        gammas_sp = np.asarray(ZETA_ZEROS[:max(1, min(n_z_sp, len(ZETA_ZEROS)))], dtype=float)
        if "ln_p" in self.data:
            ln_all_sp = np.asarray(self.data["ln_p"][:n_sp], dtype=float)
        else:
            ln_all_sp = np.array([_safe_log(raw_primes_sp[i]) for i in range(n_sp)], dtype=float)

        eval_idxs = cand_idxs if len(cand_idxs) <= 1800 else cand_idxs[np.linspace(0, len(cand_idxs) - 1, 1800, dtype=int)]
        spec_int = np.abs(np.mean(np.exp(1j * np.outer(ln_all_sp[eval_idxs], gammas_sp)), axis=1))
        sp_mean = _safe_float(np.mean(spec_int))
        sp_std = _safe_float(np.std(spec_int))
        thresh_sp = sp_mean + 0.45 * sp_std
        qual_mask = spec_int >= thresh_sp

        if not np.any(qual_mask):
            top_fb = np.argsort(spec_int)[::-1][:min(60, len(eval_idxs))]
            qual_idxs = eval_idxs[top_fb]
            qual_amp = spec_int[top_fb] / max(_safe_float(np.max(spec_int)), 1e-9)
        else:
            qual_idxs = eval_idxs[qual_mask]
            qual_amp = spec_int[qual_mask] / max(_safe_float(np.max(spec_int)), 1e-9)

        if len(qual_idxs) > 360:
            top_k = np.argsort(qual_amp)[::-1][:360]
            qual_idxs = qual_idxs[top_k]
            qual_amp = qual_amp[top_k]

        top5 = np.argsort(spec_int)[::-1][:5]
        self._last_spectral_summary = {
            "n_zeros": len(gammas_sp),
            "active_lines": int(len(qual_idxs)),
            "mean_intensity": sp_mean,
            "peak_intensity": _safe_float(np.max(spec_int)),
            "top_primes": [(raw_primes_sp[eval_idxs[k]], _safe_float(spec_int[k])) for k in top5],
        }

        if not bool(getattr(self, "enable_3d_all", False)):
            p_sub = np.asarray(pts[qual_idxs], dtype=float)
            r0 = np.hypot(p_sub[:, 0], p_sub[:, 1])
            ok_r = np.isfinite(r0) & (r0 > 1e-6)
            if np.any(ok_r):
                p_sub, r0, a_sub = p_sub[ok_r], r0[ok_r], qual_amp[ok_r]
                ux, uy = p_sub[:, 0] / r0, p_sub[:, 1] / r0
                ray_len = 0.05 + 0.14 * a_sub
                xs_k = np.column_stack([p_sub[:, 0], p_sub[:, 0] + ux * ray_len, np.full(len(p_sub), np.nan)]).ravel()
                ys_k = np.column_stack([p_sub[:, 1], p_sub[:, 1] + uy * ray_len, np.full(len(p_sub), np.nan)]).ravel()
                sp_item = self.plot.plot(xs_k, ys_k, pen=pg.mkPen((216, 180, 254, 245), width=2.2), connect="finite")
                sp_item.setZValue(42)
            return

        yaw_sp = float(getattr(self, "globe_yaw", 0.48))
        pitch_sp = float(getattr(self, "globe_pitch", 0.34))
        cy_sp, sy_sp = math.cos(yaw_sp), math.sin(yaw_sp)
        cp_sp, sp_sp = math.cos(pitch_sp), math.sin(pitch_sp)

        def _emit_3d_arcs(radius_scale, z_layer, rgba_pen):
            s_steps = np.linspace(0.0, 1.0, 8)[None, :]
            d_ang = (0.16 + 0.34 * qual_amp)[:, None] * s_steps
            lift = 1.0 + 0.055 * qual_amp[:, None] * np.sin(np.pi * s_steps)

            if mode == "Zeta Longitude / Latitude Map" and self.data.get("lon_deg") is not None and self.data.get("lat_deg") is not None:
                lam0 = np.radians(np.asarray(self.data["lon_deg"][qual_idxs], dtype=float))[:, None]
                phi0 = np.radians(np.asarray(self.data["lat_deg"][qual_idxs], dtype=float))[:, None]
                lam_seq = lam0 + d_ang
                x0 = 0.98 * lift * np.cos(phi0) * np.sin(lam_seq)
                y0 = 0.49 * lift * np.sin(phi0) * np.ones_like(lam_seq)
                z0 = 0.49 * lift * np.cos(phi0) * np.cos(lam_seq)
                scale_xy = 1.0
            else:
                all_2d = np.asarray(self.data["views"][mode], dtype=float)
                base_2d = all_2d[qual_idxs]
                bx, by = base_2d[:, 0], base_2d[:, 1]
                br = np.hypot(bx, by)
                r_max_b = max(float(np.max(np.hypot(all_2d[:, 0], all_2d[:, 1]))), 1e-6)
                r_norm_b = np.clip(br / r_max_b, 0.0, 1.0)
                th0 = np.arctan2(by, bx)[:, None]

                if mode == "Riemann-Zeta Prime Circle" and self.data.get("R") is not None and self.data.get("phi") is not None:
                    R_v = np.asarray(self.data["R"], dtype=float)
                    r_cent = R_v - float(np.mean(R_v))
                    r_spn = max(float(np.max(np.abs(r_cent))), 1e-6)
                    u_rk = (qual_idxs.astype(float) + 0.5) / max(float(n_sp), 1.0)
                    y0_1d = np.clip((1.0 - 2.0 * u_rk) + 0.28 * (r_cent[qual_idxs] / r_spn), -0.98, 0.98)
                    ring_1d = np.sqrt(np.maximum(0.0, 1.0 - y0_1d * y0_1d)) * (0.86 + 0.04 * (r_cent[qual_idxs] / r_spn))
                    th0 = np.asarray(self.data["phi"][qual_idxs], dtype=float)[:, None]
                elif mode == "Mod-30 Wheel Circle":
                    y0_1d = np.clip(1.0 - 2.0 * r_norm_b, -1.0, 1.0)
                    ring_1d = np.sqrt(np.maximum(0.0, 1.0 - y0_1d * y0_1d))
                elif mode == "Sacks Quadratic Spiral":
                    y0_1d = np.clip(1.0 - 2.0 * (r_norm_b ** 1.15), -1.0, 1.0)
                    ring_1d = np.sqrt(np.maximum(0.0, 1.0 - y0_1d * y0_1d))
                else:
                    u_rk = (qual_idxs.astype(float) + 0.5) / max(float(n_sp), 1.0)
                    y0_1d = np.clip(1.0 - 2.0 * u_rk, -1.0, 1.0)
                    ring_1d = np.sqrt(np.maximum(0.0, 1.0 - y0_1d * y0_1d)) * (0.85 + 0.15 * r_norm_b)

                th_seq = th0 + d_ang
                x0 = (ring_1d[:, None] * lift) * np.cos(th_seq)
                y0 = (y0_1d[:, None] * lift) * np.ones_like(th_seq)
                z0 = (ring_1d[:, None] * lift) * np.sin(th_seq)
                scale_xy = 0.86 * radius_scale

            x1 = x0 * cy_sp + z0 * sy_sp
            z1 = -x0 * sy_sp + z0 * cy_sp
            y2 = y0 * cp_sp - z1 * sp_sp
            z2 = y0 * sp_sp + z1 * cp_sp
            persp = 4.2 / np.maximum(4.2 - z2, 1.0)
            xs_2d = x1 * persp * scale_xy
            ys_2d = y2 * persp * scale_xy

            front_arc = z2 >= 0.0
            xf = np.where(front_arc, xs_2d, np.nan)
            yf = np.where(front_arc, ys_2d, np.nan)
            keep_f = np.sum(np.isfinite(xf), axis=1) >= 2
            if np.any(keep_f):
                xs_kf = np.column_stack([xf[keep_f], np.full(int(np.sum(keep_f)), np.nan)]).ravel()
                ys_kf = np.column_stack([yf[keep_f], np.full(int(np.sum(keep_f)), np.nan)]).ravel()
                sp_f = self.plot.plot(xs_kf, ys_kf, pen=pg.mkPen(rgba_pen, width=2.2), connect="finite")
                sp_f.setZValue(z_layer)

            back_arc = z2 <= 0.05
            xb = np.where(back_arc, xs_2d, np.nan)
            yb = np.where(back_arc, ys_2d, np.nan)
            keep_b = np.sum(np.isfinite(xb), axis=1) >= 2
            if np.any(keep_b):
                back_pen = (rgba_pen[0], rgba_pen[1], rgba_pen[2], max(65, int(rgba_pen[3] * 0.42)))
                xs_kb = np.column_stack([xb[keep_b], np.full(int(np.sum(keep_b)), np.nan)]).ravel()
                ys_kb = np.column_stack([yb[keep_b], np.full(int(np.sum(keep_b)), np.nan)]).ravel()
                sp_b = self.plot.plot(xs_kb, ys_kb, pen=pg.mkPen(back_pen, width=1.4), connect="finite")
                sp_b.setZValue(max(1, z_layer - 25))

        _emit_3d_arcs(1.0, 42, (216, 180, 254, 240))
        if getattr(self, "chk_spiral", None) is not None and self.chk_spiral.isChecked() and mode != "Zeta Longitude / Latitude Map":
            _emit_3d_arcs(0.62, 43, (192, 132, 252, 210))

    def _draw_quantized_energy_jumps(self, pts, vis_mask=None, z_depth=None):
        """Quantized Energy Jumps (dE = h*nu): 1-to-1 primary constructive Bohr-Riemann jump dE * gamma_1 ≈ 2*pi*m across outer & inner sphere primes."""
        if self.data is None or pts is None or len(pts) < 2:
            return
        c_pts, c_ln, c_pidx = self._collect_outer_and_inner_front_nodes(pts, vis_mask=vis_mask, z_depth=z_depth, max_nodes=260)
        m = len(c_pts)
        if m < 2:
            return

        gamma_1 = float(ZETA_ZEROS[0]) if len(ZETA_ZEROS) > 0 else 14.1347251417
        iu, ju = np.triu_indices(m, k=1)
        de_pairs = np.abs(c_ln[iu] - c_ln[ju])
        d2d = np.hypot(c_pts[iu, 0] - c_pts[ju, 0], c_pts[iu, 1] - c_pts[ju, 1])

        cand = np.flatnonzero((c_pidx[iu] != c_pidx[ju]) & (de_pairs > 1e-4) & np.isfinite(d2d) & (d2d > 1e-5) & (d2d < 0.65))
        if cand.size == 0:
            return

        # Primary Riemann zero constructive jump: (dE * gamma_1) / (2*pi) ≈ integer m
        cycles = (de_pairs[cand] * gamma_1) / (2.0 * np.pi)
        err = np.abs(cycles - np.round(cycles))
        strict = cand[err < 0.045]
        strict_err = err[err < 0.045]
        if strict.size == 0:
            top_k = np.argsort(err)[:min(m // 2, cand.size)]
            strict, strict_err = cand[top_k], err[top_k]

        picked = self._select_top1_per_node_pairs(iu[strict], ju[strict], strict_err, m, max_edges=max(1, m // 2))
        if picked.size == 0:
            return

        sel = strict[picked]
        p1, p2 = c_pts[iu[sel]], c_pts[ju[sel]]
        mid = 0.5 * (p1 + p2)
        vec = p2 - p1
        ctrl = mid + np.column_stack([-vec[:, 1], vec[:, 0]]) * 0.14
        sx = np.empty(len(p1) * 4, dtype=float)
        sy = np.empty(len(p1) * 4, dtype=float)
        sx[0::4], sx[1::4], sx[2::4], sx[3::4] = p1[:, 0], ctrl[:, 0], ctrl[:, 0], p2[:, 0]
        sy[0::4], sy[1::4], sy[2::4], sy[3::4] = p1[:, 1], ctrl[:, 1], ctrl[:, 1], p2[:, 1]
        item = pg.PlotCurveItem(x=sx, y=sy, connect="pairs", pen=pg.mkPen((34, 197, 94, 230), width=1.7))
        item.setZValue(41)
        self.plot.addItem(item)

    def _compute_master_vis_mask(self, n_pts, labels_arr=None):
        mask = np.ones(n_pts, dtype=bool)
        if self.data is None or n_pts <= 0:
            return mask
        if labels_arr is None:
            labels_arr = np.asarray(self.data.get("labels", []), dtype=str)
        else:
            labels_arr = np.asarray(labels_arr, dtype=str)
        sel_cls = self.class_filter.currentText() if hasattr(self, "class_filter") else "All Primes & Bridges"
        if sel_cls not in ("All Prime Classes", "All Primes & Bridges"):
            cm = np.asarray(self._match_custom_prime_class(sel_cls), dtype=bool)
            if len(cm) >= n_pts:
                mask &= cm[:n_pts]
            elif len(cm) > 0:
                sub = np.zeros(n_pts, dtype=bool)
                sub[:len(cm)] = cm
                mask &= sub
            else:
                mask[:] = False
        elif hasattr(self, "chk_isolated") and not self.chk_isolated.isChecked():
            if len(labels_arr) >= n_pts:
                mask &= (labels_arr[:n_pts] != "Isolated Prime (k=1)")
        return mask

    def redraw(self):
        if getattr(self, '_in_redraw', False):
            return
        self._in_redraw = True
        try:
            if not getattr(self, 'data', None) or len(self.data.get('primes', [])) == 0:
                self.visible_indices = np.array([], dtype=int)
                self.vis_pts = None
                if getattr(self, 'enable_3d_all', False) or (getattr(self, 'chk_3d', None) is not None and self.chk_3d.isChecked()):
                    self.enable_3d_all = True
                    if not hasattr(self, 'globe_yaw'):
                        self.globe_yaw = 0.48
                    if not hasattr(self, 'globe_pitch'):
                        self.globe_pitch = 0.34
                    if hasattr(self, '_draw_3d_globe_wireframe'):
                        self._draw_3d_globe_wireframe()
                        if getattr(self, 'chk_spiral', None) is not None and self.chk_spiral.isChecked():
                            _cy, _sy = math.cos(self.globe_yaw), math.sin(self.globe_yaw)
                            _cp, _sp = math.cos(self.globe_pitch), math.sin(self.globe_pitch)
                            _r_in = 0.62
                            _pen_in = pg.mkPen((20, 184, 166, 95), width=1.0)
                            _u = np.linspace(0, 2 * np.pi, 160)
                            for _lat in np.linspace(-0.75 * np.pi / 2, 0.75 * np.pi / 2, 7):
                                _cl, _sl = math.cos(_lat), math.sin(_lat)
                                _x0 = _r_in * _cl * np.cos(_u)
                                _y0 = np.full_like(_u, _r_in * _sl)
                                _z0 = _r_in * _cl * np.sin(_u)
                                _x1 = _x0 * _cy + _z0 * _sy
                                _z1 = -_x0 * _sy + _z0 * _cy
                                _y2 = _y0 * _cp - _z1 * _sp
                                _z2 = _y0 * _sp + _z1 * _cp
                                _p = 4.2 / np.maximum(4.2 - _z2, 1.0)
                                self.plot.plot(_x1 * _p * 0.86, _y2 * _p * 0.86, pen=_pen_in)
                            _v = np.linspace(-np.pi / 2, np.pi / 2, 120)
                            for _lon in np.linspace(0, np.pi, 6, endpoint=False):
                                _clon, _slon = math.cos(_lon), math.sin(_lon)
                                _x0 = _r_in * np.cos(_v) * _clon
                                _y0 = _r_in * np.sin(_v)
                                _z0 = _r_in * np.cos(_v) * _slon
                                _x1 = _x0 * _cy + _z0 * _sy
                                _z1 = -_x0 * _sy + _z0 * _cy
                                _y2 = _y0 * _cp - _z1 * _sp
                                _z2 = _y0 * _sp + _z1 * _cp
                                _p = 4.2 / np.maximum(4.2 - _z2, 1.0)
                                self.plot.plot(_x1 * _p * 0.86, _y2 * _p * 0.86, pen=_pen_in)
                elif getattr(self, 'chk_rings', None) and self.chk_rings.isChecked():
                    _th = np.linspace(0, 2 * np.pi, 240)
                    for _rad, _col in ((0.55, '#1e293b'), (1.0, '#334155')):
                        self.plot.plot(_rad * np.cos(_th), _rad * np.sin(_th), pen=pg.mkPen(_col, width=1, style=QtCore.Qt.DashLine))
                return
            try:
                self.plot.clear()
                self.plot.addItem(self.tooltip)
                self.tooltip.hide()

                mode = self.view_combo.currentText()
                pts = self.data["views"][mode]
                z_depth = None
                if mode == "Zeta Longitude / Latitude Map" and not getattr(self, "enable_3d_all", False) and len(pts) > 0:
                    lon_d = self.data.get("lon_deg")
                    lat_d = self.data.get("lat_deg")
                    if lon_d is not None and lat_d is not None and len(lon_d) == len(pts):
                        pts = self._mollweide_project(lon_d, lat_d)
                    if self.chk_heat.isChecked() and not getattr(self, '_orbit_dragging', False):
                        active_theme = self.theme_combo.currentText() if hasattr(self, "theme_combo") else "Solar-Ember Gold (Classic)"
                        _hm_pts = pts
                        try:
                            _hm_n = min(len(pts), len(labels))
                            _hm_mask = np.ones(_hm_n, dtype=bool)
                            if bool(getattr(self, "enable_3d_all", False)) and getattr(self, "_last_3d_front_mask", None) is not None and len(self._last_3d_front_mask) >= _hm_n:
                                _hm_mask &= np.asarray(self._last_3d_front_mask[:_hm_n], dtype=bool)
                            _hm_cls = self.class_filter.currentText() if hasattr(self, "class_filter") else "All Primes & Bridges"
                            if _hm_cls not in ("All Prime Classes", "All Primes & Bridges"):
                                _cm = np.asarray(self._match_custom_prime_class(_hm_cls), dtype=bool)
                                if len(_cm) >= _hm_n:
                                    _hm_mask &= _cm[:_hm_n]
                            elif hasattr(self, "chk_isolated") and not self.chk_isolated.isChecked():
                                _hm_mask &= (np.asarray(labels[:_hm_n], dtype=str) != "Isolated Prime (k=1)")
                            _hm_pts = pts[:_hm_n][_hm_mask]
                        except Exception:
                            _hm_pts = pts
                        ember_img = build_solar_ember_image(self._get_ember_cluster_pts(_hm_pts, None), bounds=(-1.05, 1.05, -0.55, 0.55), theme_name=active_theme)
                        ember_img.setOpacity(0.75)
                        ember_img.setZValue(-4)
                        self.plot.addItem(ember_img)
                    self._draw_mollweide_graticule()
                    if len(pts) >= 2:
                        step_z = max(1, len(pts) // 2500)
                        z_pts = pts[::step_z]
                        dx_z = np.abs(np.diff(z_pts[:, 0]))
                        zx = z_pts[:, 0].copy()
                        zy = z_pts[:, 1].copy()
                        wrap_idx = np.where(dx_z > 0.85)[0]
                        if len(wrap_idx) > 0:
                            zx = np.insert(zx, wrap_idx + 1, np.nan)
                            zy = np.insert(zy, wrap_idx + 1, np.nan)
                        z_line = self.plot.plot(zx, zy, pen=pg.mkPen((56, 232, 255, 185), width=1.35), connect="finite")
                        z_line.setZValue(15)
                elif getattr(self, "enable_3d_all", False) and len(pts) > 0:
                    if not hasattr(self, "globe_yaw"):
                        self.globe_yaw = 0.48
                    if not hasattr(self, "globe_pitch"):
                        self.globe_pitch = 0.34
                    pts_2d_orig = pts.copy()
                    pts, z_depth = self._apply_3d_transform(pts, mode)
                    if self.chk_heat.isChecked() and not getattr(self, '_orbit_dragging', False) and not (hasattr(self, 'sweep_timer') and self.sweep_timer.isActive()):
                        # Merge the glowing golden Solar-Ember heatmap core inside the 3D sphere
                        active_theme = self.theme_combo.currentText() if hasattr(self, "theme_combo") else "Bioluminescent Plasma (Cyan / Magenta)"
                        ember_pts_3d = self._get_ember_cluster_pts(pts, z_depth)
                        ember_img = build_solar_ember_image(ember_pts_3d, bounds=(-1.02, 1.02, -1.02, 1.02), theme_name=active_theme); ember_img.setOpacity(0.68)
                        ember_img.setZValue(-4)
                        self.plot.addItem(ember_img)
                        pass  # Ambient full-sphere corona disabled so heatmap stays strictly prime-specific
                    if mode == "Zeta Longitude / Latitude Map":
                        self._draw_3d_zeta_ellipsoid()
                    elif hasattr(self, "_draw_3d_globe_wireframe"):
                        self._draw_3d_globe_wireframe()
                    if mode == "Zeta Longitude / Latitude Map" and len(pts) >= 2:
                        step_z = max(1, len(pts) // 2500)
                        z_pts = pts[::step_z]
                        zx = z_pts[:, 0].copy()
                        zy = z_pts[:, 1].copy()
                        if z_depth is not None and len(z_depth) == len(pts):
                            zd_sub = z_depth[::step_z]
                            back_mask = zd_sub < -0.05
                            zx[back_mask] = np.nan
                            zy[back_mask] = np.nan
                        jump_dist = np.hypot(np.diff(zx), np.diff(zy))
                        jump_idx = np.where(jump_dist > 0.35)[0]
                        if len(jump_idx) > 0:
                            zx = np.insert(zx, jump_idx + 1, np.nan)
                            zy = np.insert(zy, jump_idx + 1, np.nan)
                        z_line3d = self.plot.plot(zx, zy, pen=pg.mkPen((56, 232, 255, 205), width=1.5), connect="finite")
                        z_line3d.setZValue(15)
                    if self.chk_spiral.isChecked() and mode != "Zeta Longitude / Latitude Map" and "Inner Core Spiral" in self.data.get("views", {}):
                        # Lift Inner Core Spiral onto a 3D rotating inner spherical core (r = 0.62) inside the outer sphere
                        sp_raw = self.data["views"]["Inner Core Spiral"]
                        if len(sp_raw) > 0:
                            sp_3d, sp_z = self._apply_3d_transform(sp_raw, "Riemann-Zeta Prime Circle")
                            sp_3d_core = sp_3d * 0.62
                            self._last_sp_3d_core = sp_3d_core.copy()
                            self._last_sp_3d_z = sp_z.copy() if sp_z is not None else None
                            cy_s, sy_s = math.cos(self.globe_yaw), math.sin(self.globe_yaw)
                            cp_s, sp_s = math.cos(self.globe_pitch), math.sin(self.globe_pitch)
                            # 3D Golden Sacks Spiral Filament wrapped around the inner core
                            t_g3 = np.linspace(1.0, max(_safe_float(len(sp_raw)), 2.0), min(max(len(sp_raw) * 2, 400), 2400))
                            u_g3 = t_g3 / max(_safe_float(len(sp_raw)), 1.0)
                            th_g3 = 2.0 * np.pi * np.sqrt(t_g3)
                            cos_p3 = np.clip(1.0 - 2.0 * u_g3, -1.0, 1.0)
                            sin_p3 = np.sqrt(np.maximum(0.0, 1.0 - cos_p3 ** 2))
                            gx0 = 0.62 * sin_p3 * np.cos(th_g3)
                            gy0 = 0.62 * cos_p3
                            gz0 = 0.62 * sin_p3 * np.sin(th_g3)
                            gx1 = gx0 * cy_s + gz0 * sy_s
                            gz1 = -gx0 * sy_s + gz0 * cy_s
                            gy2 = gy0 * cp_s - gz1 * sp_s
                            gz2 = gy0 * sp_s + gz1 * cp_s
                            g_persp = 4.2 / np.maximum(4.2 - gz2, 1.0)
                            self.plot.plot(
                                gx1 * g_persp * 0.86,
                                gy2 * g_persp * 0.86,
                                pen=pg.mkPen(SPHERE_THEMES.get(self.theme_combo.currentText() if hasattr(self, "theme_combo") else "Bioluminescent Plasma (Cyan / Magenta)", SPHERE_THEMES["Bioluminescent Plasma (Cyan / Magenta)"])["spiral_rgba"], width=1.5)
                            )
                            # Depth-culled front hemisphere Inner Core Spiral prime dots
                            lbl_arr_in = np.asarray(self.data["labels"], dtype=str)
                            sp_keep = self._compute_master_vis_mask(len(lbl_arr_in), lbl_arr_in)
                            _cls_in = self.class_filter.currentText() if hasattr(self, "class_filter") else "All Primes & Bridges"
                            if _cls_in not in ("All Prime Classes", "All Primes & Bridges"):
                                sp_keep &= self._match_custom_prime_class(_cls_in)
                            elif hasattr(self, "chk_isolated") and not self.chk_isolated.isChecked():
                                sp_keep &= (lbl_arr_in != "Isolated Prime (k=1)")
                            if sp_z is not None:
                                sp_keep &= (sp_z >= -0.10)
                            sp_3d_core = sp_3d_core[sp_keep]
                            sp_cols = [CLASS_STYLES[l][0] for l in lbl_arr_in[sp_keep]]
                            if len(sp_3d_core) > 0:
                                sp_core_scatter = pg.ScatterPlotItem(pxMode=True, 
                                    pos=sp_3d_core,
                                    size=4.2,
                                    brush=[pg.mkBrush(c) for c in sp_cols],
                                    pen=None,
                                )
                                sp_core_scatter.setZValue(4)
                                self.plot.addItem(sp_core_scatter)
                labels = np.array(self.data["labels"])
                p_to_idx = self.data["p_to_idx"]

                if self.chk_heat.isChecked() and len(pts) > 0 and not getattr(self, '_orbit_dragging', False) and not (hasattr(self, 'sweep_timer') and self.sweep_timer.isActive()) and not getattr(self, "enable_3d_all", False):
                    bounds = (-1.25, 1.25, -1.25, 1.25) if mode == "Zeta Longitude / Latitude Map" else (-1.15, 1.15, -1.15, 1.15)
                    self.plot.addItem(build_solar_ember_image(self._get_ember_cluster_pts(pts, None), bounds=bounds, theme_name=(self.theme_combo.currentText() if hasattr(self, "theme_combo") else "Bioluminescent Plasma (Cyan / Magenta)")))

                if getattr(self, "chk_rings", None) and self.chk_rings.isChecked() and mode == "Riemann-Zeta Prime Circle":
                    theta = np.linspace(0, 2 * np.pi, 240)
                    if getattr(self, "enable_3d_all", False) or mode == "Zeta Longitude / Latitude Map":
                        cy_r, sy_r = math.cos(getattr(self, "globe_yaw", 0.0)), math.sin(getattr(self, "globe_yaw", 0.0))
                        cp_r, sp_r = math.cos(getattr(self, "globe_pitch", 0.0)), math.sin(getattr(self, "globe_pitch", 0.0))
                        outer_item = self.plot.plot(0.92 * np.cos(theta), 0.92 * np.sin(theta), pen=pg.mkPen((56, 189, 248, 165), width=1.5))
                        outer_item.setZValue(6)
                        for ring_type in ("equator", "meridian_x", "meridian_z"):
                            if ring_type == "equator":
                                rx0, ry0, rz0 = np.cos(theta), np.zeros_like(theta), np.sin(theta)
                            elif ring_type == "meridian_x":
                                rx0, ry0, rz0 = np.cos(theta), np.sin(theta), np.zeros_like(theta)
                            else:
                                rx0, ry0, rz0 = np.zeros_like(theta), np.sin(theta), np.cos(theta)
                            rx1 = rx0 * cy_r + rz0 * sy_r
                            rz1 = -rx0 * sy_r + rz0 * cy_r
                            ry2 = ry0 * cp_r - rz1 * sp_r
                            rz2 = ry0 * sp_r + rz1 * cp_r
                            persp_r = 4.2 / np.maximum(4.2 - rz2, 1.0)
                            px_r = np.where(rz2 >= -0.05, rx1 * persp_r * 0.86, np.nan)
                            py_r = np.where(rz2 >= -0.05, ry2 * persp_r * 0.86, np.nan)
                            r_item = self.plot.plot(px_r, py_r, pen=pg.mkPen((56, 189, 248, 130), width=1.25, style=QtCore.Qt.DashLine), connect="finite")
                            r_item.setZValue(6)
                    else:
                        for rad, col in ((0.25, (56, 189, 248, 70)), (0.55, (56, 189, 248, 105)), (0.80, (56, 189, 248, 85)), (1.0, (56, 189, 248, 165))):
                            st = QtCore.Qt.SolidLine if rad == 1.0 else QtCore.Qt.DashLine
                            c_item = self.plot.plot(rad * np.cos(theta), rad * np.sin(theta), pen=pg.mkPen(col, width=1.3, style=st))
                            c_item.setZValue(6)
                        self.plot.plot([-1.0, 1.0], [0.0, 0.0], pen=pg.mkPen((56, 189, 248, 60), width=1.0, style=QtCore.Qt.DashLine)).setZValue(6)
                        self.plot.plot([0.0, 0.0], [-1.0, 1.0], pen=pg.mkPen((56, 189, 248, 60), width=1.0, style=QtCore.Qt.DashLine)).setZValue(6)
                        if mode == "Mod-30 Wheel Circle":
                            for r30 in (1, 7, 11, 13, 17, 19, 23, 29):
                                ang30 = (2.0 * math.pi * r30) / 30.0
                                self.plot.plot([0.0, math.cos(ang30)], [0.0, math.sin(ang30)], pen=pg.mkPen((56, 189, 248, 120), width=1.2)).setZValue(6)

                if self.chk_spiral.isChecked() and mode != "Zeta Longitude / Latitude Map" and len(pts) > 0:
                    n_pts = len(pts)
                    t_guide = np.linspace(1.0, max(_safe_float(n_pts), 2.0), min(max(n_pts * 2, 500), 4000))
                    r_g = 0.52 * np.sqrt(t_guide / max(_safe_float(n_pts), 1.0))
                    th_g = 2.0 * np.pi * np.sqrt(t_guide)
                    sp_pts = self.data["views"].get("Inner Core Spiral")
                    if getattr(self, "enable_3d_all", False) or mode == "Zeta Longitude / Latitude Map":
                        cy_s, sy_s = math.cos(getattr(self, "globe_yaw", 0.0)), math.sin(getattr(self, "globe_yaw", 0.0))
                        cp_s, sp_s = math.cos(getattr(self, "globe_pitch", 0.0)), math.sin(getattr(self, "globe_pitch", 0.0))
                        # Project Archimedean Sacks spiral guide onto 3D inner core sphere (radius 0.58)
                        u_g = t_guide / max(_safe_float(n_pts), 1.0)
                        gy0 = 1.0 - 2.0 * u_g
                        gr_ring = np.sqrt(np.maximum(0.0, 1.0 - gy0 * gy0))
                        gx0 = gr_ring * np.cos(th_g)
                        gz0 = gr_ring * np.sin(th_g)
                        gx1 = gx0 * cy_s + gz0 * sy_s
                        gz1 = -gx0 * sy_s + gz0 * cy_s
                        gy2 = gy0 * cp_s - gz1 * sp_s
                        gz2 = gy0 * sp_s + gz1 * cp_s
                        gp_persp = 4.2 / np.maximum(4.2 - gz2, 1.0)
                        gx_2d = np.where(gz2 >= -0.05, gx1 * gp_persp * 0.58, np.nan)
                        gy_2d = np.where(gz2 >= -0.05, gy2 * gp_persp * 0.58, np.nan)
                        g_curve = self.plot.plot(gx_2d, gy_2d, pen=pg.mkPen((245, 158, 11, 145), width=1.25), connect="finite")
                        g_curve.setZValue(8)
                        if sp_pts is not None and len(sp_pts) == n_pts:
                            u_p = (np.arange(n_pts, dtype=float) + 0.5) / max(n_pts, 1)
                            py0 = 1.0 - 2.0 * u_p
                            pr_ring = np.sqrt(np.maximum(0.0, 1.0 - py0 * py0))
                            th_p = np.arctan2(sp_pts[:, 1], sp_pts[:, 0])
                            px0 = pr_ring * np.cos(th_p)
                            pz0 = pr_ring * np.sin(th_p)
                            px1 = px0 * cy_s + pz0 * sy_s
                            pz1 = -px0 * sy_s + pz0 * cy_s
                            py2 = py0 * cp_s - pz1 * sp_s
                            pz2 = py0 * sp_s + pz1 * cp_s
                            pp_persp = 4.2 / np.maximum(4.2 - pz2, 1.0)
                            front_sp = pz2 >= -0.05
                            front_sp &= self._compute_master_vis_mask(len(front_sp), labels if "labels" in locals() else None)
                            _cls_in2 = self.class_filter.currentText() if hasattr(self, "class_filter") else "All Primes & Bridges"
                            if _cls_in2 not in ("All Prime Classes", "All Primes & Bridges"):
                                front_sp &= self._match_custom_prime_class(_cls_in2)
                            elif hasattr(self, "chk_isolated") and not self.chk_isolated.isChecked():
                                front_sp &= (labels != "Isolated Prime (k=1)")
                            sp_proj = np.column_stack([px1[front_sp] * pp_persp[front_sp] * 0.58, py2[front_sp] * pp_persp[front_sp] * 0.58])
                            sp_colors = [CLASS_STYLES[labels[i]][0] for i in np.flatnonzero(front_sp)]
                            sp_scatter = pg.ScatterPlotItem(pos=sp_proj, size=5.4, brush=[pg.mkBrush(c) for c in sp_colors], pen=pg.mkPen("#7dd3fc", width=1.05), pxMode=True)
                    else:
                        self.plot.plot(r_g * np.cos(th_g), r_g * np.sin(th_g), pen=pg.mkPen((245, 158, 11, 130), width=1.2))
                        sp_2d_keep = self._compute_master_vis_mask(len(labels), labels)
                        _cls_in3 = self.class_filter.currentText() if hasattr(self, "class_filter") else "All Primes & Bridges"
                        if _cls_in3 not in ("All Prime Classes", "All Primes & Bridges"):
                            sp_2d_keep &= self._match_custom_prime_class(_cls_in3)
                        elif hasattr(self, "chk_isolated") and not self.chk_isolated.isChecked():
                            sp_2d_keep &= (labels != "Isolated Prime (k=1)")
                        sp_colors = [CLASS_STYLES[l][0] for l in labels[sp_2d_keep]]
                        sp_scatter = pg.ScatterPlotItem(pos=sp_pts[sp_2d_keep], size=5.4, brush=[pg.mkBrush(c) for c in sp_colors], pen=pg.mkPen("#7dd3fc", width=1.05), pxMode=True)
                    sp_scatter.setZValue(5)
                    self.plot.addItem(sp_scatter)
                    _iso_sp = (labels[front_sp] == "Isolated Prime (k=1)")
                    if np.any(_iso_sp):
                        sp_iso_inner = pg.ScatterPlotItem(pos=sp_proj[_iso_sp], size=2.6, brush=pg.mkBrush("#050811"), pen=None, pxMode=True)
                        self.plot.addItem(sp_iso_inner)

                if self.chk_edges.isChecked():
                    for lbl, rgba in EDGE_COLORS.items():
                        pairs = self.data["edges_by_type"].get(lbl, [])
                        if not pairs:
                            continue
                        lift = 0.22 if "2p+-1" in lbl else 0.12
                        _max_e = 350 if getattr(self, '_orbit_dragging', False) else 1200
                        _pairs_use = pairs[:_max_e] if len(pairs) > _max_e else pairs
                        _steps_use = 2 if getattr(self, '_orbit_dragging', False) else 6
                        seg_pts = build_curved_pairs(_pairs_use, pts, p_to_idx, lift=lift, steps=_steps_use)
                        width = 1.6 if "2p+-1" in lbl else 1.0
                        edge_item = pg.PlotCurveItem(seg_pts[:, 0], seg_pts[:, 1], connect="pairs", pen=pg.mkPen(rgba, width=width))
                        edge_item.setZValue(8)
                        self.plot.addItem(edge_item)

                vis_mask = self._compute_master_vis_mask(len(pts), labels if "labels" in locals() else None)
                vis_mask &= self._compute_master_vis_mask(len(vis_mask), labels if "labels" in locals() else None)
                p_frac = getattr(self, "prefix_frac", 1.0)
                if p_frac < 0.999:
                    cutoff = max(1, int(len(pts) * p_frac))
                    vis_mask[cutoff:] = False

                labels = np.asarray(labels, dtype=str)
                if len(labels) != len(vis_mask):
                    n_min_m = min(len(labels), len(vis_mask))
                    vis_mask = np.asarray(vis_mask[:n_min_m], dtype=bool)
                    vis_mask &= self._compute_master_vis_mask(len(vis_mask), labels if "labels" in locals() else None)
                    labels = labels[:n_min_m]
                sel_cls = self.class_filter.currentText() if hasattr(self, "class_filter") else "All Prime Classes"
                if sel_cls not in ("All Prime Classes", "All Primes & Bridges"):
                    cls_m = np.asarray(self._match_custom_prime_class(sel_cls), dtype=bool)
                    if len(cls_m) == len(vis_mask):
                        vis_mask &= cls_m
                elif hasattr(self, "chk_isolated") and not self.chk_isolated.isChecked():
                    iso_m = np.asarray(labels != "Isolated Prime (k=1)", dtype=bool)
                    if len(iso_m) == len(vis_mask):
                        vis_mask &= iso_m

                self._last_drawn_pts = np.asarray(pts, dtype=float)
                self.visible_indices = np.where(vis_mask)[0]
                if len(self.visible_indices) > 0:
                    if self.chk_spiral.isChecked() and getattr(self, "enable_3d_all", False) and getattr(self, "_last_sp_3d_core", None) is not None and len(self._last_sp_3d_core) == len(pts):
                        base_vis = self.visible_indices
                        if getattr(self, "_last_sp_3d_z", None) is not None:
                            sp_vis = base_vis[self._last_sp_3d_z[base_vis] >= -0.10]
                        else:
                            sp_vis = base_vis
                        if len(sp_vis) > 0:
                            self.vis_pts = np.vstack([pts[base_vis], self._last_sp_3d_core[sp_vis]])
                            self.visible_indices = np.concatenate([base_vis, sp_vis])
                        else:
                            self.vis_pts = pts[base_vis]
                    elif self.chk_spiral.isChecked() and mode in ("Riemann-Zeta Prime Circle", "Mod-30 Wheel Circle") and not getattr(self, "enable_3d_all", False):
                        sp_pts = self.data["views"]["Inner Core Spiral"][self.visible_indices]
                        self.vis_pts = np.vstack([pts[self.visible_indices], sp_pts])
                        self.visible_indices = np.concatenate([self.visible_indices, self.visible_indices])
                    else:
                        self.vis_pts = pts[self.visible_indices]
                else:
                    self.vis_pts = None

                self._last_vis_mask = vis_mask
                self._last_pts_2d = pts
                self._last_vis_mask = vis_mask
                # Quantized Energy Jumps (dE = hv) overlay
                _qj_chk = getattr(self, "chk_quantum_jumps", None) or getattr(self, "chk_jumps", None)
                if _qj_chk is not None and _qj_chk.isChecked():
                    try:
                        self._draw_quantized_energy_jumps(pts, vis_mask=(vis_mask if "vis_mask" in locals() else None), z_depth=(z_depth if "z_depth" in locals() else None))
                    except Exception as _qj_err:
                        print(f"[QuantumJumps] Draw notice: {_qj_err}")

                # Absorption Lines (Dark Spectral Gaps) overlay
                if getattr(self, "chk_absorption_lines", None) is not None and self.chk_absorption_lines.isChecked():
                    try:
                        self._draw_absorption_lines(pts, vis_mask=(vis_mask if "vis_mask" in locals() else None), z_depth=(z_depth if "z_depth" in locals() else None))
                    except Exception as _ab_err:
                        print(f"[AbsorptionLines] Draw notice: {_ab_err}")

                # Discrete Spectral Lines overlay
                _sp_chk = getattr(self, "chk_discrete_spectral_lines", None) or getattr(self, "chk_spectral", None)
                if _sp_chk is not None and _sp_chk.isChecked():
                    try:
                        self._draw_discrete_spectral_lines(pts, (vis_mask if "vis_mask" in locals() else None), mode)
                    except Exception as _sp_err:
                        print(f"[DiscreteSpectral] Draw notice: {_sp_err}")

                n_draw = min(len(pts), len(labels), len(vis_mask))
                pts = pts[:n_draw]
                labels = np.asarray(labels[:n_draw], dtype=str)
                vis_mask = np.asarray(np.asarray(vis_mask[:n_draw], dtype=bool), dtype=bool)
                vis_mask &= self._compute_master_vis_mask(len(vis_mask), labels if "labels" in locals() else None)
                for cls_name, (hex_col, sz) in CLASS_STYLES.items():
                    pass
                    if sel_cls in ("All Prime Classes", "All Primes & Bridges") and not self.chk_isolated.isChecked() and cls_name == "Isolated Prime (k=1)":
                        continue
                    m = vis_mask & (labels == cls_name)
                    if np.any(m):
                        dot_pen=pg.mkPen("#7dd3fc", width=1.35) if cls_name == "Isolated Prime (k=1)" else pg.mkPen((6, 10, 20, 210), width=0.9)
                        dot_alpha = 245 if (cls_name == "Isolated Prime (k=1)" and sel_cls == "Isolated Prime") else (165 if cls_name == "Isolated Prime (k=1)" else 245)
                        qc_dot = QtGui.QColor(hex_col)
                        qc_dot.setAlpha(dot_alpha)
                        sc = pg.ScatterPlotItem(pos=pts[m], size=sz, brush=pg.mkBrush(qc_dot), pen=dot_pen, pxMode=True)
                        sc.setZValue(22 if cls_name == "Isolated Prime (k=1)" else 26)
                        self.plot.addItem(sc)
                        if cls_name == "Isolated Prime (k=1)":
                            sc_inner = pg.ScatterPlotItem(
                                pos=pts[m],
                                size=max(3.0, max(float(sz), 6.4) * 0.46),
                                brush=pg.mkBrush("#050811"),
                                pen=None,
                                pxMode=True,
                            )
                            self.plot.addItem(sc_inner)

                if getattr(self, "prp_beacons", None):
                    b_idx = [p_to_idx[m] for m in self.prp_beacons if m in p_to_idx]
                    if b_idx:
                        outer_halo = pg.ScatterPlotItem(pos=pts[b_idx], size=34, brush=pg.mkBrush(0, 0, 0, 95), pen=pg.mkPen("#000000", width=3.0), pxMode=True)
                        outer_halo.setZValue(60)
                        self.plot.addItem(outer_halo)
                        mid_ring = pg.ScatterPlotItem(pos=pts[b_idx], size=20, brush=pg.mkBrush(250, 204, 21, 130), pen=pg.mkPen("#facc15", width=2.0), pxMode=True)
                        mid_ring.setZValue(61)
                        self.plot.addItem(mid_ring)
                        core = pg.ScatterPlotItem(pos=pts[b_idx], size=10, brush=pg.mkBrush("#ffffff"), pen=pg.mkPen("#06b6d4", width=2.0), pxMode=True)
                        core.setZValue(62)
                        self.plot.addItem(core)
                if False:
                    b_idx = [p_to_idx[m] for m in self.prp_beacons if m in p_to_idx]
                    if b_idx:
                        halo = pg.ScatterPlotItem(pos=pts[b_idx], size=26, brush=pg.mkBrush(34, 211, 238, 80), pen=pg.mkPen("#22d3ee", width=2.0), pxMode=True)
                        halo.setZValue(58)
                        self.plot.addItem(halo)
                        core = pg.ScatterPlotItem(pos=pts[b_idx], size=11, brush=pg.mkBrush("#ecfeff"), pen=pg.mkPen("#06b6d4", width=2.0), pxMode=True)
                        core.setZValue(59)
                        self.plot.addItem(core)

                self._hunt_rim_item = None
                self._hunt_curve_item = None
                self._hunt_halo_item = None
                self._hunt_core_item = None
                if self.pattern_members:
                    self._update_hunt_overlay_fast()

                if self.pinned_idx is not None:
                    p = self.data["primes"][self.pinned_idx]
                    c_idx = [p_to_idx[m] for m in self.data["comp_map"][p]]
                    hl = pg.ScatterPlotItem(pos=pts[c_idx], size=16, brush=pg.mkBrush("#ffffff"), pen=pg.mkPen("#f43f5e", width=2.5), pxMode=True)
                    hl.setZValue(50)
                    self.plot.addItem(hl)

                if hasattr(self, "class_filter") and getattr(self, "data", None) is not None:
                    _cf_sel = self.class_filter.currentText()
                    if _cf_sel not in ("All Prime Classes", "All Primes & Bridges"):
                        _cf_mask = self._match_custom_prime_class(_cf_sel) & vis_mask
                        if len(pts) == len(_cf_mask) and np.any(_cf_mask):
                            _cf_black_rings = pg.ScatterPlotItem(pxMode=True, 
                                pos=pts[_cf_mask],
                                size=9.5,
                                brush=pg.mkBrush(0, 0, 0, 0),
                                pen=pg.mkPen((0, 0, 0, 240), width=1.6),
                            )
                            _cf_black_rings.setZValue(46)
                            self.plot.addItem(_cf_black_rings)

                if hasattr(self, "class_filter") and getattr(self, "data", None) is not None:
                    _cf_sel = self.class_filter.currentText()
                    if _cf_sel not in ("All Prime Classes", "All Primes & Bridges"):
                        _cf_mask = self._match_custom_prime_class(_cf_sel) & vis_mask
                        if len(pts) == len(_cf_mask) and np.any(_cf_mask):
                            _cf_black_rings = pg.ScatterPlotItem(pxMode=True, 
                                pos=pts[_cf_mask],
                                size=9.5,
                                brush=pg.mkBrush(0, 0, 0, 0),
                                pen=pg.mkPen((0, 0, 0, 240), width=1.6),
                            )
                            _cf_black_rings.setZValue(46)
                            self.plot.addItem(_cf_black_rings)
            except Exception:
                traceback.print_exc()
        finally:
            self._in_redraw = False
    def _toggle_music(self):
        self.audio_enabled = not getattr(self, "audio_enabled", False)
        if hasattr(self, "btn_music"): self.btn_music.setText("Music: ON" if self.audio_enabled else "Music: Off")
        if hasattr(self, "btn_sb_music"): self.btn_sb_music.setText("Music: ON" if self.audio_enabled else "Music: Off")
        if self.audio_enabled and self.data:
            idx = self.pinned_idx if self.pinned_idx is not None else 0
            p = self.data["primes"][idx]
            _, n_info = describe_musical_cluster(self.data["comp_map"][p], self.data["phi"], self.data["p_to_idx"])
            play_prime_notes_async(n_info)

    def _update_selected_hue_stats(self, idx):
        if not self.data or idx is None or idx >= len(self.data["primes"]):
            return
        p = self.data["primes"][idx]
        lbl = self.data["labels"][idx]
        hex_col = CLASS_STYLES.get(lbl, ("#38bdf8", 6))[0]
        qc = QtGui.QColor(hex_col)
        h_deg = qc.hsvHue()
        phi_deg = math.degrees(_safe_float(self.data["phi"][idx])) % 360.0
        r30 = p % 30
        spin = "+1/2 (4k+1)" if p % 4 == 1 else "-1/2 (4k+3)"
        _, n_info = describe_musical_cluster([p], self.data["phi"], self.data["p_to_idx"])
        note_str = f"{n_info[0][1]} ({n_info[0][2]:.1f} Hz)" if n_info else "N/A"
        ent30 = self.data.get("mod30_entropy", 0.0)
        cheb = self.data.get("chebyshev_bias", 0)
        self.stats_box.setText(
            f"SELECTED PRIME HUE & SYMMETRY:\n"
            f"Hue: {hex_col} ({h_deg} deg) | {lbl}\n"
            f"Mod-30 Residue: {r30} | Spin: {spin}\n"
            f"Zeta Phase phi: {phi_deg:.2f} deg | Note: {note_str}\n"
            f"Global Mod-30 Entropy: {ent30:.3f}/3.000 | Bias: {cheb:+d}"
        )
    def _on_hunt_slider_scrubbed(self, val):
        cnt = self.pattern_list.count()
        if cnt == 0 or val < 0 or val >= cnt:
            return
        if self.pattern_list.currentRow() != val:
            self.pattern_list.setCurrentRow(val)
            item = self.pattern_list.item(val)
            if item is not None:
                self.pattern_list.scrollToItem(item)
                self._on_pattern_selected(item)
        if hasattr(self, "lbl_hunt_prog"):
            self.lbl_hunt_prog.setText(f"Hunt Sweep: {val + 1} / {cnt}")
        if hasattr(self, "hunt_user_scrub"): self.hunt_user_scrub.blockSignals(True); self.hunt_user_scrub.setRange(0, max(0, cnt - 1)); self.hunt_user_scrub.setValue(val); self.hunt_user_scrub.blockSignals(False); self.lbl_hunt_user.setText(f"Sweep Hunt Scrub: {val + 1} / {cnt}")

    def _legacy_toggle_hs(self):
        if self.hunt_sweep_timer.isActive():
            self.hunt_sweep_timer.stop()
            stop_prime_audio_immediately()
            self.btn_hunt_sweep.setText("Sweep Hunt")
            self.status_lbl.setText("Hunt Sweep stopped.")
        else:
            if self.pattern_list.count() == 0:
                self._reload_with_db_and_baseline()
            if self.pattern_list.count() == 0:
                return
            self.btn_hunt_sweep.setText("Stop Hunt")
            self._step_hunt_sweep()
            self.hunt_sweep_timer.start(1000)

    def _legacy_step_hs(self):
        cnt = self.pattern_list.count()
        if cnt == 0 or not getattr(self, "filtered_patterns", None):
            self.hunt_sweep_timer.stop()
            stop_prime_audio_immediately()
            self.btn_hunt_sweep.setText("Sweep Hunt")
            return
        cur = self.pattern_list.currentRow()
        nxt = 0 if (cur < 0 or cur + 1 >= cnt) else cur + 1
        self.pattern_list.setCurrentRow(nxt)
        item = self.pattern_list.item(nxt)
        if item is not None:
            self.pattern_list.scrollToItem(item)
            self._on_pattern_selected(item)
        self.status_lbl.setText(f"Sweep Hunt [{nxt + 1}/{cnt}]: {self.filtered_patterns[nxt]['type']}")
    def _clear_saved_vault(self):
        clear_prime_db()
        self.files = []
        self.status_lbl.setText("Saved Prime Vault cleared.")
        self._reload_with_db_and_baseline()

    def _reload_with_db_and_baseline(self):
        if getattr(self, "_reload_worker", None) is not None and self._reload_worker.isRunning():
            self.status_lbl.setText("File upload/reload already running in background — UI active...")
            return
        self.status_lbl.setText("Uploading & indexing prime files in background — all features active...")
        # Run heavy file parsing in background worker while keeping existing self.data live until swap
        files_snap = list(getattr(self, "files", []))
        def _bg_parse(f_list):
            if "build_prime_dataset" in globals():
                return build_prime_dataset(f_list)
            return None

        def _on_reload_done(new_data, _msg):
            if isinstance(new_data, dict) and new_data.get("primes"):
                self.data = new_data
                self.redraw()
                self.status_lbl.setText(f"Upload complete: {len(new_data['primes']):,} primes indexed.")
            else:
                self._reload_with_db_and_baseline_sync()

        rw = FileLoadWorker(_bg_parse, files_snap, parent=self)
        rw.finished_sig.connect(_on_reload_done)
        rw.error_sig.connect(lambda _err: self._reload_with_db_and_baseline_sync())
        self._reload_worker = rw
        rw.start()

    def _start_bg_folder_prime_import(self):
        if getattr(self, "_bg_folder_scan_started", False):
            return
        self._bg_folder_scan_started = True
        flist_all = _collect_primehunt_data_files(BASE_DIR)
        if not flist_all:
            return

        # Filter out backup files / non-data artifacts and skip files unchanged since last scan
        import json as _json
        manifest_path = r"C:\PrimeHunt\prime_scan_manifest.json"
        prev_manifest = {}
        if os.path.isfile(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8") as _mf:
                    prev_manifest = _json.load(_mf) or {}
            except Exception:
                prev_manifest = {}

        skip_exts = (".py", ".pyc", ".pkl", ".db", ".sqlite", ".sqlite3", ".json", ".png", ".jpg", ".mp4", ".log")
        changed_files = []
        new_manifest = dict(prev_manifest)
        for fp in flist_all:
            low = fp.lower()
            if ".bak_" in low or low.endswith(skip_exts):
                continue
            try:
                st = os.stat(fp)
                sig = [int(st.st_size), int(st.st_mtime)]
            except Exception:
                continue
            if prev_manifest.get(fp) != sig:
                changed_files.append(fp)
                new_manifest[fp] = sig

        if hasattr(self, "files") and isinstance(self.files, list):
            for fp in flist_all:
                low = fp.lower()
                if ".bak_" not in low and not low.endswith(skip_exts) and fp not in self.files:
                    self.files.append(fp)

        if not changed_files:
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText(f"Auto-scan complete: all {len(new_manifest)} file(s) up to date.")
            return

        try:
            with open(manifest_path, "w", encoding="utf-8") as _mf:
                _json.dump(new_manifest, _mf)
        except Exception:
            pass

        if hasattr(self, "prog_bar"):
            self.prog_bar.show()
        if hasattr(self, "status_lbl"):
            self.status_lbl.setText(f"Auto-loading {len(changed_files)} new/updated prime file(s)...")
        cap_val = int(self.cap_spin.value()) if hasattr(self, "cap_spin") else 1000000
        n_z = int(self.zero_slider.value()) if hasattr(self, "zero_slider") else 25
        self.worker = PrimeLoaderWorker(changed_files, cap_val, n_z)
        self.worker.progress.connect(self._on_worker_progress)
        self.worker.finished_data.connect(self._on_worker_finished)
        self.worker.failed.connect(self._on_worker_failed)
        self.worker.start()

    def _verify_real_prime(self, val):
        try:
            n_val = int(val)
        except Exception:
            return False
        if n_val < 2:
            return False
        if n_val in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31):
            return True
        if (n_val & 1) == 0 or n_val % 3 == 0 or n_val % 5 == 0 or n_val % 7 == 0:
            return False
        try:
            import gmpy2 as _g2
            return bool(_g2.is_prime(n_val, 25))
        except Exception:
            pass
        if "is_prime" in globals() and callable(globals()["is_prime"]):
            try:
                return bool(globals()["is_prime"](n_val))
            except Exception:
                pass
        d = n_val - 1
        s = 0
        while (d & 1) == 0:
            d >>= 1
            s += 1
        for a in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41):
            if a >= n_val:
                break
            x = pow(a, d, n_val)
            if x == 1 or x == n_val - 1:
                continue
            for _ in range(s - 1):
                x = pow(x, 2, n_val)
                if x == n_val - 1:
                    break
            else:
                return False
        return True

    def _update_real_prime_counter(self, extra_note=""):
        cur_p = list((self.data or {}).get("primes") or [])
        cur_smap = (self.data or {}).get("source_map") or {}
        total_cnt = len(cur_p)
        user_cnt = 0
        for p in cur_p:
            tags = cur_smap.get(p) or []
            if any(t != "Built-in Baseline" for t in tags):
                user_cnt += 1
        base_cnt = max(0, total_cnt - user_cnt)
        counter_txt = f"Active Primes: {total_cnt:,} total ({user_cnt:,} saved/PRP + {base_cnt:,} baseline)"
        if extra_note:
            counter_txt = f"{counter_txt} — {extra_note}"
        for lbl_attr in ("prime_count_lbl", "count_lbl", "total_primes_lbl", "status_lbl"):
            w = getattr(self, lbl_attr, None)
            if w is not None and hasattr(w, "setText"):
                w.setText(counter_txt)

    def _register_verified_primes(self, new_primes, source_tag="Verified PRP"):
        if not new_primes:
            return 0
        db_primes, db_smap = load_primes_from_db()
        merged = set(db_primes)
        smap = {p: list(v) for p, v in db_smap.items()}
        if getattr(self, "data", None) and isinstance(self.data.get("primes"), list):
            cur_smap = self.data.get("source_map") or {}
            for p in self.data["primes"]:
                tags = [t for t in (cur_smap.get(p) or []) if t != "Built-in Baseline"]
                if tags:
                    merged.add(p)
                    for t in tags:
                        if t not in smap.setdefault(p, []):
                            smap[p].append(t)

        added_verified = 0
        for cand in new_primes:
            try:
                iv = int(cand)
            except Exception:
                continue
            if self._verify_real_prime(iv):
                if iv not in merged:
                    merged.add(iv)
                    added_verified += 1
                if source_tag not in smap.setdefault(iv, []):
                    smap[iv].append(source_tag)

        if added_verified > 0 and "save_primes_to_db" in globals():
            save_primes_to_db(sorted(merged), smap)

        inc_base = (not hasattr(self, "chk_baseline")) or self.chk_baseline.isChecked()
        display_set = set(merged)
        display_smap = {p: list(v) for p, v in smap.items()}
        if inc_base:
            for bp in get_first_1000_primes():
                display_set.add(bp)
                if "Built-in Baseline" not in display_smap.setdefault(bp, []):
                    display_smap[bp].append("Built-in Baseline")
        if not display_set:
            display_set = set(get_first_1000_primes())
            for bp in display_set:
                display_smap[bp] = ["Built-in Baseline"]

        cap_val = int(self.cap_spin.value()) if hasattr(self, "cap_spin") else 1000000
        n_z = int(self.zero_slider.value()) if hasattr(self, "zero_slider") else 25
        final_p = sorted(display_set)[:cap_val]
        self.data = analyze_primes(final_p, display_smap, n_zeros=n_z)
        self.hunted_patterns = []
        self._update_real_prime_counter(f"+{added_verified:,} verified added" if added_verified else "synced")
        if hasattr(self, "redraw"):
            self.redraw()
        return added_verified

    def _update_active_files_box(self, filepaths=None, counts=None, fallback_note=None):
        if not hasattr(self, "files_box"):
            return
        lines_out = []
        counts = counts or {}
        if filepaths:
            for fp in filepaths:
                base = os.path.basename(fp)
                cnt = counts.get(fp) or counts.get(base)
                if cnt is not None:
                    lines_out.append(f"• {base} ({int(cnt):,} primes)")
                else:
                    lines_out.append(f"• {base}")
        elif counts:
            for k, cnt in counts.items():
                lines_out.append(f"• {os.path.basename(str(k))} ({int(cnt):,} primes)")
        if not lines_out and fallback_note:
            lines_out.append(fallback_note)
        self.files_box.setPlainText("\n".join(lines_out) if lines_out else "No active files loaded.")

    def _refresh_startup_dossier(self):
        if not hasattr(self, "info_panel") or self.info_panel is None:
            return
        d = getattr(self, "data", None)
        if not isinstance(d, dict) or not d.get("primes"):
            self.info_panel.setText(
                "CONTROLS:\n"
                "• N_zeros Slider: Sweep 1..100 Riemann zeros live\n"
                "• Mouse Wheel: Zoom infinitely into clusters\n"
                "• Hover / Left-Click: Inspect prime invariants & pin\n"
                "• Right-Click Empty Space: Unpin selection"
            )
            return
        primes = d["primes"]
        g_mean, g_var, rep = d.get("gue_stats", (0.0, 0.0, 0.0))
        ent30 = d.get("mod30_entropy", 0.0)
        cheb = d.get("chebyshev_bias", 0)
        gap_cnts = d.get("gap_counts")
        top_gaps = ", ".join(f"dp={g}:{c}" for g, c in gap_cnts.most_common(4)) if gap_cnts else "N/A"
        if hasattr(self, "stats_box") and self.stats_box is not None:
            self.stats_box.setText(
                f"GUE Mean: {g_mean:.3f} | Var: {g_var:.3f} (0.178)\n"
                f"Level Repulsion (<0.25): {rep*100:.1f}%\n"
                f"Mod-30 Entropy: {ent30:.3f} / 3.000 bits\n"
                f"Chebyshev Bias (3v1): {cheb:+d} | {top_gaps}"
            )
        p0, pN = primes[0], primes[-1]
        n_zeros = int(self.zero_slider.value()) if hasattr(self, "zero_slider") else 25
        proj_name = self.proj_combo.currentText() if hasattr(self, "proj_combo") else "Golden-Angle Phyllotaxis (Vogel Spiral)"
        patterns = getattr(self, "hunted_patterns", None) or []
        dossier_txt = (
            f"DATASET & RIEMANN-ZETA INVARIANTS (ACTIVE)\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"• Verified Primes Loaded: {len(primes):,}  (Range: {p0:,} .. {pN:,})\n\n"
            f"• Active Projection: {proj_name}  |  N_zeros = {n_zeros}\n\n"
            f"• GUE Pair-Correlation: Mean = {g_mean:.4f} | Var = {g_var:.4f} (GUE target 0.1780)\n\n"
            f"• Level Repulsion (<0.25): {rep*100:.1f}%  |  Chebyshev Bias (3 vs 1): {cheb:+d}\n\n"
            f"• Mod-30 Wheel Shannon Entropy: {ent30:.4f} / 3.0000 bits\n\n"
            f"• Dominant Prime Gaps: {top_gaps}\n\n"
            f"• Coherence Patterns Detected: {len(patterns):,}\n\n\n"
            f"WORKBENCH CONTROLS & SHORTCUTS\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"• 3D 360° Orbit & Zoom:\n"
            f"  Left-Drag to rotate sphere | Scroll Wheel to zoom | Double-Click or Reset button to center.\n\n"
            f"• Live Prime Inspection:\n"
            f"  Hover any prime for floating tooltip | Left-Click a prime to open & pin its full dossier | Right-Click empty space to unpin.\n\n"
            f"• Riemann Zeros (N_zeros):\n"
            f"  Drag slider or click Sweep to animate 1..100 non-trivial zeta zeros live.\n\n"
            f"• Spectral & Quantum Overlays:\n"
            f"  Toggle Inner Sacks Spiral, Reference Rings, Discrete Spectral Lines, Quantized Energy Jumps (ΔE = hν), and Absorption Lines.\n\n"
            f"• Live PRP Candidate Scanner:\n"
            f"  Click 'Scan PRPs' to test files/expressions, click any #rank PRP in the dossier to zoom & pin, or click the bottom-left PRP box to restore the PRP list.\n\n"
            f"• Coherence Hunt & Harmonic Audio:\n"
            f"  Click 'Hunt' or 'Sweep Hunt' to explore categories, and toggle 'Audio' / 'Play Chord' to hear prime harmonics."
        )
        self.info_panel.setPlainText(dossier_txt)
        self._opening_info_text = dossier_txt

    def _get_mode_dataset(self, use_100, use_files):
        cur_files = [
            fp for fp in (getattr(self, "_current_merged_files", None) or getattr(self, "_manual_files", None) or [])
            if os.path.isfile(fp) and "startup_10000" not in str(fp).lower()
        ]
        cache = getattr(self, "_file_primes_cache", None)
        if use_100:
            first_100 = [
                2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71,
                73, 79, 83, 89, 97, 101, 103, 107, 109, 113, 127, 131, 137, 139, 149, 151, 157, 163, 167, 173,
                179, 181, 191, 193, 197, 199, 211, 223, 227, 229, 233, 239, 241, 251, 257, 263, 269, 271, 277, 281,
                283, 293, 307, 311, 313, 317, 331, 337, 347, 349, 353, 359, 367, 373, 379, 383, 389, 397, 401, 409,
                419, 421, 431, 433, 439, 443, 449, 457, 461, 463, 467, 479, 487, 491, 499, 503, 509, 521, 523, 541,
            ]
            return first_100, {p: ["First 100 Small Primes"] for p in first_100}, [], {"First 100 Small Primes (2 to 541)": 100}, "First 100 Small Primes (2..541)"

        if use_files:
            if cache and cache.get("primes") and cache.get("files") == cur_files:
                return (
                    list(cache["primes"]),
                    {k: list(v) for k, v in (cache.get("source_map") or {}).items()},
                    list(cache.get("files") or cur_files),
                    dict(cache.get("counts") or {}),
                    f"Current File(s) ({len(cur_files)} file(s))",
                )
            if cur_files:
                full_cap = int(self.cap_spin.value()) if hasattr(self, "cap_spin") else 1000000
                m_primes, m_counts, m_smap = parse_primes_from_files(cur_files, max_primes=full_cap, progress_cb=None)
                s_primes = sorted(m_primes)
                s_map = {p: list(m_smap.get(p) or ["Current File"]) for p in s_primes}
                self._file_primes_cache = {"files": list(cur_files), "primes": s_primes, "source_map": s_map, "counts": dict(m_counts)}
                return s_primes, s_map, list(cur_files), dict(m_counts), f"Current File(s) ({len(cur_files)} file(s))"
            return [], {}, [], {}, "No current file loaded"

        cap_all = min(int(self.cap_spin.value()), 25000) if hasattr(self, "cap_spin") else 25000
        db_p, db_sm = load_primes_from_db()
        merged_all = set(db_p or [])
        smap_all = {p: list(db_sm.get(p) or ["Vault DB"]) for p in merged_all}
        for bp in get_first_1000_primes():
            merged_all.add(bp)
            if "Built-in Primes" not in smap_all.setdefault(bp, []):
                smap_all[bp].append("Built-in Primes")
        fps_out, cnts_out = [], {}
        if cache and cache.get("primes"):
            for p in cache["primes"]:
                merged_all.add(p)
                for tag in ((cache.get("source_map") or {}).get(p) or ["Current File"]):
                    if tag not in smap_all.setdefault(p, []):
                        smap_all[p].append(tag)
            fps_out = list(cache.get("files") or cur_files)
            cnts_out.update(cache.get("counts") or {})
        s_all = sorted(merged_all)[:cap_all]
        cnts_out["All Primes (Combined)"] = len(s_all)
        return s_all, {p: smap_all[p] for p in s_all}, fps_out, cnts_out, "Show All Primes"

    def _reload_with_db_and_baseline_sync(self):
        try:
            use_100 = bool(getattr(self, "chk_baseline", None) and self.chk_baseline.isChecked())
            use_all = bool(getattr(self, "chk_show_all_primes", None) and self.chk_show_all_primes.isChecked())
            use_files = bool(getattr(self, "chk_file_primes", None) and self.chk_file_primes.isChecked())

            if not use_100 and not use_all and not use_files:
                self.data = None
                self.hunted_patterns = []
                self.pattern_members = []
                self.pinned_idx = None
                self.hovered_idx = None
                if hasattr(self, "plot"):
                    self.plot.clear()
                if hasattr(self, "status_lbl"):
                    self.status_lbl.setText("Display cleared (0 primes). Check one of the 3 options above.")
                self.redraw()
                return

            self.prefix_frac = 1.0
            base_primes, base_smap, display_fps, display_counts, mode_tag = self._get_mode_dataset(use_100, use_files)
            sorted_p = sorted(set(base_primes))

            if not sorted_p:
                self.data = None
                self.hunted_patterns = []
                self.pattern_members = []
                self.pinned_idx = None
                self.hovered_idx = None
                if hasattr(self, "_update_active_files_box"):
                    self._update_active_files_box(fallback_note="No current file loaded. Click 'Open File(s)...' or 'Merge File(s)...'.")
                if hasattr(self, "plot"):
                    self.plot.clear()
                if hasattr(self, "status_lbl"):
                    self.status_lbl.setText("Show Primes in File(s): No current file uploaded yet.")
                self.redraw()
                return

            self.pinned_idx = None
            self.hovered_idx = None
            self.pattern_members = []
            n_z = int(self.zero_slider.value()) if hasattr(self, "zero_slider") else 25
            self.data = analyze_primes(sorted_p, base_smap, n_zeros=n_z)
            self.hunted_patterns = hunt_prime_patterns(self.data["primes"][:4000]) or []

            if hasattr(self, "_update_active_files_box"):
                self._update_active_files_box(display_fps, display_counts, fallback_note=f"Active Primes: {len(sorted_p):,}")
            self._sync_category_dropdown()
            self._apply_pattern_filter("All Categories")
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText(f"{mode_tag} | Active Total: {len(sorted_p):,}")
            self.redraw()
            self._refresh_startup_dossier()
        except Exception as _sync_err:
            import traceback
            traceback.print_exc()
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText(f"Mode switch notice: {_sync_err}")

    def _on_riemann_slider_scrubbed(self, val):
        if hasattr(self, "zero_slider") and self.zero_slider.value() != val:
            self.zero_slider.setValue(val)
        if hasattr(self, "lbl_riemann_prog"):
            self.lbl_riemann_prog.setText(f"Riemann Sweep: {val} / {self.zero_slider.maximum()}")

    def _old_rph(self):
        if not self.data:
            return
        self.hunted_patterns = []
        for btn_name in ("btn_hunt", "hunt_btn", "action_hunt"):
            if hasattr(self, btn_name):
                b = getattr(self, btn_name)
                b.blockSignals(True)
                if b.isCheckable():
                    b.setChecked(False)
                b.setEnabled(True)
                b.blockSignals(False)
        self._sync_category_dropdown()
        
        self._apply_pattern_filter("All Categories")
        self.info_panel.setText(f"COHERENCE HUNT COMPLETE: {len(self.hunted_patterns)} patterns found!\n\nClick any pattern below to highlight its primes in gold.")

    def start_background_file_upload(self, paths, loader_fn, on_complete):
        if not paths:
            return
        if getattr(self, "_upload_worker", None) is not None and self._upload_worker.isRunning():
            self.status_lbl.setText("Upload already in progress — other features remain active.")
            return
        self.status_lbl.setText(f"Uploading {len(paths)} file(s) in background — UI unlocked...")
        worker = FileLoadWorker(loader_fn, paths, parent=self)
        worker.progress_sig.connect(lambda msg: self.status_lbl.setText(msg))
        def _done(res, msg):
            on_complete(res)
            self.status_lbl.setText(msg)
        worker.finished_sig.connect(_done)
        worker.error_sig.connect(lambda err: self.status_lbl.setText(f"Upload error: {err}"))
        self._upload_worker = worker
        worker.start()

    def _sync_category_dropdown(self):
        for b in self.findChildren(QtWidgets.QAbstractButton):
            if "hunt" in (b.text() or "").lower() and "sweep" not in (b.text() or "").lower():
                b.blockSignals(True)
                if b.isCheckable():
                    b.setChecked(False)
                b.setEnabled(True)
                b.blockSignals(False)
        if not hasattr(self, "pat_filter"):
            return
        pats = getattr(self, "hunted_patterns", None) or []
        for _p in pats:
            if isinstance(_p, dict):
                _c = _p.get("category") or ""
                _blob = f"{_p.get('type', '')} {_p.get('summary', '')} {_p.get('detail', '')}"
                if _c in ("Quantum Mutual Information I(A:B) & Wootters Concurrence C(ρ_ab)", "Von Neumann Graph Entropy S_vN = -Tr(ρ_G ln ρ_G) & Heisenberg Spin Energy") or "Quantum Entanglement" in _c:
                    if any(k in _blob for k in ("Von Neumann", "S_vN", "Heisenberg", "Spin Energy", "Laplacian")):
                        _p["category"] = "Von Neumann Graph Entropy S_vN = -Tr(ρ_G ln ρ_G) & Heisenberg Spin Energy"
                    else:
                        _p["category"] = "Quantum Mutual Information I(A:B) & Wootters Concurrence C(ρ_ab)"
        self.pat_filter.show()
        self.pat_filter.setMinimumWidth(180)
        prev = self.pat_filter.currentText()
        seen = [
            "Montgomery-Odlyzko Pair Correlation R_2(x) = 1 - (sin(pi*x)/(pi*x))^2",
            "Regularized Berry-Keating Operator (H = 1/2(xp + px))",
            "Algebraic-Spectral Superposition — Ψ₁₃₇(n)",
            "Bipartite Entangled Superposition — Ψ₁₃₇^ent(n, m)",
            "Closed-String Winding & Periodicity Loops",
            "T-Duality Inversion Pairs (R ≈ α'/R)",
            "D-Brane Boundary Anchors (Dirichlet & Neumann)",
            "Open-String Regge Trajectories (J ≈ M²)",
            "Polyakov / Nambu-Goto Minimal Surface Sheets",
            "Euler-Maclaurin & Logarithmic Integral Saddle Points",
            "Discrete Laplacian & Curvature Zero-Crossings",
            "Frenet-Serret Torsion & Helical Coils",
            "Spectral Fourier / Mellin Resonance Peaks",
            "GUE Level-Repulsion Avoided Crossings",
            "Prime Gas Partition Function & Free-Energy Minima",
            "p-Adic Ultrametric Clusters",
            "Galois / Quadratic Reciprocity & Gaussian Prime Norms",
            "Hardy-Littlewood Singular Series S(H)",
            "Coherence & Resonance",
            "Constellations & Tuples",
            "Cunningham & Twin Bridges",
            "Cramer Merit Gaps",
            "Select Primes"
        ]
        for p in pats:
            c = (p.get("category") or "").strip()
            if c and c not in seen:
                seen.append(c)
        self.pat_filter.blockSignals(True)
        if "CHSH Bell Inequality Violation (|S_CHSH| > 2)" not in seen:
            if "Algebraic-Spectral Ψ₁₃₇(n) & Bipartite Entangled Ψ₁₃₇^ent(n,m)" in seen:
                seen.insert(seen.index("Algebraic-Spectral Ψ₁₃₇(n) & Bipartite Entangled Ψ₁₃₇^ent(n,m)") + 1, "CHSH Bell Inequality Violation (|S_CHSH| > 2)")
            else:
                seen.insert(0, "CHSH Bell Inequality Violation (|S_CHSH| > 2)")
        self.pat_filter.clear()
        self.pat_filter.addItem("All Categories")
        for c in seen:
            self.pat_filter.addItem(c)
        idx = self.pat_filter.findText(prev)
        self.pat_filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.pat_filter.blockSignals(False)
    def _on_category_changed(self, category=None):
        if not isinstance(category, str) or not category.strip():
            category = self.pat_filter.currentText() if hasattr(self, "pat_filter") else "All Categories"
        self._sweep_member_step = 0
        cat_clean = category.strip()
        if any(k in cat_clean.lower() for k in ("montgomery", "odlyzko", "pair correlation")):
            if getattr(self, "data", None) and self.data.get("primes"):
                if not isinstance(getattr(self, "hunted_patterns", None), list):
                    self.hunted_patterns = []
                if not any("montgomery" in (x.get("category") or "").lower() for x in self.hunted_patterns if isinstance(x, dict)):
                    mo_items = _compute_montgomery_odlyzko_r2(self.data["primes"], max_items=80)
                    for it in mo_items:
                        it["category"] = cat_clean
                    self.hunted_patterns.extend(mo_items)
        if any(k in (category or "").lower() for k in ("hardy-littlewood", "singular series")):
            if getattr(self, "data", None) and self.data.get("primes"):
                if not isinstance(getattr(self, "hunted_patterns", None), list):
                    self.hunted_patterns = []
                if not any("hardy-littlewood" in (x.get("category") or "").lower() for x in self.hunted_patterns if isinstance(x, dict)):
                    hl_items = _compute_hardy_littlewood_category(self.data["primes"], max_items=80)
                    for it in hl_items:
                        it["category"] = category.strip()
                    self.hunted_patterns.extend(hl_items)
        self._apply_pattern_filter(cat_clean)
        cnt = len(getattr(self, "filtered_patterns", None) or [])
        if cnt > 0:
            self.pattern_list.blockSignals(True)
            self.pattern_list.clearSelection()
            self.pattern_list.blockSignals(False)
            self.pattern_members = []
            self.redraw()
        else:
            self.pattern_members = []
            self.active_swept_prime = None
            self.redraw()
            if getattr(self, "hunted_patterns", None):
                self.info_panel.setText(
                    f"CATEGORY FILTER: {category}\n\n"
                    f"0 patterns in this category out of {len(self.hunted_patterns):,} total hunted patterns.\n"
                    f"Select 'All Categories' or another category to inspect results."
                )

    def _apply_pattern_filter(self, category):
        if getattr(self, "data", None) and self.data.get("primes"):
            if not isinstance(getattr(self, "hunted_patterns", None), list):
                self.hunted_patterns = []
            hp_list = [
                x for x in self.hunted_patterns
                if not (isinstance(x, dict) and ("bell" in (x.get("category") or "").lower() or "chsh" in (x.get("category") or "").lower()))
            ]
            _all_p = list(self.data["primes"])
            _pset = set(_all_p)
            _prps = list(dict.fromkeys(
                list(getattr(self, "prp_beacons", []) or []) +
                list(getattr(self, "last_prp_results", []) or [])
            ))

            # 1. Collect all bridges from Dossier + active arithmetic bridge relations across primes & PRPs
            pair_map = {}
            for bp in (list(getattr(self, "last_dossier_bridges", None) or []) + list(getattr(self, "bridge_pairs", None) or []) + list(getattr(self, "last_bridge_pairs", None) or [])):
                if isinstance(bp, (list, tuple)) and len(bp) >= 2:
                    pa_b = _all_p[bp[0]] if isinstance(bp[0], int) and 0 <= bp[0] < len(_all_p) else bp[0]
                    pb_b = _all_p[bp[1]] if isinstance(bp[1], int) and 0 <= bp[1] < len(_all_p) else bp[1]
                    b_lbl = bp[2] if len(bp) >= 3 else "Dossier Bridge"
                    if pa_b != pb_b:
                        k_pair = (pa_b, pb_b) if str(pa_b) <= str(pb_b) else (pb_b, pa_b)
                        pair_map[k_pair] = b_lbl

            # Scan primes + PRPs for exact arithmetic bridges (2p+-1, Twin dp=2, Cousin dp=4, Sexy dp=6, Gap-8 dp=8)
            _scan_nodes = list(dict.fromkeys(_prps + _all_p[:3500]))
            for p_val in _scan_nodes:
                for cand_q, rel_name in (
                    (2 * p_val - 1, "Affine Eq (2p-1)"),
                    (2 * p_val + 1, "Affine Eq (2p+1)"),
                    (p_val + 2, "Twin Couple (dp=2)"),
                    (p_val + 4, "Cousin Couple (dp=4)"),
                    (p_val + 6, "Sexy Couple (dp=6)"),
                    (p_val + 8, "Gap-8 Couple (dp=8)"),
                ):
                    if cand_q in _pset and cand_q != p_val:
                        k_pair = (p_val, cand_q) if p_val < cand_q else (cand_q, p_val)
                        if k_pair not in pair_map:
                            pair_map[k_pair] = rel_name

            # Also pair discovered PRPs with each other and top anchors
            for i in range(min(len(_prps), 40)):
                for j in range(i + 1, min(len(_prps), 40)):
                    k_pair = (_prps[i], _prps[j])
                    if k_pair not in pair_map:
                        pair_map[k_pair] = "PRP Entangled Pair"

            # 2. Evaluate exact Horodecki Density-Matrix CHSH Bell Parameter |S_CHSH| (identical to Dossier)
            gammas = np.array([
                14.13472514, 21.02203964, 25.01085758, 30.42487613,
                32.93506159, 37.58617816, 40.91871901, 43.32707328,
                48.00515088, 49.77383248, 52.97032148, 56.44624770,
                59.34704400, 60.83177852, 65.11254405, 67.07981053
            ], dtype=float)
            n_modes = len(gammas)
            half_n = n_modes // 2
            sx = np.array([[0, 1], [1, 0]], dtype=complex)
            sy = np.array([[0, -1j], [1j, 0]], dtype=complex)
            sz = np.array([[1, 0], [0, -1]], dtype=complex)
            paulis = [sx, sy, sz]
            pauli_kron = [[np.kron(paulis[i], paulis[j]) for j in range(3)] for i in range(3)]
            sy_kron = np.kron(sy, sy)

            def _vn_ent(rho_m):
                ev = np.real(np.linalg.eigvalsh(rho_m))
                ev = ev[ev > 1e-12]
                return float(-np.sum(ev * np.log(ev))) if len(ev) > 0 else 0.0

            bell_hits = []
            for (pa, pb), bname in list(pair_map.items())[:350]:
                try:
                    psi_a = np.exp(1j * gammas * _safe_log(_safe_float(pa))) / math.sqrt(float(n_modes))
                    psi_b = np.exp(1j * gammas * _safe_log(_safe_float(pb))) / math.sqrt(float(n_modes))
                    c00 = np.sum(psi_a[:half_n] * np.conj(psi_b[:half_n]))
                    c01 = np.sum(psi_a[:half_n] * np.conj(psi_b[half_n:]))
                    c10 = np.sum(psi_a[half_n:] * np.conj(psi_b[:half_n]))
                    c11 = np.sum(psi_a[half_n:] * np.conj(psi_b[half_n:]))
                    state_vec = np.array([c00, c01, c10, c11], dtype=complex)
                    norm = _safe_float(np.linalg.norm(state_vec))
                    state_vec = (state_vec / norm) if norm > 1e-12 else np.array([1.0, 0.0, 0.0, 0.0], dtype=complex)
                    overlap = abs(complex(np.vdot(psi_a, psi_b)))
                    rho_pure = np.outer(state_vec, np.conj(state_vec))
                    rho_mix = np.eye(4, dtype=complex) / 4.0
                    w = min(max(overlap, 0.0), 1.0)
                    rho_ab = w * rho_pure + (1.0 - w) * rho_mix

                    rho_tensor = rho_ab.reshape(2, 2, 2, 2)
                    rho_a = np.trace(rho_tensor, axis1=1, axis2=3)
                    rho_b = np.trace(rho_tensor, axis1=0, axis2=2)
                    i_ab = max(0.0, _vn_ent(rho_a) + _vn_ent(rho_b) - _vn_ent(rho_ab))

                    r_tilde = rho_ab @ sy_kron @ np.conj(rho_ab) @ sy_kron
                    r_eigs = np.sort(np.real(np.linalg.eigvals(r_tilde)))[::-1]
                    r_sqrt = np.sqrt(np.maximum(r_eigs, 0.0))
                    concurrence = _safe_float(max(0.0, r_sqrt[0] - r_sqrt[1] - r_sqrt[2] - r_sqrt[3]))

                    T_mat = np.zeros((3, 3), dtype=float)
                    for i_p in range(3):
                        for j_p in range(3):
                            T_mat[i_p, j_p] = _safe_float(np.real(np.trace(rho_ab @ pauli_kron[i_p][j_p])))
                    u_eigs = np.sort(np.linalg.eigvalsh(T_mat.T @ T_mat))[::-1]
                    s_chsh = _safe_float(2.0 * math.sqrt(max(0.0, _safe_float(u_eigs[0] + u_eigs[1]))))

                    if s_chsh > 2.0:
                        bell_hits.append((s_chsh, concurrence, i_ab, overlap, bname, [pa, pb]))
                except Exception:
                    continue

            bell_hits.sort(key=lambda t: t[0], reverse=True)
            for s_chsh, conc, i_ab, overlap, bname, mems in bell_hits[:120]:
                pa, pb = mems[0], mems[1]
                la = _prime_short_label(pa) if hasattr(pa, "exact_digits") or len(str(pa)) > 24 else str(pa)
                lb = _prime_short_label(pb) if hasattr(pb, "exact_digits") or len(str(pb)) > 24 else str(pb)
                hp_list.append({
                    "category": "CHSH Bell Inequality Violation (|S_CHSH| > 2)",
                    "type": f"CHSH Bell Violation (|S_CHSH|={s_chsh:.4f} > 2.0, C={conc:.4f})",
                    "summary": f"[|S_CHSH|={s_chsh:.4f}] ({la}, {lb}) via {bname}",
                    "members": mems,
                    "detail": (
                        f"BELL NON-LOCALITY & CHSH INEQUALITY VIOLATION:\n"
                        f"Bridge Pair: ({la}, {lb}) [{bname}]\n"
                        f"CHSH Bell Parameter |S_CHSH|: {s_chsh:.4f} > 2.0000 Classical Limit (Tsirelson Max = 2.8284)\n"
                        f"Wootters Quantum Concurrence C(rho_ab): {conc:.4f} | Mutual Info I(A:B): {i_ab:.4f} nats | Overlap: {overlap:.4f}"
                    )
                })
            # Live Montgomery-Odlyzko Pair Correlation solver when Montgomery-Odlyzko is selected
            _raw_cat_mo = (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "").strip()
            _cur_cat_mo = _raw_cat_mo.lower()
            if "montgomery" in _cur_cat_mo or "odlyzko" in _cur_cat_mo or "pair correlation" in _cur_cat_mo:
                if not any(isinstance(x, dict) and ("montgomery" in (x.get("category") or "").lower() or "odlyzko" in (x.get("category") or "").lower()) for x in hp_list):
                    _mo_rows = _compute_montgomery_odlyzko_r2(_all_p, max_items=80)
                    for _r_mo in _mo_rows:
                        _r_mo["category"] = _raw_cat_mo
                    hp_list.extend(_mo_rows)

            # Live Regularized Berry-Keating Operator solver when Berry-Keating is selected
            _cur_cat_bk = (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "").lower()
            if "berry" in _cur_cat_bk or "keating" in _cur_cat_bk or "hamiltonian" in _cur_cat_bk:
                if not any(isinstance(x, dict) and ("berry" in (x.get("category") or "").lower() or "keating" in (x.get("category") or "").lower()) for x in hp_list):
                    hp_list.extend(_compute_berry_keating_operator(_all_p, max_items=25))

            # Live Polyakov / Nambu-Goto Minimal Surface Sheets solver when Polyakov / Nambu-Goto is selected
            _cur_cat_ng = (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "").lower()
            if "polyakov" in _cur_cat_ng or "nambu" in _cur_cat_ng or "minimal surface" in _cur_cat_ng:
                if not any(isinstance(x, dict) and ("polyakov" in (x.get("category") or "").lower() or "nambu" in (x.get("category") or "").lower()) for x in hp_list):
                    hp_list.extend(_compute_polyakov_minimal_sheets(_all_p, max_items=80))

            # Live Open-String Regge Trajectories solver when Regge / Open-String is selected
            _cur_cat_rg = (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "").lower()
            if "regge" in _cur_cat_rg or "open-string" in _cur_cat_rg:
                if not any(isinstance(x, dict) and ("regge" in (x.get("category") or "").lower() or "open-string" in (x.get("category") or "").lower()) for x in hp_list):
                    hp_list.extend(_compute_regge_trajectories(_all_p, max_items=80))

            # Live Frenet-Serret Torsion & Helical Coils solver
            _cur_cat_fs = (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "").lower()
            if "frenet" in _cur_cat_fs or "torsion" in _cur_cat_fs or "helical" in _cur_cat_fs:
                if not any(isinstance(x, dict) and ("frenet" in (x.get("category") or "").lower()) for x in hp_list):
                    hp_list.extend(_compute_frenet_helical_coils(_all_p, max_items=80))

            # Live Euler-Maclaurin Saddle Point solver when Euler-Maclaurin is selected
            _cur_cat_em = (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "").lower()
            if "euler" in _cur_cat_em or "maclaurin" in _cur_cat_em:
                _has_em = any(
                    isinstance(x, dict) and ("euler" in (x.get("category") or "").lower() or "maclaurin" in (x.get("category") or "").lower())
                    for x in hp_list
                )
                if not _has_em:
                    hp_list.extend(_compute_euler_maclaurin_saddles(_all_p, max_items=80))

            # Live Hardy-Littlewood Singular Series S(H) solver when selected
            _raw_cat_hl = (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "").strip()
            _cur_cat_hl = _raw_cat_hl.lower()
            if "hardy-littlewood" in _cur_cat_hl or "singular series" in _cur_cat_hl:
                if not any(isinstance(x, dict) and ("hardy-littlewood" in (x.get("category") or "").lower() or "singular series" in (x.get("category") or "").lower()) for x in hp_list):
                    _hl_rows = _compute_hardy_littlewood_category(_all_p, max_items=80)
                    for _r_hl in _hl_rows:
                        _r_hl["category"] = _raw_cat_hl
                    hp_list.extend(_hl_rows)

            # Live Coherence & Resonance Wave Crest solver when Coherence & Resonance is selected
            _cur_cat_txt = (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "").lower()
            if "coherence" in _cur_cat_txt or "resonance" in _cur_cat_txt:
                _has_coh = any(
                    isinstance(x, dict) and (x.get("category") == "Coherence & Resonance")
                    for x in hp_list
                )
                if not _has_coh and len(_all_p) >= 5:
                    _sub_p = _all_p[:6000]
                    _log_p = np.array([_safe_log(x) for x in _sub_p], dtype=float)
                    _g25 = ZETA_ZEROS[:25] if "ZETA_ZEROS" in globals() else gammas
                    _ph = np.exp(1j * np.outer(_log_p, _g25))
                    _R = np.abs(np.mean(_ph, axis=1))
                    _peaks = []
                    for _idx in range(1, len(_sub_p) - 1):
                        if _R[_idx] > _R[_idx - 1] and _R[_idx] > _R[_idx + 1]:
                            _peaks.append((float(_R[_idx]), _idx))
                    _peaks.sort(key=lambda t: t[0], reverse=True)
                    for _r_val, _idx in _peaks[:80]:
                        _pc = _sub_p[_idx]
                        _mems = [_sub_p[_idx - 1], _pc, _sub_p[_idx + 1]]
                        hp_list.append({
                            "category": "Coherence & Resonance",
                            "type": f"Riemann Wave Crest R={_r_val:.4f}",
                            "score": int(min(99, round(55 + _r_val * 50))),
                            "members": _mems,
                            "summary": f"[Zeta Wave Crest R={_r_val:.4f}] p={_pc} ({_mems[0]}, {_pc}, {_mems[2]})",
                            "detail": (
                                f"RIEMANN EXPLICIT WAVE CREST & PHASE COHERENCE:\n"
                                f"Center Prime: {_pc} | Neighborhood: ({_mems[0]}, {_pc}, {_mems[2]})\n"
                                f"Coherent Wave Amplitude R: {_r_val:.5f} (Constructive Zeta-Zero Phase Lock)"
                            )
                        })
            self.hunted_patterns = hp_list

        self.pattern_list.setStyleSheet("QListWidget { background-color: #0f172a; color: #e2e8f0; border: 1px solid #334155; border-radius: 4px; } QListWidget::item { padding: 4px 6px; border-bottom: 1px solid #1e293b; } QListWidget::item:selected { background-color: rgba(125, 211, 252, 0.35); color: #ffffff; border-left: 3px solid #fde047; font-weight: bold; } QListWidget::item:hover { background-color: rgba(148, 163, 184, 0.18); }")
        self.pattern_list.clear()
        pats = getattr(self, "hunted_patterns", None) or []
        cat_clean = (category or "").strip()
        if not cat_clean or cat_clean.lower().startswith("all"):
            self.filtered_patterns = list(pats)
        else:
            target_low = cat_clean.lower()
            if "bell" in target_low or "chsh" in target_low:
                self.filtered_patterns = [
                    p for p in pats
                    if "bell" in (p.get("category") or "").strip().lower()
                ]
            else:
                self.filtered_patterns = [
                    p for p in pats
                    if (p.get("category") or "").strip().lower() == target_low
                ]
        for pat in self.filtered_patterns:
            item = QtWidgets.QListWidgetItem(pat.get("summary", str(pat.get("type", "Pattern"))))
            item.setToolTip(pat.get("detail", ""))
            self.pattern_list.addItem(item)
        cnt = len(self.filtered_patterns)
        for s_attr, l_attr, prefix in [
            ("hunt_progress_slider", "lbl_hunt_prog", "Hunt Sweep"),
            ("hunt_user_scrub", "lbl_hunt_user", "Sweep Hunt Scrub")
        ]:
            if hasattr(self, s_attr):
                sl = getattr(self, s_attr)
                sl.blockSignals(True)
                sl.setRange(0, max(0, cnt - 1))
                sl.setValue(0)
                sl.blockSignals(False)
            if hasattr(self, l_attr):
                getattr(self, l_attr).setText(f"{prefix}: {1 if cnt > 0 else 0} / {cnt}")
        if cnt == 0:
            msg = "Press 'Hunt' to scan loaded primes for patterns." if not pats else f"No patterns found in '{cat_clean}'."
            self.pattern_list.addItem(QtWidgets.QListWidgetItem(msg))

        _mo_cat_end = (category if category is not None else (self.pat_filter.currentText() if hasattr(self, "pat_filter") else "")).strip()
        if (not getattr(self, "filtered_patterns", None)) and ("montgomery" in _mo_cat_end.lower() or "odlyzko" in _mo_cat_end.lower() or "pair correlation" in _mo_cat_end.lower()):
            _d_end = getattr(self, "data", None)
            _p_end = _d_end.get("primes") if isinstance(_d_end, dict) else getattr(_d_end, "primes", None)
            if _p_end is None:
                _p_end = getattr(self, "primes", None)
            if _p_end is not None and len(_p_end) >= 4:
                _mo_final = _compute_montgomery_odlyzko_r2(_p_end, max_items=80)
                if _mo_final:
                    for _x_mo in _mo_final:
                        _x_mo["category"] = _mo_cat_end
                    self.filtered_patterns = list(_mo_final)
                    _hp_ex = getattr(self, "hunted_patterns", None)
                    _hp_new = [x for x in (_hp_ex if _hp_ex is not None else []) if not (isinstance(x, dict) and ("montgomery" in (x.get("category") or "").lower() or "odlyzko" in (x.get("category") or "").lower()))]
                    _hp_new.extend(_mo_final)
                    self.hunted_patterns = _hp_new
                    self.pattern_list.blockSignals(True)
                    self.pattern_list.clear()
                    for _idx_i, _pat_i in enumerate(_mo_final, 1):
                        _sc_i = _pat_i.get("score", 90)
                        _sm_i = _pat_i.get("summary") or _pat_i.get("type") or "Montgomery-Odlyzko R_2(x)"
                        self.pattern_list.addItem(f"[{_idx_i}] ({_sc_i}) {_sm_i}")
                    self.pattern_list.blockSignals(False)
                    if hasattr(self, "hunt_slider"):
                        self.hunt_slider.blockSignals(True)
                        self.hunt_slider.setRange(0, max(0, len(_mo_final) - 1))
                        self.hunt_slider.setValue(0)
                        self.hunt_slider.blockSignals(False)
                    if hasattr(self, "lbl_hunt_scrub"):
                        self.lbl_hunt_scrub.setText(f"Hunt Sweep: 1 / {len(_mo_final)}")

    def _on_pattern_selected(self, item=None):
        row = self.pattern_list.currentRow() if item is None else self.pattern_list.row(item)
        pats = getattr(self, "filtered_patterns", None) or []
        if row < 0 or row >= len(pats):
            return

        pat = pats[row]
        members = [int(x) for x in pat.get("members", [])]
        self.pattern_members = members
        self.pinned_idx = None

        for s_attr, l_attr, prefix in [
            ("hunt_progress_slider", "lbl_hunt_prog", "Hunt Sweep"),
            ("hunt_user_scrub", "lbl_hunt_user", "Sweep Hunt Scrub")
        ]:
            if hasattr(self, s_attr):
                sl = getattr(self, s_attr)
                sl.blockSignals(True)
                sl.setRange(0, max(0, len(pats) - 1))
                sl.setValue(row)
                sl.blockSignals(False)
            if hasattr(self, l_attr):
                getattr(self, l_attr).setText(f"{prefix}: {row + 1} / {len(pats)}")

        # Unified View-Independent Prime-Specific Acoustic Chord (identical to Play Chord across all views)
        p_to_idx = self.data.get("p_to_idx", {}) if getattr(self, "data", None) else {}
        chord_label, n_info = describe_musical_cluster(
            members,
            self.data.get("phi", []) if getattr(self, "data", None) else None,
            self.data.get("p_to_idx", {}) if getattr(self, "data", None) else None,
        )

        notes_block = "\n".join(
            f"  * p={p if len(str(p))<=18 else str(p)[:8]+'...'+str(p)[-8:]} -> {note} ({freq:.2f} Hz | MIDI {midi})"
            for p, note, freq, midi in n_info
        ) if n_info else "  * Base Resonance 440.00 Hz (A4)"

        if getattr(self, "data", None) and members and members[0] in p_to_idx:
            try:
                self._update_gue_for_prime(p_to_idx[members[0]], "HUNT")
            except Exception:
                pass

        struct_name = name_constellation_structure(members) if "name_constellation_structure" in globals() else pat.get("type", "Pattern")
        info_res = describe_pattern_meaning_and_physics(pat, getattr(self, 'data', None))
        meaning_txt = info_res[0] if len(info_res) > 0 else ""
        phys_exp_txt = info_res[1] if len(info_res) > 1 else ""
        invar_txt = info_res[2] if len(info_res) > 2 else (info_res[1] if len(info_res) > 1 else "")
        edges_src = dict(self.data.get("edges_by_type", {})) if getattr(self, "data", None) else {}
        if len(members) >= 2:
            seq_pairs = [(members[i], members[i + 1]) for i in range(len(members) - 1)]
            edges_src.setdefault("Pattern Coherence Link", []).extend(seq_pairs)
        q_ent_block = self._compute_cluster_quantum_metrics(sorted(set(members)), edges_src)

        self.info_panel.setText(self._format_dossier_spacing_and_order(
            f"=== DISCOVERED COHERENCE PATTERN [{row + 1} / {len(pats)}] ===\n"
            f"Category: {pat.get('category', 'General')}\n"
            f"Topology (Pattern Type): {pat.get('type', 'Pattern')}\n"
            f"Coherence Score: {pat.get('score', 0)}\n"
            f"Summary: {get_brief_pattern_description(pat)}\n\n"
            f"{pat.get('detail', '')}\n\n"
            f"PATTERN TYPE MEANING:\n{describe_pattern_meaning_and_physics(pat, getattr(self, 'data', None))[0]}\n\n"
            f"{get_category_equation_paragraph(pat)}\n\n"
            f"PHYSICS EXPLANATION:\n{get_category_physics_paragraph(pat)}\n\n"
            f"PRIME-SPECIFIC IDENTITY & PAIRING:\n{invar_txt}\n"
            f"{q_ent_block}\n"
            f"ACOUSTIC / HARMONIC CHORD ({chord_label}):\n{notes_block}\n\n"
            f"Press Hunt to return to main screen."
        ))
        self.status_lbl.setText(f"Pattern [{row + 1}/{len(pats)}]: {pat.get('type', 'Pattern')} | {chord_label}")

        if self._is_audio_active() and n_info:
            play_prime_notes_async(n_info, is_enabled_fn=self._is_audio_active)
        elif not self._is_audio_active():
            stop_prime_audio_immediately()

        if getattr(self, "_in_hunt_sweep_step", False):
            self._update_hunt_overlay_fast()
        else:
            self.redraw()



    def _is_audio_active(self):
        audio_on = bool(getattr(self, 'audio_enabled', False)) or (
            hasattr(self, 'chk_hunt_music') and self.chk_hunt_music is not None and self.chk_hunt_music.isChecked()
        )
        sweep_on = bool(
            hasattr(self, 'hunt_sweep_timer') and self.hunt_sweep_timer is not None and self.hunt_sweep_timer.isActive()
        )
        return audio_on and sweep_on

    def _toggle_hunt_sweep(self):
        if not hasattr(self, "hunt_sweep_timer") or self.hunt_sweep_timer is None:
            self.hunt_sweep_timer = QtCore.QTimer(self)
            self.hunt_sweep_timer.timeout.connect(self._step_hunt_sweep)

        if self.hunt_sweep_timer.isActive():
            self.hunt_sweep_timer.stop()
            stop_prime_audio_immediately()
            if hasattr(self, "btn_hunt_sweep"):
                self.btn_hunt_sweep.setText("Sweep Hunt")
            self.status_lbl.setText("Discovered Coherence Sweep paused.")
            return

        if not getattr(self, "filtered_patterns", None):
            self.run_pattern_hunt()

        if not getattr(self, "filtered_patterns", None):
            self.status_lbl.setText("No patterns available to sweep.")
            return

        if hasattr(self, "btn_hunt_sweep"):
            self.btn_hunt_sweep.setText("Stop Sweep")
        self.hunt_sweep_timer.start(950)
        self._step_hunt_sweep()

    def _update_hunt_overlay_fast(self):
        if not getattr(self, "data", None):
            return
        mode = self.view_combo.currentText()
        pts = self.data["views"][mode]
        if getattr(self, "enable_3d_all", False) and len(pts) > 0:
            pts, _ = self._apply_3d_transform(pts, mode)
        p_to_idx = self.data.get("p_to_idx", {})
        m_idx = [p_to_idx[m] for m in (self.pattern_members or []) if m in p_to_idx]

        for attr in ("_hunt_rim_item", "_hunt_curve_item", "_hunt_halo_item", "_hunt_core_item"):
            old_it = getattr(self, attr, None)
            if old_it is not None:
                try:
                    self.plot.removeItem(old_it)
                except Exception:
                    pass
                setattr(self, attr, None)

        if not m_idx:
            return

        if len(m_idx) >= 2:
            p_rim = pg.PlotCurveItem(pts[m_idx, 0], pts[m_idx, 1], pen=pg.mkPen((255, 255, 255, 220), width=6.5))
            p_rim.setZValue(78)
            self.plot.addItem(p_rim)
            self._hunt_rim_item = p_rim

            p_curve = pg.PlotCurveItem(pts[m_idx, 0], pts[m_idx, 1], pen=pg.mkPen((2, 4, 10, 255), width=4.0))
            p_curve.setZValue(79)
            self.plot.addItem(p_curve)
            self._hunt_curve_item = p_curve

        phl_halo = pg.ScatterPlotItem(pos=pts[m_idx], size=28, brush=pg.mkBrush(255, 255, 255, 70), pen=pg.mkPen("#ffffff", width=2.0), pxMode=True)
        phl_halo.setZValue(80)
        self.plot.addItem(phl_halo)
        self._hunt_halo_item = phl_halo

        phl = pg.ScatterPlotItem(pos=pts[m_idx], size=20, brush=pg.mkBrush(2, 4, 10, 255), pen=pg.mkPen("#f8fafc", width=2.6), pxMode=True)
        phl.setZValue(81)
        self.plot.addItem(phl)
        self._hunt_core_item = phl

    def _step_hunt_sweep(self):
        pats = getattr(self, "filtered_patterns", None) or []
        cnt = len(pats)
        if cnt == 0:
            if hasattr(self, "hunt_sweep_timer") and self.hunt_sweep_timer.isActive():
                self.hunt_sweep_timer.stop()
                stop_prime_audio_immediately()
            if hasattr(self, "btn_hunt_sweep"):
                self.btn_hunt_sweep.setText("Sweep Hunt")
            return

        cur = self.pattern_list.currentRow()
        nxt = 0 if (cur < 0 or cur + 1 >= cnt) else cur + 1

        self.pattern_list.blockSignals(True)
        self.pattern_list.setCurrentRow(nxt)
        self.pattern_list.blockSignals(False)

        item = self.pattern_list.item(nxt)
        if item is not None:
            self.pattern_list.scrollToItem(item)
            self._in_hunt_sweep_step = True
            try:
                self._on_pattern_selected(item)
            except Exception:
                self.pattern_members = pats[nxt].get("members", [])
                self._update_hunt_overlay_fast()
            finally:
                self._in_hunt_sweep_step = False

        if hasattr(self, "hunt_progress_slider"):
            self.hunt_progress_slider.blockSignals(True)
            self.hunt_progress_slider.setRange(0, max(0, cnt - 1))
            self.hunt_progress_slider.setValue(nxt)
            self.hunt_progress_slider.blockSignals(False)
        if hasattr(self, "lbl_hunt_prog"):
            self.lbl_hunt_prog.setText(f"Hunt Sweep: {nxt + 1} / {cnt}")
        if hasattr(self, "hunt_user_scrub"): self.hunt_user_scrub.blockSignals(True); self.hunt_user_scrub.setRange(0, max(0, cnt - 1)); self.hunt_user_scrub.setValue(nxt); self.hunt_user_scrub.blockSignals(False); self.lbl_hunt_user.setText(f"Sweep Hunt Scrub: {nxt + 1} / {cnt}")

        pat = pats[nxt]
        self.status_lbl.setText(f"Sweeping Pattern [{nxt + 1}/{cnt}]: {pat.get('type', 'Pattern')}")

    def run_pattern_hunt(self):
        try:
            if not getattr(self, "data", None) or not self.data.get("primes"):
                self._reload_with_db_and_baseline()
            primes = self.data.get("primes", []) if getattr(self, "data", None) else []
            if not primes:
                self.status_lbl.setText("Hunt: No primes loaded.")
                return

            self.status_lbl.setText(f"Hunting patterns across {len(primes):,} primes...")
            QtWidgets.QApplication.processEvents()

            pats = hunt_prime_patterns(primes)
            if not isinstance(pats, list) or len(pats) == 0:
                pats = [{
                    "category": "Select Primes",
                    "type": f"Prime {p}",
                    "score": 50,
                    "members": [p],
                    "summary": f"[Prime] {p}",
                    "detail": f"Prime: {p}"
                } for p in primes[:500]]

            self.hunted_patterns = pats
            self._sync_category_dropdown()
            if hasattr(self, "pat_filter"):
                self.pat_filter.blockSignals(True)
                self.pat_filter.setCurrentIndex(0)
                self.pat_filter.blockSignals(False)

            self._apply_pattern_filter("All Categories")
            cnt = len(self.filtered_patterns)

            if cnt > 0:
                self.pattern_list.setCurrentRow(0)
                first_item = self.pattern_list.item(0)
                if first_item is not None:
                    try:
                        self._on_pattern_selected(first_item)
                    except Exception:
                        self.pattern_members = self.filtered_patterns[0].get("members", [])
                        self.redraw()

            cat_counts = Counter(p.get("category", "Other") for p in self.hunted_patterns)
            cat_summary = "\n".join(f"  * {k}: {v:,}" for k, v in sorted(cat_counts.items(), key=lambda x: -x[1]))
            self.info_panel.setText(
                f"COHERENCE HUNT COMPLETE — {len(self.hunted_patterns):,} PATTERNS FOUND!\n"
                f"Active Primes Scanned: {len(primes):,}\n\n"
                f"Breakdown by Category:\n{cat_summary}\n\n"
                f"Top pattern highlighted on the globe."
            )
            self.status_lbl.setText(f"Hunt complete: {len(self.hunted_patterns):,} patterns ready.")
        except Exception as ex:
            self.info_panel.setText(f"HUNT ERROR:\n{ex}")
            self.status_lbl.setText(f"Hunt error: {ex}")


    def _legacy_ops(self, *args):
        row = self.pattern_list.row(item)
        if 0 <= row < len(self.filtered_patterns):
            pat = self.filtered_patterns[row]
            self.pattern_members = pat["members"]
        if pat.get("members") and pat["members"][0] in self.data["p_to_idx"]:
            self._update_gue_for_prime(self.data["p_to_idx"][pat["members"][0]], "HUNT")
            self.pinned_idx = None
            self.info_panel.setText(pat["detail"])
            self.redraw()
            if self.chk_auto_zoom.isChecked():
                p_to_idx = self.data["p_to_idx"]
                m_idx = [p_to_idx[m] for m in self.pattern_members if m in p_to_idx]
                if m_idx:
                    pts = self.data["views"][self.view_combo.currentText()][m_idx]
                    xmin, ymin = pts.min(axis=0)
                    xmax, ymax = pts.max(axis=0)
                    pad = max(0.06, 0.25 * max(xmax - xmin, ymax - ymin))
                    self.plot.setXRange(xmin - pad, xmax + pad)
                    self.plot.setYRange(ymin - pad, ymax + pad)

    def _animate_prp_ignition(self, candidates, source_tag):
        if not candidates:
            msg = "PRP SCAN COMPLETE:\nNo valid integer candidates found."
            self.info_panel.setText(msg)
            if hasattr(self, "prp_results_box"):
                self.prp_results_box.setText(msg)
            return

        if hasattr(self, "chk_isolated"):
            self.chk_isolated.setChecked(True)
        if hasattr(self, "class_filter"):
            self.class_filter.setCurrentText("All Primes & Bridges")
        self.reset_zoom()
        QtWidgets.QApplication.processEvents()

        existing = set(self.data["primes"])
        self._prp_existing_snapshot = set(existing)
        smap = {p: list(v) for p, v in self.data["source_map"].items()}
        found_prps = []
        prp_notes = {}
        rejected_cnt = 0
        rejected_details = []
        added = 0
        total_c = len(candidates)

        globals()['_PRP_ABORT_FLAG'] = False
        if '_prp_scanner' in globals():
            _prp_scanner._PRP_ABORT_FLAG = False
            _prp_scanner._ACTIVE_PRP_PROC = None
        self._prp_abort_requested = False
        if hasattr(self, "btn_stop_prp"):
            self.btn_stop_prp.setEnabled(True)
        if hasattr(self, "btn_prp"):
            self.btn_prp.setEnabled(False)
        if hasattr(self, "prp_results_box"):
            self.prp_results_box.setText(f"VERIFYING {total_c:,} CANDIDATE(S)... (Click 'Stop PRP' anytime to abort)\nSource: {source_tag}")

        import time as _t_eta
        # Precompute exact O(D^2 * log2(D)) work units for every candidate in queue
        cand_digs_list = [_prime_digit_count(c) for c in candidates]
        cand_work_list = [_fft_work_units(d) for d in cand_digs_list]
        suffix_work = [0.0] * (total_c + 1)
        for _k in range(total_c - 1, -1, -1):
            suffix_work[_k] = suffix_work[_k + 1] + cand_work_list[_k]
        # Calibrated GWNUM / PFGW64 / PRST AVX2 FFT throughput (~2.4e11 D^2*log2(D) units/sec on x86_64; ~48h / ~2 days for 41M digits)
        has_fft_exe = bool(_find_fft_prover())
        default_rate = 2.4e11 if has_fft_exe else 1.8e8
        if float(getattr(self, "_fft_work_rate", 0.0)) < 1e10 and has_fft_exe:
            self._fft_work_rate = default_rate
        else:
            self._fft_work_rate = float(getattr(self, "_fft_work_rate", default_rate))

        step_mod = 1 if total_c <= 80 else 15
        for idx_c, cand in enumerate(candidates):
            if getattr(self, "_prp_abort_requested", False) or globals().get("_PRP_ABORT_FLAG", False):
                break
            cand_lbl = _prime_short_label(cand) if hasattr(cand, "exact_digits") else (str(cand) if len(str(cand)) <= 32 else str(cand)[:14] + "..." + str(cand)[-14:])
            cand_digs = cand_digs_list[idx_c]
            cur_work = cand_work_list[idx_c]
            future_work = suffix_work[idx_c + 1]
            t_cand_start = _t_eta.monotonic()

            def _render_live_prp_status(sub_msg):
                elapsed_c = max(0.0, _t_eta.monotonic() - t_cand_start)
                msg_s = str(sub_msg)
                # Parse either '42.5%' or 'bit/step X of Y' / 'X/Y' from live pfgw64 / prst output
                frac_done = None
                pct_m = re.search(r"(\d+(?:\.\d+)?)\s*%", msg_s)
                if pct_m and float(pct_m.group(1)) >= 0.2:
                    frac_done = min(0.995, float(pct_m.group(1)) / 100.0)
                else:
                    step_m = re.search(r"(?:bit|step|iter(?:ation)?)\s*(\d+)\s*(?:/|of)\s*(\d+)", msg_s, re.IGNORECASE)
                    if step_m:
                        num_s, den_s = float(step_m.group(1)), float(step_m.group(2))
                        if den_s > 1000.0 and 0.002 <= (num_s / den_s) <= 0.995:
                            frac_done = num_s / den_s

                if frac_done is not None and elapsed_c >= 0.8:
                    est_total_c = elapsed_c / frac_done
                    rem_cur = max(0.0, est_total_c - elapsed_c)
                    if cur_work > 1e6:
                        self._fft_work_rate = (cur_work * frac_done) / elapsed_c
                else:
                    est_total_c = cur_work / max(self._fft_work_rate, 1.0)
                    if elapsed_c > 0.85 * est_total_c and cur_work > 1e6:
                        est_total_c = elapsed_c * 1.18
                        self._fft_work_rate = cur_work / est_total_c
                    rem_cur = max(0.0, est_total_c - elapsed_c)

                rem_queue = rem_cur + (future_work / max(self._fft_work_rate, 1.0))
                cur_eta_str = _format_duration_human(rem_cur)
                all_eta_str = _format_duration_human(rem_queue)

                start_rank = max(1, len(found_prps) - 7)
                live_lines = "\n".join(
                    f"  #{rank}: {_prime_short_label(x) if hasattr(x, 'exact_digits') else (str(x) if len(str(x)) <= 28 else str(x)[:12] + '...' + str(x)[-12:])} ({_prime_digit_count(x):,}d) — {prp_notes.get(x, 'PRP')}"
                    for rank, x in enumerate(found_prps[-8:], start=start_rank)
                )
                self.status_lbl.setText(f"PRP [{idx_c+1:,}/{total_c:,}] | Prime ETC: {cur_eta_str} | Queue ETC: {all_eta_str}")
                if hasattr(self, "prp_results_box"):
                    self.prp_results_box.setText(
                        f"SCANNING [{idx_c+1:,}/{total_c:,}] | VERIFIED PRPs: {len(found_prps):,} | COMPOSITE: {rejected_cnt:,}\n"
                        f"ETC (This Prime): {cur_eta_str}  |  ETC (Full Queue): {all_eta_str}\n"
                        f"Active: {cand_lbl} ({cand_digs:,}d) -> {sub_msg}\n{live_lines}"
                    )
                    sb_v = self.prp_results_box.verticalScrollBar()
                    if sb_v is not None:
                        sb_v.setValue(sb_v.maximum())

            if idx_c % step_mod == 0 or idx_c == total_c - 1 or hasattr(cand, "exact_digits"):
                _render_live_prp_status("Testing primality...")
                QtWidgets.QApplication.processEvents()

            is_prp, status_note = verify_prp_candidate(cand, live_cb=_render_live_prp_status)
            dt_cand = _t_eta.monotonic() - t_cand_start
            if dt_cand >= 0.35 and cur_work > 1e6:
                measured_rate = cur_work / dt_cand
                self._fft_work_rate = 0.7 * self._fft_work_rate + 0.3 * measured_rate

            if is_prp:
                found_prps.append(cand)
                prp_notes[cand] = status_note
                if cand not in existing:
                    existing.add(cand)
                    added += 1
                tag_full = f"{source_tag} [{status_note}]"
                if tag_full not in smap.setdefault(cand, []):
                    smap[cand].append(tag_full)
            else:
                rejected_cnt += 1
                rejected_details.append(f"{cand_lbl}: {status_note}")

            if idx_c % step_mod == 0 or idx_c == total_c - 1:
                self.status_lbl.setText(f"PRP Verify [{idx_c+1:,}/{total_c:,}] — {len(found_prps):,} PRP(s), {rejected_cnt:,} composite")
                if hasattr(self, "prp_results_box"):
                    start_rank = max(1, len(found_prps) - 7)
                    live_lines = "\n".join(
                        f"  #{rank}: {_prime_short_label(x) if hasattr(x, 'exact_digits') else (str(x) if len(str(x)) <= 28 else str(x)[:12] + '...' + str(x)[-12:])} ({_prime_digit_count(x):,}d) — {prp_notes.get(x, 'PRP')}"
                        for rank, x in enumerate(found_prps[-8:], start=start_rank)
                    )
                    self.prp_results_box.setText(
                        f"VERIFYING [{idx_c+1:,}/{total_c:,}] | VERIFIED PRPs: {len(found_prps):,} | COMPOSITE: {rejected_cnt:,}\n"
                        f"Current: {cand_lbl} ({cand_digs:,}d) -> {status_note}\n{live_lines}"
                    )
                QtWidgets.QApplication.processEvents()

        self._active_prp_live_cb = None
        if hasattr(self, "_prp_countdown_timer"):
            self._prp_countdown_timer.stop()
        self.last_prp_results = list(found_prps)
        self.last_prp_source = str(source_tag)

        if hasattr(self, "btn_stop_prp"): self.btn_stop_prp.setEnabled(False)
        if hasattr(self, "btn_prp"): self.btn_prp.setEnabled(True)
        if not found_prps:
            rej_preview = "\n".join(f"  - {r}" for r in rejected_details[:15])
            msg = f"PRP SCAN COMPLETE:\nTested {total_c:,} candidate(s) — 0 PRPs verified ({rejected_cnt:,} rejected):\n{rej_preview}"
            self.status_lbl.setText(f"PRP Scan complete: 0 PRPs in {total_c:,} candidates.")
            self.info_panel.setText(msg)
            if hasattr(self, "prp_results_box"):
                self.prp_results_box.setText(msg)
            return

        # Re-analyze once with all verified PRPs merged and light up beacons on the sphere
        merged_primes = sorted(existing)
        self.data = analyze_primes(merged_primes, smap, n_zeros=self.zero_slider.value())
        self.prp_beacons = list(dict.fromkeys(getattr(self, "prp_beacons", []) + found_prps))
        self.pinned_idx = self.data["p_to_idx"][found_prps[-1]]
        self.pattern_members = []
        self._write_prp_csv_file(os.path.join(BASE_DIR, "prp_scan_results_latest.csv"), found_prps, str(source_tag))
        self.redraw()

        self.status_lbl.setText(f"PRP Verification Complete: {len(found_prps):,} verified ({added:,} new), {rejected_cnt:,} composite")
        prp_preview = "\n".join(
            f"  #{rank}: {_prime_short_label(p) if hasattr(p, 'exact_digits') else (str(p) if len(str(p)) <= 40 else str(p)[:16] + '...' + str(p)[-16:])} ({_prime_digit_count(p):,}d, mod30={int(p)%30}) [{prp_notes.get(p, 'VERIFIED PRP')}]"
            for rank, p in enumerate(found_prps, start=1)
        )
        if hasattr(self, "prp_results_box"):
            self.prp_results_box.setText(
                f"PRP VERIFIED: {len(found_prps):,} PRP(s) ({added:,} NEW) | {rejected_cnt:,} Composite\n{prp_preview}"
            )
        self._last_prp_dossier_text = (
            f"PRP VERIFICATION COMPLETE: {len(found_prps):,} VERIFIED PRP(S) LIT UP! (Auto-saved CSV)\n"
            f"Source: {source_tag} | Tested: {total_c:,} | Verified: {len(found_prps):,} | Composite Rejected: {rejected_cnt:,}\n\n"
            f"Verified PRPs (Click any #rank line below to zoom & pin on 3D sphere):\n{prp_preview}\n\n" +
            self._format_prime_summary(self.pinned_idx, short=False)
        )
        self.info_panel.setText(self._last_prp_dossier_text)
        self.pinned_idx = None
        if hasattr(self, "btn_stop_prp"): self.btn_stop_prp.setEnabled(False)
        if hasattr(self, "btn_prp"): self.btn_prp.setEnabled(True)

    def _match_prp_from_line(self, line_txt):
        if not line_txt:
            return None
        m = re.match(r"^#(\d+)\s*:", line_txt.strip())
        if not m:
            return None
        rank_idx = int(m.group(1)) - 1
        prps = list(getattr(self, "last_prp_results", []) or [])
        if 0 <= rank_idx < len(prps):
            return prps[rank_idx]
        return None

    def _focus_and_pin_prp(self, target_prp):
        if not getattr(self, "data", None) or "p_to_idx" not in self.data:
            return
        p_to_idx = self.data["p_to_idx"]
        idx = p_to_idx.get(target_prp)
        if idx is None:
            for k_p, v_i in p_to_idx.items():
                if int(k_p) == int(target_prp):
                    idx = v_i
                    break
        if idx is None:
            return

        self.pinned_idx = idx
        self.prp_beacons = list(dict.fromkeys(list(getattr(self, "prp_beacons", []) or []) + [target_prp]))
        self._update_gue_for_prime(idx, "PINNED PRP")

        if getattr(self, "enable_3d_all", False):
            n_tot = max(len(self.data["primes"]), 1)
            pts_base = self.data["views"][self.view_combo.currentText()]
            bx, by = float(pts_base[idx, 0]), float(pts_base[idx, 1])
            u_idx = (idx + 0.5) / n_tot
            y0 = 1.0 - 2.0 * u_idx
            r_ring = math.sqrt(max(0.0, 1.0 - y0 * y0))
            th0 = math.atan2(by, bx)
            x0 = r_ring * math.cos(th0)
            z0 = r_ring * math.sin(th0)
            self.globe_yaw = -math.atan2(x0, z0)
            self.globe_pitch = -math.atan2(y0, r_ring)

        self.redraw()

        drawn = getattr(self, "_last_drawn_pts", None)
        if drawn is not None and idx < len(drawn) and np.all(np.isfinite(drawn[idx])):
            x, y = float(drawn[idx, 0]), float(drawn[idx, 1])
        else:
            pts = self.data["views"][self.view_combo.currentText()]
            x, y = float(pts[idx, 0]), float(pts[idx, 1])

        self.plot.setXRange(x - 0.14, x + 0.14, padding=0.0)
        self.plot.setYRange(y - 0.14, y + 0.14, padding=0.0)

        p_lbl = _prime_short_label(target_prp) if hasattr(target_prp, "exact_digits") else str(target_prp)
        if hasattr(self, "status_lbl"):
            self.status_lbl.setText(f"Zoomed & Pinned PRP: {p_lbl} (Click bottom-left PRP box to return to PRP list)")
        self.info_panel.setText(
            f"ZOOMED & PINNED VERIFIED PRP (Click bottom-left PRP box to return to PRP list):\n"
            + self._format_prime_summary(idx, short=False)
        )

    def _restore_prp_dossier_view(self):
        prps = list(getattr(self, "last_prp_results", []) or [])
        saved_txt = getattr(self, "_last_prp_dossier_text", None)
        if prps and getattr(self, "data", None) and "p_to_idx" in self.data:
            self.prp_beacons = list(dict.fromkeys(list(getattr(self, "prp_beacons", []) or []) + prps))
            self.pattern_members = []
            self.pinned_idx = None
            self.redraw()
        if saved_txt and getattr(self, "info_panel", None) is not None:
            self.info_panel.setText(saved_txt)
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText(f"Restored PRP Dossier ({len(prps):,} verified PRP(s) lit on sphere).")
        elif getattr(self, "prp_results_box", None) is not None and getattr(self, "info_panel", None) is not None:
            box_txt = self.prp_results_box.toPlainText().strip()
            if box_txt:
                self.info_panel.setText(box_txt)

    def _stop_prp_scan(self):
        self._prp_abort_requested = True
        globals()['_PRP_ABORT_FLAG'] = True
        procs = [globals().get('_ACTIVE_PRP_PROC')]
        if '_prp_scanner' in globals():
            _prp_scanner._PRP_ABORT_FLAG = True
            procs.append(getattr(_prp_scanner, '_ACTIVE_PRP_PROC', None))
        for proc in procs:
            if proc is not None:
                try:
                    if os.name == 'nt' and getattr(proc, 'pid', None):
                        subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True)
                    proc.kill()
                except Exception:
                    pass
        if '_prp_scanner' in globals():
            _prp_scanner._ACTIVE_PRP_PROC = None
        if hasattr(self, "btn_stop_prp"):
            self.btn_stop_prp.setEnabled(False)
        if hasattr(self, "btn_prp"):
            self.btn_prp.setEnabled(True)
        self._active_prp_live_cb = None
        if hasattr(self, "_prp_countdown_timer"):
            self._prp_countdown_timer.stop()
        if hasattr(self, "status_lbl"):
            self.status_lbl.setText("PRP Scan aborted by user.")
        if hasattr(self, "prp_results_box"):
            self.prp_results_box.append("\n[STOPPED] PRP / PFGW64 scan aborted by user.")

    def run_manuscript_eq_scan(self):
        if not self.data:
            return
        try:
            mode_name = self.eq_scan_combo.currentText()
            cands = generate_manuscript_candidates(mode_name, self.data["primes"])
            self._animate_prp_ignition(cands, mode_name)
        except Exception as exc:
            traceback.print_exc()
            QtWidgets.QMessageBox.warning(self, "Equation Scan Notice", str(exc))

    def run_prp_probe(self, force_file_merge=False):
        if not self.data:
            return
        try:
            raw = self.prp_input.text().strip()
            candidates = []
            source_tag = "Live PRP Scanner"

            if force_file_merge or not raw:
                paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
                    self, "Select Candidate File(s) to PRP Scan & Merge", BASE_DIR,
                    "Candidate & Data Files (*.txt *.csv *.in *.out *.log);;All Files (*.*)",
                    options=(getattr(QtWidgets.QFileDialog, 'DontUseNativeDialog', None) or QtWidgets.QFileDialog.Option.DontUseNativeDialog)
                )
                if not paths:
                    return
                expr_re = re.compile(r"(\d+)\s*\*\s*(\d+)\s*\^\s*(\d+)\s*([+-])\s*(\d+)(?!\s*\^)")
                seen_c = set()
                for fp in paths:
                    with open(fp, "r", encoding="utf-8-sig", errors="ignore") as f:
                        for line in f:
                            if len(candidates) >= 15000:
                                break
                            s = line.strip()
                            if not s or s.startswith("#"):
                                continue
                            mc = re.search(r"(\d+)\s*\*\s*10\s*\^\s*(\d+)\s*\+\s*2\s*\^\s*(\d+)\s*-\s*1", s)
                            if mc:
                                a_v, d_v, q_v = int(mc.group(1)), int(mc.group(2)), int(mc.group(3))
                                _mp = _make_megaprime_from_concat(a_v, d_v, q_v, f"{a_v} || M_{q_v}")
                                if _mp not in seen_c:
                                    seen_c.add(_mp)
                                    candidates.append(_mp)
                                continue
                            if "||" in s and "M_" in s:
                                if "COMPOSITE" in s.upper():
                                    continue
                                mm = re.search(r"(\d+)\s*\|\|\s*M_(\d+)", s)
                                if mm:
                                    a_v, q_v = int(mm.group(1)), int(mm.group(2))
                                    d_v = int(q_v * 0.3010299956639812) + 1
                                    _mp = _make_megaprime_from_concat(a_v, d_v, q_v, f"{a_v} || M_{q_v}")
                                    if _mp not in seen_c:
                                        seen_c.add(_mp)
                                        candidates.append(_mp)
                                    continue
                            m = expr_re.search(s)
                            if m:
                                k, b, exp, sign, c = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4), int(m.group(5))
                                if 3000 < exp <= 4000000000 and b <= 10000 and k <= 10000000:
                                    sc_val = c if sign == '+' else -c
                                    if all((k * pow(b, exp, q) + sc_val) % q != 0 for q in _TRIAL_PRIMES_10K[:200]):
                                        _mp = _make_megaprime_from_expr(k, b, exp, sc_val, f'{k}*{b}^{exp}{sign}{c}')
                                        if _mp not in seen_c: seen_c.add(_mp); candidates.append(_mp)
                                elif 1 <= exp <= 3000 and b <= 1000 and k <= 1000000:
                                    val = k * pow(b, exp) + (c if sign == "+" else -c)
                                    if val > 2 and val not in seen_c:
                                        seen_c.add(val)
                                        candidates.append(val)
                                continue
                            if s.isdigit() and 3000 < len(s) <= 1000000000 and s[-1] in ("1", "3", "7", "9"):
                                _mp = _make_megaprime_from_digits(s)
                                if _mp not in seen_c: seen_c.add(_mp); candidates.append(_mp)
                                continue
                            for tok in re.findall(r"\b\d{1,1000000000}\b", s):
                                if len(tok) > 3000:
                                    if tok[-1] in ("1", "3", "7", "9"):
                                        _mp = _make_megaprime_from_digits(tok)
                                        if _mp not in seen_c: seen_c.add(_mp); candidates.append(_mp)
                                    continue
                                val = int(tok)
                                if val > 2 and val not in seen_c:
                                    seen_c.add(val)
                                    candidates.append(val)
                                    if len(candidates) >= 15000:
                                        break
                fnames = ", ".join(os.path.basename(p) for p in paths[:2])
                source_tag = f"PRP Merge: {fnames}"
                self.files = list(dict.fromkeys(self.files + list(paths)))
                self.files_box.setText("\n".join(f"• {os.path.basename(f)}" for f in self.files))
            else:
                expr_m = re.match(r"^(\d+)\s*\*\s*(\d+)\s*\^\s*(\d+)\s*([+-])\s*(\d+)$", raw)
                if expr_m:
                    k, b, exp, sign, c = int(expr_m.group(1)), int(expr_m.group(2)), int(expr_m.group(3)), expr_m.group(4), int(expr_m.group(5))
                    for delta_e in range(-8, 9):
                        e2 = exp + delta_e
                        if 1 <= e2 <= 3000:
                            val = k * pow(b, e2) + (c if sign == "+" else -c)
                            if val > 2:
                                candidates.append(val)
                elif raw.isdigit():
                    base = int(raw)
                    start = base if base % 2 == 1 else base + 1
                    candidates = [start + 2 * i for i in range(150)]
                else:
                    QtWidgets.QMessageBox.information(
                        self, "PRP Scanner Input",
                        "Click 'PRP Open & Merge' to select files, or enter an integer / k*b^n+c expression."
                    )
                    return

            self._animate_prp_ignition(candidates, source_tag)
        except Exception as exc:
            traceback.print_exc()
            QtWidgets.QMessageBox.warning(self, "PRP Scan Notice", f"Scan error: {exc}")
    def _write_prp_csv_file(self, out_path, prp_list, source_tag):
        existing_before = getattr(self, "_prp_existing_snapshot", set())
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Prime_or_Label", "Digits", "Status", "Mod30_Slot", "Quadratic_Class", "ln_p", "Source"])
            for p in prp_list:
                iv = int(p)
                digs = _prime_digit_count(p)
                lbl = _prime_short_label(p) if hasattr(p, "exact_digits") else str(p)
                status = "Existing" if p in existing_before else "NEW"
                m30 = iv % 30
                qcls = "Pythagorean (4k+1)" if iv % 4 == 1 else ("Eisenstein (4k+3)" if iv % 4 == 3 else "Even (2)")
                w.writerow([lbl, digs, status, m30, qcls, f"{_safe_log(p):.10f}", source_tag])

    def export_prp_csv(self):
        prp_list = list(getattr(self, "last_prp_results", []) or [])
        if not prp_list:
            QtWidgets.QMessageBox.information(self, "Export PRP CSV", "Run 'Scan PRPs' first to generate PRP results.")
            return
        default_file = os.path.join(BASE_DIR, "prp_discovered_results.csv")
        out_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save Discovered PRP Results CSV", default_file, "CSV Files (*.csv);;All Files (*.*)",
            options=(getattr(QtWidgets.QFileDialog, 'DontUseNativeDialog', None) or QtWidgets.QFileDialog.Option.DontUseNativeDialog)
        )
        if not out_path:
            return
        try:
            self._write_prp_csv_file(out_path, prp_list, getattr(self, "last_prp_source", "PRP Scan"))
            self.prp_results_box.append(f"\nSaved {len(prp_list):,} PRPs to: {out_path}")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "PRP Export Error", str(exc))
    def export_patterns_csv(self):
        pats = list(getattr(self, "hunted_patterns", []) or [])
        if not pats and getattr(self, "data", None) and self.data.get("primes"):
            pats = hunt_prime_patterns(self.data["primes"])
            self.hunted_patterns = list(pats)
        for _fp in (getattr(self, "filtered_patterns", []) or []):
            if _fp not in pats:
                pats.append(_fp)
        if not pats and getattr(self, "data", None) and self.data.get("primes"):
            pats = hunt_prime_patterns(self.data["primes"])
        if not pats:
            QtWidgets.QMessageBox.information(self, "Export CSV", "No patterns or primes loaded to export yet.")
            return
        default_file = os.path.join(BASE_DIR, "discovered_patterns.csv")
        out_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export Discovered Patterns CSV", default_file, "CSV Files (*.csv);;All Files (*.*)",
            options=(getattr(QtWidgets.QFileDialog, 'DontUseNativeDialog', None) or QtWidgets.QFileDialog.Option.DontUseNativeDialog)
        )
        if not out_path:
            return
        try:
            with open(out_path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Category", "Pattern_Type", "Count", "Summary", "Members"])
                for pat in pats:
                    mem_str = " ".join(_prime_short_label(x) if hasattr(x, "exact_digits") else str(x) for x in pat.get("members", []))
                    w.writerow([pat.get("category", ""), pat.get("type", ""), len(pat.get("members", [])), pat.get("summary", ""), mem_str])
            self.info_panel.setText(f"EXPORTED {len(pats):,} PATTERNS TO:\n{out_path}")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Export Error", str(exc))

    def _update_gue_for_prime(self, idx, mode_tag="HOVER"):
        try:
            if not self.data or idx is None or idx >= len(self.data["primes"]):
                return
            lbl_widget = getattr(self, "stats_box", None) or getattr(self, "gue_label", None)
            if lbl_widget is None:
                for w in self.findChildren(QtWidgets.QWidget):
                    txt = w.toPlainText() if hasattr(w, "toPlainText") else (w.text() if hasattr(w, "text") else "")
                    if isinstance(txt, str) and ("GUE Mean:" in txt or "Level Repulsion" in txt or "Mod-30 Entropy" in txt):
                        lbl_widget = w
                        self.gue_label = w
                        break
            if lbl_widget is None:
                return
            cur_txt = lbl_widget.toPlainText() if hasattr(lbl_widget, "toPlainText") else lbl_widget.text()
            if not getattr(self, "_opening_gue_text", None):
                self._opening_gue_text = cur_txt

            primes = self.data["primes"]
            p = int(primes[idx])
            prev_p = int(primes[idx - 1]) if idx > 0 else max(2, p - 2)
            next_p = int(primes[idx + 1]) if idx + 1 < len(primes) else p + 2
            gap_prev = max(1, p - prev_p)
            gap_next = max(1, next_p - p)
            mean_gap = max(_safe_log(max(p, 3)), 1.0)
            s_norm = (0.5 * (gap_prev + gap_next)) / mean_gap
            wigner_p = (32.0 / (math.pi ** 2)) * (s_norm ** 2) * math.exp(-(4.0 / math.pi) * (s_norm ** 2))
            mod30 = p % 30
            mod4 = p % 4
            bias_tag = "+1 (4k+1)" if mod4 == 1 else ("-1 (4k+3)" if mod4 == 3 else "even (p=2)")

            lbl_widget.setText(
                f"[{mode_tag} p={p}] Local s = {s_norm:.3f} (dp-={gap_prev}, dp+={gap_next})\n"
                f"GUE Wigner P(s): {wigner_p:.3f} | Repulsion: {'Strong' if s_norm > 0.35 else 'Near-Twin'}\n"
                f"Mod-30 Residue: {mod30} (coprime slot) | Mod-4: {bias_tag}"
            )
        except Exception:
            pass

    def _reset_gue_panel(self):
        lbl_widget = getattr(self, "stats_box", None) or getattr(self, "gue_label", None)
        if lbl_widget is not None and getattr(self, "_opening_gue_text", None):
            cur = lbl_widget.toPlainText() if hasattr(lbl_widget, "toPlainText") else lbl_widget.text()
            if cur != self._opening_gue_text:
                lbl_widget.setText(self._opening_gue_text)
    def _match_custom_prime_class(self, sel_cls):
        primes = self.data["primes"]
        labels = np.asarray(self.data["labels"], dtype=str)
        n = len(primes)
        if sel_cls in ("All Prime Classes", "All Primes & Bridges"):
            return np.ones(n, dtype=bool)
        if sel_cls == "Isolated Prime":
            comp_map = self.data.get("comp_map") or {}
            m_lbl = (labels == "Isolated Prime (k=1)")
            if np.any(m_lbl):
                return m_lbl
            if comp_map:
                return np.array([len(comp_map.get(pv, (pv,))) <= 1 for pv in primes], dtype=bool)
            return m_lbl
        if sel_cls == "Entangled / Connected Cluster (k>=4)":
            comp_map = self.data.get("comp_map") or {}
            if comp_map:
                m_ent = np.array([len(comp_map.get(pv, ())) >= 4 for pv in primes], dtype=bool)
                return m_ent
            p_ints = [int(x) for x in primes if not hasattr(x, "exact_digits")]
            p_set_loc = set(p_ints)
            visited = set()
            entangled_primes = set()
            for start_p in p_ints:
                if start_p in visited:
                    continue
                comp = []
                stack = [start_p]
                visited.add(start_p)
                while stack:
                    cur = stack.pop()
                    comp.append(cur)
                    for nb in (cur - 6, cur - 4, cur - 2, cur + 2, cur + 4, cur + 6, 2 * cur - 1, 2 * cur + 1):
                        if nb in p_set_loc and nb not in visited:
                            visited.add(nb)
                            stack.append(nb)
                if len(comp) >= 4:
                    entangled_primes.update(comp)
            return np.array([int(pv) in entangled_primes for pv in primes], dtype=bool)
        if sel_cls == "Percolation Web (k>=10)":
            comp_map = self.data.get("comp_map") or {}
            return np.array([len(comp_map.get(pv, ())) >= 10 for pv in primes], dtype=bool)
        if np.any(labels == sel_cls):
            return (labels == sel_cls)

        p_set = set(int(x) for x in primes if not hasattr(x, "exact_digits"))
        mask = np.zeros(n, dtype=bool)
        fib_lucas_pell = {2, 3, 5, 7, 11, 13, 19, 29, 47, 89, 199, 233, 521, 1393, 1597, 2207, 3571, 28657, 33461, 514229}
        wagstaff_carol_kynea = {3, 7, 11, 23, 43, 47, 223, 683, 1087, 2731, 3967, 16127, 43691, 65023, 174763, 261119, 2796203}
        wieferich_wilson = {5, 13, 563, 1093, 3511, 16843, 2124679}
        woodall_exps = {2, 3, 6, 30, 75, 81, 115, 123, 249, 362, 384, 462, 512, 751, 822}
        ramanujan_primes = {2, 11, 17, 29, 41, 47, 59, 67, 71, 97, 101, 107, 127, 149, 151, 167, 179, 181, 227, 229, 233, 239, 241, 263, 269, 281, 307, 311, 347, 349, 367, 373, 401, 409, 419, 431, 433, 439, 461, 487, 491}

        _pcache = {}
        def _is_p(v):
            v = int(v)
            if v < 2:
                return False
            if v in p_set:
                return True
            r = _pcache.get(v)
            if r is None:
                r = bool(_ultra_fast_isprime(v))
                _pcache[v] = r
            return r

        def _is_semi(v):
            v = int(v)
            if v < 4 or v.bit_length() > 128 or _is_p(v):
                return False
            for d in _TRIAL_PRIMES_10K:
                if d * d > v:
                    break
                if v % d == 0:
                    return _is_p(v // d)
            return False

        for i, p_val in enumerate(primes):
            is_sym = hasattr(p_val, "exact_digits")
            p = int(p_val)
            if sel_cls == "Titanic Prime (>=1000d)":
                mask[i] = (_prime_digit_count(p_val) >= 1000)
            elif sel_cls == "Mersenne Prime (2^p-1)":
                if is_sym:
                    expr_s = (getattr(p_val, "expr_str", "") or "").replace(" ", "")
                    mask[i] = bool(re.match(r'^2\^\d+-1$', expr_s))
                else:
                    mask[i] = (p > 2 and ((p + 1) & p) == 0)
            elif sel_cls == "Proth / Fermat / Cullen":
                if is_sym:
                    expr_s = (getattr(p_val, "expr_str", "") or "").replace(" ", "")
                    mask[i] = bool(re.match(r'^\d+\*2\^\d+\+1$', expr_s) or re.match(r'^2\^\d+\+1$', expr_s))
                else:
                    is_fermat = (p > 2 and ((p - 1) & (p - 2)) == 0)
                    is_proth = False
                    if p > 3 and (p - 1) % 2 == 0:
                        m1 = p - 1
                        tz = (m1 & -m1).bit_length() - 1
                        is_proth = (tz >= 1 and (m1 >> tz) < (1 << tz))
                    mask[i] = is_fermat or is_proth
            elif sel_cls == "Woodall / Pierpont Prime":
                if is_sym:
                    expr_s = (getattr(p_val, "expr_str", "") or "").replace(" ", "")
                    mw = re.match(r'^(\d+)\*2\^(\d+)-1$', expr_s)
                    mask[i] = bool(mw and mw.group(1) == mw.group(2))
                elif p >= 2:
                    t = p - 1
                    if t > 0:
                        t >>= (t & -t).bit_length() - 1
                        while t % 3 == 0:
                            t //= 3
                    is_pierpont = (p == 2 or t == 1)
                    is_woodall = False
                    if p > 2:
                        mp = p + 1
                        tz = (mp & -mp).bit_length() - 1
                        is_woodall = (tz in woodall_exps and (mp >> tz) == tz)
                    mask[i] = is_pierpont or is_woodall
            elif sel_cls == "Wagstaff / Carol / Kynea Prime":
                mask[i] = (not is_sym) and (p in wagstaff_carol_kynea)
            elif sel_cls == "Sophie Germain / Safe":
                if is_sym or p < 2 or p.bit_length() > 512:
                    mask[i] = False
                else:
                    mask[i] = _is_p(2 * p + 1) or (p > 3 and (p - 1) % 2 == 0 and _is_p((p - 1) // 2))
            elif sel_cls == "Fibonacci / Lucas / Pell Prime":
                mask[i] = (not is_sym) and (p in fib_lucas_pell)
            elif sel_cls == "Palindromic/Emirp Prime":
                if is_sym or p.bit_length() > 512:
                    mask[i] = False
                else:
                    s_p = str(p)
                    rev = int(s_p[::-1])
                    mask[i] = (s_p == s_p[::-1]) or (rev != p and _is_p(rev))
            elif sel_cls == "Balanced / Interprime (GUE Midpoint)":
                if is_sym or p < 5 or p.bit_length() > 256:
                    mask[i] = False
                else:
                    is_bal = False
                    if 0 < i < n - 1 and not hasattr(primes[i - 1], "exact_digits") and not hasattr(primes[i + 1], "exact_digits"):
                        if 2 * p == int(primes[i - 1]) + int(primes[i + 1]):
                            is_bal = True
                    if not is_bal:
                        d_step = 2
                        max_step = min(400, p - 3)
                        while d_step <= max_step:
                            lo_p = _is_p(p - d_step)
                            hi_p = _is_p(p + d_step)
                            if lo_p or hi_p:
                                is_bal = bool(lo_p and hi_p)
                                break
                            d_step += 2
                    mask[i] = is_bal
            elif sel_cls == "Chen / Ramanujan Prime":
                if is_sym:
                    mask[i] = False
                elif p in ramanujan_primes:
                    mask[i] = True
                elif p.bit_length() <= 128:
                    mask[i] = _is_p(p + 2) or _is_semi(p + 2)
            elif sel_cls == "Wieferich / Wilson / Wolstenholme":
                mask[i] = (not is_sym) and ((p in wieferich_wilson) or (p > 2 and p.bit_length() <= 64 and pow(2, p - 1, p * p) == 1))
            elif sel_cls == "Quadruplet / Quintuplet+":
                if is_sym or p < 5 or p.bit_length() > 256:
                    mask[i] = False
                else:
                    hit_q = False
                    for q0 in (p, p - 2, p - 6, p - 8, p + 4, p - 12):
                        if q0 >= 5 and _is_p(q0) and _is_p(q0 + 2) and _is_p(q0 + 6) and _is_p(q0 + 8):
                            if p in (q0, q0 + 2, q0 + 6, q0 + 8):
                                hit_q = True
                                break
                            if p == q0 - 4 and _is_p(q0 - 4):
                                hit_q = True
                                break
                            if p == q0 + 12 and _is_p(q0 + 12):
                                hit_q = True
                                break
                    mask[i] = hit_q
            elif sel_cls == "Triplet / Twin Cluster":
                if is_sym or p < 3 or p.bit_length() > 256:
                    mask[i] = False
                else:
                    is_twin = _is_p(p + 2) or _is_p(p - 2)
                    is_trip = (
                        (_is_p(p + 2) and _is_p(p + 6)) or
                        (_is_p(p - 2) and _is_p(p + 4)) or
                        (_is_p(p - 6) and _is_p(p - 4)) or
                        (_is_p(p + 4) and _is_p(p + 6)) or
                        (_is_p(p - 4) and _is_p(p + 2)) or
                        (_is_p(p - 6) and _is_p(p - 2))
                    )
                    mask[i] = is_twin or is_trip
            elif sel_cls == "Cousin / Sexy Cluster":
                if is_sym or p < 3 or p.bit_length() > 256:
                    mask[i] = False
                else:
                    mask[i] = _is_p(p + 4) or _is_p(p - 4) or _is_p(p + 6) or _is_p(p - 6)
            elif sel_cls == "Cunningham 2p+-1 Bridge":
                if is_sym:
                    mask[i] = False
                elif p >= 2 and p.bit_length() <= 256:
                    cands = [2 * p + 1, 2 * p - 1]
                    if p > 3 and (p - 1) % 2 == 0:
                        cands.append((p - 1) // 2)
                    if p > 3 and (p + 1) % 2 == 0:
                        cands.append((p + 1) // 2)
                    mask[i] = any((c > 1) and _is_p(c) for c in cands)
            elif sel_cls == "D-Brane / GUE Shell Bridge":
                try:
                    n_z = int(self.zero_slider.value()) if hasattr(self, "zero_slider") else 25
                    gammas = np.asarray(ZETA_ZEROS[:max(1, min(n_z, len(ZETA_ZEROS)))], dtype=np.float64)
                    if "ln_p" in self.data and self.data["ln_p"] is not None and len(self.data["ln_p"]) == n:
                        ln_arr = np.asarray(self.data["ln_p"], dtype=np.float64)
                    else:
                        ln_arr = np.asarray([float(_safe_log(primes[k])) for k in range(n)], dtype=np.float64)
                    ln_arr = np.nan_to_num(ln_arr, nan=0.0, posinf=0.0, neginf=0.0)
                    R_live = np.abs(np.mean(np.exp(1j * np.outer(ln_arr, gammas)), axis=1))
                    if len(R_live) == n and n > 0:
                        shell_thresh = max(float(np.percentile(R_live, 85)), float(np.mean(R_live) + 0.85 * np.std(R_live)))
                        mask = np.asarray(R_live >= shell_thresh, dtype=bool)
                    if not np.any(mask) and len(R_live) == n and n > 0:
                        top_k = np.argsort(R_live)[::-1][:max(1, min(15, n))]
                        mask[top_k] = True
                except Exception:
                    r_cached = self.data.get("R") if isinstance(self.data, dict) else None
                    if r_cached is not None and len(r_cached) == n and n > 0:
                        r_arr = np.asarray(r_cached, dtype=np.float64)
                        mask = np.asarray(r_arr >= float(np.percentile(r_arr, 85)), dtype=bool)
            elif sel_cls == "137-Anchored Frontier":
                expr_s = getattr(p_val, "expr_str", "") or ""
                mask[i] = (p % 137 in (0, 1, 136)) or (abs(p - 137) <= 12) or str(p).startswith("137") or expr_s.startswith("137")
        return mask

    def _play_cluster_chord(self, prime_list=None):
        try:
            import io, re, wave, winsound
            if not self.data:
                return
            members = []
            selected_p = None

            # 1. Prioritize explicit prime_list first, then pinned prime on the sphere
            if prime_list:
                members = [int(x) for x in prime_list]
                selected_p = members[0] if members else None
            elif getattr(self, "pinned_idx", None) is not None and self.pinned_idx < len(self.data["primes"]):
                selected_p = int(self.data["primes"][self.pinned_idx])
                members = [selected_p]
                # Gather exact connected cluster neighbors for this selected prime from edges_by_type
                p_set = set(int(x) for x in self.data["primes"])
                for pairs in self.data.get("edges_by_type", {}).values():
                    for a, b in pairs:
                        if int(a) == selected_p and int(b) in p_set:
                            members.append(int(b))
                        elif int(b) == selected_p and int(a) in p_set:
                            members.append(int(a))
                # Also include any explicit cluster members listed in the pinned Dossier
                if getattr(self, "info_panel", None) is not None:
                    dossier_txt = self.info_panel.toPlainText()
                    found_p = [int(m) for m in re.findall(r"(?m)^\s*(?:[•*-]\s*)?(\d+)\s*(?:\(\d+d\)|:\s*Note)", dossier_txt)]
                    for fp in found_p:
                        if fp in p_set and fp not in members:
                            members.append(fp)
                members = list(dict.fromkeys(members))[:12]
            elif prime_list:
                members = [int(x) for x in prime_list]
                selected_p = members[0] if members else None
            elif getattr(self, "pattern_members", None):
                members = [int(x) for x in self.pattern_members]
                selected_p = members[0] if members else None
            elif getattr(self, "hovered_idx", None) is not None and self.hovered_idx < len(self.data["primes"]):
                selected_p = int(self.data["primes"][self.hovered_idx])
                members = [selected_p]
            else:
                if getattr(self, "info_panel", None) is not None:
                    self.info_panel.append("\n[AUDIO] Click any prime on the sphere first to select its chord.")
                return

            chord_name, notes = describe_musical_cluster(members, self.data.get("phi"), self.data.get("p_to_idx"))
            freqs = [round(_safe_float(f), 2) for _, _, f, _ in notes[:12]]
            if not freqs:
                return

            sr = 22050
            chord_dur = 1.05
            arp_step = 0.085
            total_dur = chord_dur + arp_step * min(len(freqs), 12) + 0.15
            n_samples = int(sr * total_dur)
            t = np.arange(n_samples, dtype=np.float64) / sr
            sig = np.zeros(n_samples, dtype=np.float64)

            n_chord = int(sr * chord_dur)
            tc = t[:n_chord]
            env_c = np.minimum(tc / 0.04, 1.0) * np.exp(-1.6 * np.maximum(tc - 0.04, 0.0))
            for f in freqs:
                sig[:n_chord] += (0.78 * np.sin(2.0 * np.pi * f * tc) + 0.22 * np.sin(2.0 * np.pi * (2.0 * f) * tc)) * env_c

            for idx_f, f in enumerate(freqs[:12]):
                s0 = int((chord_dur - 0.08 + idx_f * arp_step) * sr)
                s1 = min(n_samples, s0 + int(0.28 * sr))
                if s1 > s0:
                    ta = np.arange(s1 - s0, dtype=np.float64) / sr
                    env_a = np.minimum(ta / 0.015, 1.0) * np.exp(-7.5 * ta)
                    sig[s0:s1] += 0.85 * np.sin(2.0 * np.pi * f * ta) * env_a

            peak = np.max(np.abs(sig))
            if peak > 1e-9:
                sig = (sig / peak) * _AUDIO_GAIN
            pcm = np.int16(np.clip(sig * 32767.0, -32767, 32767))

            chords_dir = r"C:\PrimeHunt\Chords"
            os.makedirs(chords_dir, exist_ok=True)
            wav_path = os.path.join(chords_dir, "_active_chord.wav")
            winsound.PlaySound(None, 0)
            with wave.open(wav_path, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())
            self._last_chord_payload = {
                "selected_p": int(selected_p),
                "chord_name": str(chord_name),
                "members": [int(m) for m in members],
                "notes": [{"prime": int(p), "note": str(ns), "freq_hz": _safe_float(f)} for p, ns, f, _ in notes[:12]],
                "sample_rate": int(sr),
                "pcm_bytes": pcm.tobytes(),
            }
            _wav_mem_bytes = open(wav_path, "rb").read()
            global _AUDIO_PLAY_GEN
            _AUDIO_PLAY_GEN += 1
            with _get_audio_lock():
                _play_wav_bytes_windows(_wav_mem_bytes)
            if getattr(self, "info_panel", None) is not None:
                note_summary = ", ".join(f"p={p}({ns})" for p, ns, _, _ in notes[:8])
                self.info_panel.append(f"\n[PLAYING CHORD for p={selected_p}] {chord_name}: {note_summary}")
        except Exception as exc:
            if getattr(self, "info_panel", None) is not None:
                self.info_panel.append(f"\n[AUDIO DEBUG] {exc}")
    def _save_active_chord_to_folder(self):
        try:
            import wave
            payload = getattr(self, "_last_chord_payload", None)
            if not payload:
                if getattr(self, "info_panel", None) is not None:
                    self.info_panel.append("\n[CHORDS] Click/play a prime chord first before saving.")
                return
            chords_dir = r"C:\PrimeHunt\Chords"
            os.makedirs(chords_dir, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", payload["chord_name"]).strip("_") or "Chord"
            base = f"chord_p{payload['selected_p']}_{safe_name}_{ts}"
            wav_out = os.path.join(chords_dir, base + ".wav")
            json_out = os.path.join(chords_dir, base + ".json")
            with wave.open(wav_out, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(payload["sample_rate"])
                wf.writeframes(payload["pcm_bytes"])
            meta = {k: v for k, v in payload.items() if k != "pcm_bytes"}
            meta["saved_at"] = ts
            meta["wav_file"] = wav_out
            with open(json_out, "w", encoding="utf-8") as jf:
                json.dump(meta, jf, indent=2)
            msg = f"Saved chord to {wav_out}"
            if hasattr(self, "statusBar") and self.statusBar() is not None:
                self.statusBar().showMessage(msg, 7000)
            if getattr(self, "info_panel", None) is not None:
                self.info_panel.append(f"\n[SAVED CHORD] {wav_out}\n[SAVED METADATA] {json_out}")
            print(f"[Chords] {msg}")
        except Exception as exc:
            print(f"[Chords] Save chord error: {exc}")

    def _alpha_sort_key(self, text):
        s = str(text or "").strip()
        if s.lower().startswith("all"):
            return (0, "")
        # Strip leading brackets, digits, bullets, or punctuation so first A-Z letter governs order
        cleaned = re.sub(r"^[^A-Za-z]+", "", s).lower()
        return (1, cleaned if cleaned else s.lower())

    def _sort_hunt_alphabetical(self):
        for cb in self.findChildren(QtWidgets.QComboBox):
            if cb.count() <= 1:
                continue
            cur = cb.currentText()
            entries = [(cb.itemText(i), cb.itemData(i)) for i in range(cb.count())]
            sorted_entries = sorted(entries, key=lambda pair: self._alpha_sort_key(pair[0]))
            if [e[0] for e in entries] != [e[0] for e in sorted_entries]:
                cb.blockSignals(True)
                cb.clear()
                for txt, udata in sorted_entries:
                    cb.addItem(txt, udata)
                idx = cb.findText(cur)
                if idx >= 0:
                    cb.setCurrentIndex(idx)
                cb.blockSignals(False)

        for lw in self.findChildren(QtWidgets.QListWidget):
            if lw.count() <= 1:
                continue
            cur_row = lw.currentRow()
            cur_txt = lw.item(cur_row).text() if cur_row >= 0 else None
            entries = []
            for i in range(lw.count()):
                it = lw.item(i)
                entries.append((it.text(), it.data(QtCore.Qt.UserRole), it.foreground(), it.toolTip()))
            sorted_entries = sorted(entries, key=lambda pair: self._alpha_sort_key(pair[0]))
            if [e[0] for e in entries] != [e[0] for e in sorted_entries]:
                lw.blockSignals(True)
                lw.clear()
                new_row = -1
                for r_idx, (txt, udata, fg, tip) in enumerate(sorted_entries):
                    new_it = QtWidgets.QListWidgetItem(txt)
                    if udata is not None:
                        new_it.setData(QtCore.Qt.UserRole, udata)
                    if fg is not None:
                        new_it.setForeground(fg)
                    if tip:
                        new_it.setToolTip(tip)
                    lw.addItem(new_it)
                    if cur_txt is not None and txt == cur_txt:
                        new_row = r_idx
                if new_row >= 0:
                    lw.setCurrentRow(new_row)
                lw.blockSignals(False)
    def _enable_360_sphere_rotation(self):
        ax = getattr(self, "ax", None)
        canvas = getattr(self, "canvas", None)
        if ax is None or canvas is None or not hasattr(ax, "view_init"):
            return
        if getattr(self, "_rot360_installed", False):
            return
        self._rot360_installed = True
        self._rot360_dragging = False
        self._rot360_last_xy = None

        def _on_press_360(event):
            if event.inaxes == ax and event.button == 1:
                self._rot360_dragging = True
                self._rot360_last_xy = (event.x, event.y)

        def _on_motion_360(event):
            if not getattr(self, "_rot360_dragging", False) or self._rot360_last_xy is None:
                return
            if event.x is None or event.y is None:
                return
            dx = event.x - self._rot360_last_xy[0]
            dy = event.y - self._rot360_last_xy[1]
            if abs(dx) < 1 and abs(dy) < 1:
                return
            self._rot360_last_xy = (event.x, event.y)
            cur_azim = _safe_float(getattr(ax, "azim", -60.0))
            cur_elev = _safe_float(getattr(ax, "elev", 20.0))
            new_azim = (cur_azim - dx * 0.65) % 360.0
            new_elev = (cur_elev - dy * 0.65) % 360.0
            ax.view_init(elev=new_elev, azim=new_azim)
            if hasattr(self, "_draw_riemann_circle_spectral_lines"): self._draw_riemann_circle_spectral_lines(); canvas.draw_idle()

        def _on_release_360(event):
            self._rot360_dragging = False
            self._rot360_last_xy = None

        def _on_key_360(event):
            step = 10.0
            cur_azim = _safe_float(getattr(ax, "azim", -60.0))
            cur_elev = _safe_float(getattr(ax, "elev", 20.0))
            if event.key == "left":
                ax.view_init(elev=cur_elev, azim=(cur_azim - step) % 360.0)
                if hasattr(self, "_draw_riemann_circle_spectral_lines"): self._draw_riemann_circle_spectral_lines(); canvas.draw_idle()
            elif event.key == "right":
                ax.view_init(elev=cur_elev, azim=(cur_azim + step) % 360.0)
                if hasattr(self, "_draw_riemann_circle_spectral_lines"): self._draw_riemann_circle_spectral_lines(); canvas.draw_idle()
            elif event.key == "up":
                ax.view_init(elev=(cur_elev + step) % 360.0, azim=cur_azim)
                if hasattr(self, "_draw_riemann_circle_spectral_lines"): self._draw_riemann_circle_spectral_lines(); canvas.draw_idle()
            elif event.key == "down":
                ax.view_init(elev=(cur_elev - step) % 360.0, azim=cur_azim)
                if hasattr(self, "_draw_riemann_circle_spectral_lines"): self._draw_riemann_circle_spectral_lines(); canvas.draw_idle()

        canvas.mpl_connect("button_press_event", _on_press_360)
        canvas.mpl_connect("motion_notify_event", _on_motion_360)
        canvas.mpl_connect("button_release_event", _on_release_360)
        canvas.mpl_connect("key_press_event", _on_key_360)
    def _refresh_pinned_with_hover(self):
        p_idx = getattr(self, "pinned_idx", None)
        if p_idx is None:
            return
        for attr in ("dossier_text", "info_box", "details_box", "dossier_box", "prime_info"):
            widget = getattr(self, attr, None)
            if widget is not None and hasattr(widget, "toPlainText") and hasattr(widget, "setPlainText"):
                cur = widget.toPlainText()
                if "PINNED CLUSTER" in cur:
                    updated = self._append_live_hover_while_pinned(cur)
                    if updated != cur:
                        sb = widget.verticalScrollBar() if hasattr(widget, "verticalScrollBar") else None
                        scroll_pos = sb.value() if sb is not None else 0
                        widget.setPlainText(updated)
                        if sb is not None:
                            sb.setValue(scroll_pos)
                break
    def _append_live_hover_while_pinned(self, dossier_text):
        h_idx = getattr(self, "hovered_idx", None)
        p_idx = getattr(self, "pinned_idx", None)
        if p_idx is None or h_idx is None or h_idx == p_idx:
            return dossier_text
        if not self.data or h_idx < 0 or h_idx >= len(self.data.get("primes", ())):
            return dossier_text

        primes = self.data["primes"]
        hp = int(primes[h_idx])
        p_to_idx = self.data.get("p_to_idx", {})
        edges_by_type = self.data.get("edges_by_type", {})

        # Collect active neighbors and bridge types for the hovered prime
        neighbor_notes = []
        for bname, pairs in sorted(edges_by_type.items(), key=lambda kv: kv[0].lower()):
            nbrs = []
            for a, b in pairs:
                ia, ib = int(a), int(b)
                if ia == hp and ib in p_to_idx:
                    nbrs.append(ib)
                elif ib == hp and ia in p_to_idx:
                    nbrs.append(ia)
            if nbrs:
                uniq_nbrs = sorted(set(nbrs))
                neighbor_notes.append(f"{bname} -> {', '.join(map(str, uniq_nbrs))}")

        parity = "Pythagorean (4k+1)" if hp % 4 == 1 else ("Eisenstein (4k+3)" if hp % 4 == 3 else "Even Prime")
        psi_vals = self.data.get("psi") if "psi" in self.data else self.data.get("wave_amp")
        psi_str = f"{_safe_float(psi_vals[h_idx]):+.4f}" if (psi_vals is not None and h_idx < len(psi_vals)) else "N/A"
        phi_vals = self.data.get("phi")
        phi_str = f"{(math.degrees(_safe_float(phi_vals[h_idx])) + 360.0) % 360.0:.1f} deg" if (phi_vals is not None and h_idx < len(phi_vals)) else "N/A"
        bridge_line = "; ".join(neighbor_notes) if neighbor_notes else "None (Isolated in current filter)"

        hover_block = (
            f"\n\nLIVE HOVERED PRIME (Move cursor over sphere to inspect):\n"
            f"Hovered Prime: {hp} | Mod 30: {hp % 30} | Parity: {parity}\n"
            f"Wave Amplitude (Psi_137): {psi_str} | Phase Sector: {phi_str}\n"
            f"Active Bridges on {hp}: {bridge_line}\n"
        )
        if "LIVE HOVERED PRIME" in dossier_text:
            dossier_text = dossier_text.split("\n\nLIVE HOVERED PRIME")[0]
        return dossier_text.rstrip() + hover_block
    def _classify_single_prime_names(self, q, comp_set, edges_by_type):
        names = []
        if q == 2:
            names.append("Even Prime")
        if q % 4 == 1:
            names.append("Pythagorean (4k+1)")
        elif q % 4 == 3:
            names.append("Eisenstein (4k+3)")

        # Check active bridges touching q inside the cluster
        for bname, pairs in edges_by_type.items():
            for a, b in pairs:
                ia, ib = int(a), int(b)
                if (ia == q and ib in comp_set) or (ib == q and ia in comp_set):
                    short_b = bname.split("(")[0].strip()
                    if short_b not in names:
                        names.append(short_b)
                    break

        # Standard arithmetic prime classifications
        if (q - 2) in comp_set or (q + 2) in comp_set:
            if "Twin Prime" not in names and "Twin Couple" not in names:
                names.append("Twin Prime")
        if (q - 4) in comp_set or (q + 4) in comp_set:
            if "Cousin Prime" not in names and "Cousin Couple" not in names:
                names.append("Cousin Prime")
        if (q - 6) in comp_set or (q + 6) in comp_set:
            if "Sexy Prime" not in names and "Sexy Couple" not in names:
                names.append("Sexy Prime")
        if (2 * q + 1) in comp_set:
            names.append("Sophie Germain")
        if ((q - 1) // 2) in comp_set and (q - 1) % 2 == 0:
            names.append("Safe Prime")
        if str(q) == str(q)[::-1] and q >= 11:
            names.append("Palindromic")
        if ((q + 1) & q) == 0 and q > 2:
            names.append("Mersenne")
        if ((q - 1) & (q - 2)) == 0 and q > 2:
            names.append("Fermat")

        return ", ".join(names) if names else "Standard Prime"

    def _build_cluster_bridging_explanation(self, p0, comp, total_edges, bridge_str):
        k = len(comp)
        if k <= 1:
            body = (
                f"Pinning anchors the dossier on prime {p0} and scans all currently enabled arithmetic "
                f"bridge rules (such as Twin, Cousin, Sexy, Gap-8, and Affine/Cunningham links) within the "
                f"active prime window. Because no active bridge connects {p0} to another visible prime under "
                f"your current filter settings, {p0} remains pinned as a standalone singlet (k = 1)."
            )
        else:
            body = (
                f"Pinning locks onto your selected anchor prime ({p0}) and isolates the {k} highlighted primes [{comp[0]} .. {comp[-1]}]; it and traces every active arithmetic "
                f"bridge outward through a connected-component graph search until all reachable primes are "
                f"captured. Rather than requiring every prime to touch {p0} directly, members are chained "
                f"step-by-step whenever an enabled relation—such as {bridge_str}—links one prime to the next, "
                f"binding all {k} primes [{comp[0]} .. {comp[-1]}] across {total_edges} shared bridge(s) into a single "
                f"entangled cluster."
            )
        return f"\nCLUSTER PINNING & BRIDGE MECHANICS:\n{body}\n\n"
    def _build_cluster_inventory_section(self, comp, comp_set, edges_by_type):
        k = len(comp)

        # 1. All Primes with Mathematical Names
        prime_lines = []
        for q in comp:
            p_names = self._classify_single_prime_names(q, comp_set, edges_by_type)
            prime_lines.append(f"\n  * {q} [{p_names}]")

        # 2. All Couples / Bridge Pairs inside the cluster
        couple_lines = []
        for bname in sorted(edges_by_type.keys(), key=lambda s: s.lower()):
            internal_pairs = sorted(
                (min(int(a), int(b)), max(int(a), int(b)))
                for a, b in edges_by_type[bname]
                if int(a) in comp_set and int(b) in comp_set
            )
            # Deduplicate undirected pairs
            seen_p = []
            for pr in internal_pairs:
                if pr not in seen_p:
                    seen_p.append(pr)
            if seen_p:
                formatted_pairs = ", ".join(f"({a}, {b})" for a, b in seen_p)
                couple_lines.append(f"\n  * {bname} ({len(seen_p)}): {formatted_pairs}")
        if not couple_lines:
            couple_lines.append("  * None (Isolated Singlet)")

        # 3. Prime Constellations & Multiplets inside the cluster
        constellations = []
        for q in comp:
            # Prime Triplets: (p, p+2, p+6) or (p, p+4, p+6)
            if (q + 2) in comp_set and (q + 6) in comp_set:
                constellations.append(f"Prime Triplet ({q}, {q+2}, {q+6})")
            if (q + 4) in comp_set and (q + 6) in comp_set:
                constellations.append(f"Prime Triplet ({q}, {q+4}, {q+6})")
            # Prime Quadruplets: (p, p+2, p+6, p+8)
            if (q + 2) in comp_set and (q + 6) in comp_set and (q + 8) in comp_set:
                constellations.append(f"Prime Quadruplet ({q}, {q+2}, {q+6}, {q+8})")
            # Prime Quintuplets: (p, p+2, p+6, p+8, p+12) or (p-4, p, p+2, p+6, p+8)
            if all((q + d) in comp_set for d in (2, 6, 8, 12)):
                constellations.append(f"Prime Quintuplet ({q}, {q+2}, {q+6}, {q+8}, {q+12})")
            if all((q + d) in comp_set for d in (-4, 2, 6, 8)):
                constellations.append(f"Prime Quintuplet ({q-4}, {q}, {q+2}, {q+6}, {q+8})")
            # Sexy Prime Triplets: (p, p+6, p+12)
            if (q + 6) in comp_set and (q + 12) in comp_set:
                constellations.append(f"Sexy Prime Triplet ({q}, {q+6}, {q+12})")
            # Sexy Prime Quadruplets: (p, p+6, p+12, p+18)
            if all((q + d) in comp_set for d in (6, 12, 18)):
                constellations.append(f"Sexy Prime Quadruplet ({q}, {q+6}, {q+12}, {q+18})")
            # Cunningham Chains (first kind: p -> 2p+1 -> 4p+3...)
            if (2 * q + 1) in comp_set and ((q - 1) % 2 != 0 or ((q - 1) // 2) not in comp_set):
                chain = [q]
                nxt = 2 * q + 1
                while nxt in comp_set:
                    chain.append(nxt)
                    nxt = 2 * nxt + 1
                if len(chain) >= 3:
                    constellations.append(f"Cunningham Chain 1st Kind (len {len(chain)}): ({', '.join(map(str, chain))})")

        constellation_lines = [f"  * {c}" for c in constellations] if constellations else ["  * None (No multi-prime constellations of order >= 3 in this cluster)"]

        _NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
        chord_type = f"Polychord Cluster (k={len(comp)})" if len(comp) > 1 else "Single Prime Tone"
        _m_rows = []
        for q in sorted(comp)[:10]:
            qf = max(_safe_float(q), 2.0)
            midi_val = int(round(69.0 + 12.0 * _safe_log2(qf / 440.0))) if qf >= 20.0 else (48 + (int(q) % 36))
            midi_val = max(24, min(108, midi_val))
            freq_hz = 440.0 * (2.0 ** ((midi_val - 69) / 12.0))
            n_name = f"{_NOTE_NAMES[midi_val % 12]}{(midi_val // 12) - 1}"
            _m_rows.append(f"  * {int(q)}: Note {n_name} ({freq_hz:.1f} Hz, MIDI {midi_val})")
        music_lines = "\n".join(_m_rows)
        return (
            f"Harmonic Audio & Acoustic Harmony ({chord_type}):\n{music_lines}\n\n"
            f"CLUSTER CONSTELLATIONS & MULTIPLETS ({len(constellations)}):\n"
            + "\n".join(constellation_lines) + "\n\n"
            + f"CLUSTER COUPLES & ACTIVE BRIDGES:\n"
            + "\n".join(couple_lines) + "\n\n"
            + f"ALL CLUSTER PRIMES & MATHEMATICAL NAMES ({k}):\n"
            + "\n".join(prime_lines) + "\n\n"
        )
    def _compute_bridge_qmi_and_concurrence(self, comp, edges_by_type):
        k = len(comp)
        if k <= 1:
            return (
                f"Quantum Mutual Information I(A:B): 0.0000 nats (Requires >= 1 active bridge)\n"
                f"Wootters Quantum Concurrence C(rho_ab): 0.0000 (Unentangled Single Prime)\n"
            )

        # Retrieve Riemann zeta zero ordinates gamma_n from self.data or use exact first 32 non-trivial zeros
        gammas = None
        if getattr(self, "data", None):
            for key in ("gammas", "zeta_zeros", "zeros", "gamma"):
                val = self.data.get(key)
                if val is not None and len(val) >= 4:
                    gammas = np.asarray(val, dtype=float)
                    break
        if gammas is None:
            gammas = np.array([
                14.134725, 21.022040, 25.010858, 30.424876, 32.935062, 37.586178, 40.918719, 43.327073,
                48.005151, 49.773832, 52.970321, 56.446248, 59.347044, 60.831779, 65.112544, 67.079811,
                69.546402, 72.067158, 75.704691, 77.144840, 79.337375, 82.910381, 84.735493, 87.425275,
                88.809111, 92.491899, 94.651344, 95.870634, 98.831194, 101.317851, 103.725538, 105.446623
            ], dtype=float)

        # Ensure even number of zero modes so we can partition into two entangled spectral registers
        n_modes = (len(gammas) // 2) * 2
        gammas = gammas[:n_modes]
        half_n = n_modes // 2

        # Collect unique active bridge pairs strictly inside comp
        comp_set = set(comp)
        bridge_pairs = []
        seen = set()
        for bname, pairs in edges_by_type.items():
            for a, b in pairs:
                ia, ib = int(a), int(b)
                if ia in comp_set and ib in comp_set and ia != ib:
                    key = (min(ia, ib), max(ia, ib))
                    if key not in seen:
                        seen.add(key)
                        bridge_pairs.append((key[0], key[1], bname))

        if not bridge_pairs:
            return (
                f"Quantum Mutual Information I(A:B): 0.0000 nats (No active internal bridges)\n"
                f"Wootters Quantum Concurrence C(rho_ab): 0.0000 (Separable State)\n"
                f"CHSH Bell Inequality |S_CHSH|: 0.0000 (Classical Local Bound <= 2.0000)\n"
                f"Montgomery Pair Correlation R_2(x): N/A (Requires >= 1 active bridge)\n"
            )

        def _vn_entropy(rho):
            eigs = np.linalg.eigvalsh(rho)
            pos = eigs[eigs > 1e-12]
            return _safe_float(-np.sum(pos * np.log(pos))) if len(pos) > 0 else 0.0

        sx = np.array([[0.0, 1.0], [1.0, 0.0]], dtype=complex)
        sy = np.array([[0.0, -1j], [1j, 0.0]], dtype=complex)
        sz = np.array([[1.0, 0.0], [0.0, -1.0]], dtype=complex)
        paulis = (sx, sy, sz)
        pauli_kron = [[np.kron(paulis[i], paulis[j]) for j in range(3)] for i in range(3)]
        sy_kron = np.kron(sy, sy)

        qmi_list = []
        conc_list = []
        chsh_list = []
        best_pair = None
        best_qmi = -1.0

        for pa, pb, bname in bridge_pairs:
            psi_a = np.exp(1j * gammas * _safe_log(_safe_float(pa))) / math.sqrt(_safe_float(n_modes))
            psi_b = np.exp(1j * gammas * _safe_log(_safe_float(pb))) / math.sqrt(_safe_float(n_modes))

            c00 = np.sum(psi_a[:half_n] * np.conj(psi_b[:half_n]))
            c01 = np.sum(psi_a[:half_n] * np.conj(psi_b[half_n:]))
            c10 = np.sum(psi_a[half_n:] * np.conj(psi_b[:half_n]))
            c11 = np.sum(psi_a[half_n:] * np.conj(psi_b[half_n:]))

            state_vec = np.array([c00, c01, c10, c11], dtype=complex)
            norm = _safe_float(np.linalg.norm(state_vec))
            state_vec = (state_vec / norm) if norm > 1e-12 else np.array([1.0, 0.0, 0.0, 0.0], dtype=complex)

            overlap = abs(complex(np.vdot(psi_a, psi_b)))
            rho_pure = np.outer(state_vec, np.conj(state_vec))
            rho_mix = np.eye(4, dtype=complex) / 4.0
            w = min(max(overlap, 0.0), 1.0)
            rho_ab = w * rho_pure + (1.0 - w) * rho_mix

            rho_tensor = rho_ab.reshape(2, 2, 2, 2)
            rho_a = np.trace(rho_tensor, axis1=1, axis2=3)
            rho_b = np.trace(rho_tensor, axis1=0, axis2=2)
            i_ab = max(0.0, _vn_entropy(rho_a) + _vn_entropy(rho_b) - _vn_entropy(rho_ab))

            r_tilde = rho_ab @ sy_kron @ np.conj(rho_ab) @ sy_kron
            r_eigs = np.sort(np.real(np.linalg.eigvals(r_tilde)))[::-1]
            r_sqrt = np.sqrt(np.maximum(r_eigs, 0.0))
            concurrence = _safe_float(max(0.0, r_sqrt[0] - r_sqrt[1] - r_sqrt[2] - r_sqrt[3]))

            T_mat = np.zeros((3, 3), dtype=float)
            for i_p in range(3):
                for j_p in range(3):
                    T_mat[i_p, j_p] = _safe_float(np.real(np.trace(rho_ab @ pauli_kron[i_p][j_p])))
            u_eigs = np.sort(np.linalg.eigvalsh(T_mat.T @ T_mat))[::-1]
            s_chsh = _safe_float(2.0 * math.sqrt(max(0.0, _safe_float(u_eigs[0] + u_eigs[1]))))

            qmi_list.append(i_ab)
            conc_list.append(concurrence)
            chsh_list.append(s_chsh)
            if i_ab > best_qmi:
                best_qmi = i_ab
                best_pair = (pa, pb, bname, i_ab, concurrence, overlap, s_chsh)
        self.last_dossier_bridges = [(pa, pb) for pa, pb, _ in bridge_pairs]
        mean_qmi = _safe_float(np.mean(qmi_list))
        max_qmi = _safe_float(np.max(qmi_list))
        mean_conc = _safe_float(np.mean(conc_list))
        max_conc = _safe_float(np.max(conc_list))
        mean_chsh = _safe_float(np.mean(chsh_list))
        max_chsh = _safe_float(np.max(chsh_list))
        bell_viol_cnt = sum(1 for v in chsh_list if v > 2.0)

        log_c = np.array([_safe_log(x) for x in sorted(comp)], dtype=float)
        if len(log_c) >= 2:
            step_c = max(_safe_float(np.mean(np.diff(log_c))), 1e-9)
            unf = (log_c - log_c[0]) / step_c
            diffs = np.abs(unf[:, None] - unf[None, :])
            x_pairs = diffs[np.triu_indices(len(unf), k=1)]
            x_pairs = x_pairs[x_pairs > 1e-6]
            if len(x_pairs) > 0:
                sinc_vals = np.sin(np.pi * x_pairs) / (np.pi * x_pairs)
                r2_vals = 1.0 - (sinc_vals ** 2)
                mean_r2 = _safe_float(np.mean(r2_vals))
                min_r2 = _safe_float(np.min(r2_vals))
                rep_suppression = max(0.0, (1.0 - mean_r2) * 100.0)
                r2_line = (
                    f"Montgomery Pair Correlation R_2(x): Mean = {mean_r2:.4f} (Min Dip = {min_r2:.4f} | "
                    f"GUE Level-Repulsion Suppression = {rep_suppression:.1f}% vs. Poisson 1.0000)\n"
                )
            else:
                r2_line = "Montgomery Pair Correlation R_2(x): 0.0000 (Degenerate Pair Limit)\n"
        else:
            r2_line = "Montgomery Pair Correlation R_2(x): N/A\n"

        bell_status = (
            f"BELL VIOLATION ({bell_viol_cnt}/{len(bridge_pairs)} bridges > 2.0000 classical limit!)"
            if max_chsh > 2.0 else
            "Within classical Bell bound (<= 2.0000)"
        )

        pa_b, pb_b, bn_b, bi_b, bc_b, ov_b, bs_b = best_pair
        return (
            f"Quantum Mutual Information I(A:B): Mean = {mean_qmi:.4f} nats | Peak = {max_qmi:.4f} nats (across {len(bridge_pairs)} bridges)\n"
            f"Wootters Quantum Concurrence C(rho_ab): Mean = {mean_conc:.4f} | Peak = {max_conc:.4f}\n"
            f"CHSH Bell Inequality |S_CHSH|: Mean = {mean_chsh:.4f} | Peak = {max_chsh:.4f} (Tsirelson Max = 2.8284) [{bell_status}]\n"
            + r2_line +
            f"Peak Entangled Bridge Pair: ({pa_b}, {pb_b}) via {bn_b} [I(A:B) = {bi_b:.4f} nats, C = {bc_b:.4f}, |S_CHSH| = {bs_b:.4f}, Zero-Overlap = {ov_b:.3f}]\n"
        )
    def _compute_cluster_quantum_metrics(self, comp, edges_by_type):
        k = len(comp)
        if k <= 1:
            return (
                f"\nQUANTUM ENTANGLEMENT & SPECTRAL RIGIDITY:\n"
                f"Von Neumann Graph Entropy (S_vN): 0.0000 nats (Max Bound: 0.0000 | Ratio: 0.0%)\n"
                f"CHSH Bell Inequality |S_CHSH|: 0.0000 (Requires >= 1 active bridge to test non-locality)\n"
                f"Montgomery Pair Correlation R_2(x): N/A (Requires k >= 2 primes)\n"
                f"Heisenberg Spin Energy (E_spin): 0.0000 (Isolated Single Qubit)\n"
                f"\nDyson-Mehta Spectral Rigidity (Delta_3): N/A (Requires k >= 2)\n"
                f"Spectral Form Factor Peak K(tau): 1.0000 (Single-Node Baseline)\n"
                f"Quantum Entanglement Interpretation: Isolated prime node (k = 1) has zero topological "
                f"graph entanglement and behaves as an uncoupled single-state baseline.\n"
            )

        idx_map = {q: i for i, q in enumerate(comp)}
        adj_mat = np.zeros((k, k), dtype=float)
        spin_energy = 0.0
        seen_pairs = set()

        for pairs in edges_by_type.values():
            for a, b in pairs:
                ia, ib = int(a), int(b)
                if ia in idx_map and ib in idx_map and ia != ib:
                    pair_key = (min(ia, ib), max(ia, ib))
                    if pair_key in seen_pairs:
                        continue
                    seen_pairs.add(pair_key)
                    u, v = idx_map[ia], idx_map[ib]
                    adj_mat[u, v] = 1.0
                    adj_mat[v, u] = 1.0

                    # Heisenberg exchange coupling J_ij = 1 / ln(|p_j - p_i|)
                    gap_val = max(abs(ib - ia), 2)
                    j_coupling = 1.0 / _safe_log(_safe_float(gap_val))
                    sz_a = 1.0 if (ia % 4 == 1) else (-1.0 if (ia % 4 == 3) else 0.0)
                    sz_b = 1.0 if (ib % 4 == 1) else (-1.0 if (ib % 4 == 3) else 0.0)
                    spin_energy -= j_coupling * sz_a * sz_b

        # 1. Von Neumann Graph Entropy S_vN = -Tr(rho_G ln rho_G)
        deg_mat = np.diag(np.sum(adj_mat, axis=1))
        laplacian = deg_mat - adj_mat
        tr_L = _safe_float(np.trace(laplacian))
        if tr_L > 0.0:
            eigvals = np.linalg.eigvalsh(laplacian) / tr_L
            pos_eigs = eigvals[eigvals > 1e-12]
            s_vn = _safe_float(-np.sum(pos_eigs * np.log(pos_eigs)))
        else:
            s_vn = 0.0
        max_svn = _safe_log(_safe_float(k - 1)) if k > 2 else 0.0
        ent_ratio = (100.0 * s_vn / max_svn) if max_svn > 0.0 else (100.0 if s_vn > 0.0 else 0.0)

        # 2. Heisenberg Magnetic Phase
        if spin_energy < -0.05:
            mag_phase = "Ferromagnetic (Same-Parity Spin Alignment)"
        elif spin_energy > 0.05:
            mag_phase = "Antiferromagnetic (Alternating 4k+1 <-> 4k+3 Spin Order)"
        else:
            mag_phase = "Frustrated / Balanced Spin State"

        # 3. Dyson-Mehta Spectral Rigidity Delta_3(L) vs. Uncorrelated Poisson (L / 15)
        log_primes = np.array([_safe_log(x) for x in comp], dtype=float)
        mean_step = _safe_float(np.mean(np.diff(log_primes))) if k > 1 else 1.0
        unfolded = (log_primes - log_primes[0]) / max(mean_step, 1e-9)
        L_span = max(_safe_float(unfolded[-1] - unfolded[0]), 1.0)
        staircase = np.arange(1, k + 1, dtype=float)
        # Least-squares linear fit N(E) ~ A*E + B over unfolded spectrum
        x_mean = _safe_float(np.mean(unfolded))
        y_mean = _safe_float(np.mean(staircase))
        x_diff = unfolded - x_mean
        denom = _safe_float(np.dot(x_diff, x_diff))
        slope = _safe_float(np.dot(x_diff, staircase - y_mean)) / denom if denom > 1e-12 else 0.0
        intercept = y_mean - slope * x_mean
        residuals = staircase - (slope * unfolded + intercept)
        delta_3 = _safe_float(np.mean(residuals ** 2))
        poisson_d3 = L_span / 15.0
        rigidity_ratio = delta_3 / max(poisson_d3, 1e-9)

        # 4. Riemann-Zeta Spectral Form Factor K(tau) peak over tau in [0.5, 50.0]
        taus = np.linspace(0.5, 50.0, 200)
        phases = np.outer(taus, log_primes)
        k_tau_vals = (np.abs(np.sum(np.exp(1j * phases), axis=1)) ** 2) / _safe_float(k)
        k_tau_peak = _safe_float(np.max(k_tau_vals))
        tau_at_peak = _safe_float(taus[int(np.argmax(k_tau_vals))])

        stiffness_note = (
            "strong GUE spectral rigidity (Delta_3 well below uncorrelated Poisson noise, indicating long-range level locking)"
            if rigidity_ratio < 0.65 else
            "intermediate spectral stiffness (partially constrained between GUE rigidity and Poisson fluctuations)"
        )

        return (
            f"\nQUANTUM ENTANGLEMENT & SPECTRAL RIGIDITY:\n"
            f"Von Neumann Graph Entropy (S_vN): {s_vn:.4f} nats (Max Bound: {max_svn:.4f} | Entanglement Ratio: {ent_ratio:.1f}%)\n"
            + self._compute_bridge_qmi_and_concurrence(comp, edges_by_type)
            + f"Heisenberg Spin Energy (E_spin): {spin_energy:+.4f} [{mag_phase}]\n"
            f"\nDyson-Mehta Spectral Rigidity (Delta_3): {delta_3:.4f} vs. Poisson {poisson_d3:.4f} (Ratio: {rigidity_ratio:.2f}x)\n"
            f"Spectral Form Factor Peak K(tau): {k_tau_peak:.4f} at tau = {tau_at_peak:.2f}\n\n"
            f"Quantum Entanglement Interpretation: Across these {k} selected primes, the bridge Laplacian "
            f"achieves {ent_ratio:.1f}% of maximum topological entanglement entropy while exhibiting {stiffness_note} "
            f"and {mag_phase.lower()}.\n"
        )
    def _build_absorption_dossier(self, active_prime=None):
        if getattr(self, "chk_absorption_lines", None) is None or not self.chk_absorption_lines.isChecked():
            return self._format_dossier_spacing_and_order("")
        if active_prime is None or not getattr(self, "data", None):
            return self._format_dossier_spacing_and_order("")
        primes_all = self.data.get("primes")
        if primes_all is None or len(primes_all) < 2:
            return self._format_dossier_spacing_and_order("")
        p_val = int(active_prime)
        primes_arr = np.asarray(primes_all, dtype=float)
        gammas = None
        for g_key in ("gammas", "riemann_zeros", "zeros"):
            if g_key in self.data and self.data[g_key] is not None and len(self.data[g_key]) > 0:
                gammas = np.asarray(self.data[g_key], dtype=float)
                break
        if gammas is None:
            gammas = np.array([
                14.134725, 21.022040, 25.010858, 30.424876, 32.935062,
                37.586178, 40.918719, 43.327073, 48.005151, 49.773832,
                52.970321, 56.446248, 59.347044, 60.831779, 65.112544
            ], dtype=float)

        vis_idx = getattr(self, "visible_indices", None)
        if vis_idx is not None and len(vis_idx) > 1:
            cand = np.unique(vis_idx[vis_idx < len(primes_arr)])
        else:
            cand = np.arange(len(primes_arr))
        if len(cand) > 160:
            cand = cand[::max(1, len(cand) // 160)][:160]

        e0 = _safe_log(max(_safe_float(p_val), 2.0))
        gaps = []
        for idx in cand:
            q_val = int(primes_arr[idx])
            if q_val == p_val:
                continue
            dE = abs(_safe_log(max(_safe_float(q_val), 2.0)) - e0)
            if dE < 1e-6:
                continue
            half_cycles = (dE * gammas) / (2.0 * np.pi) - 0.5
            frac_err = np.abs(half_cycles - np.round(half_cycles))
            best_k = int(np.argmin(frac_err))
            depth = max(0.0, 1.0 - _safe_float(frac_err[best_k]) * 2.0)
            if depth >= 0.87:
                gaps.append((depth, q_val, dE, (2.0 * np.pi) / dE, _safe_float(gammas[best_k])))

        if not gaps:
            return self._format_dossier_spacing_and_order("")
        gaps.sort(key=lambda t: t[0], reverse=True)
        top_g = gaps[:3]
        band_str = ", ".join(
            f"p={q} (\u03bd={de / (2.0 * np.pi):.4f}, \u03bb={wl:.2f}, depth={dp*100:.0f}%)"
            for dp, q, de, wl, _gm in top_g
        )
        lead_nu = top_g[0][2] / (2.0 * np.pi)

        return self._format_dossier_spacing_and_order(
            f"\nABSORPTION LINES & DARK SPECTRAL GAPS:\n"
            f"Detected {len(gaps)} dark absorption bands for p = {p_val} (dominant frequency \u03bd = {lead_nu:.4f}): {band_str}.\n"
            f"What They Are: Absorption lines are sharp dark gaps where specific wave frequencies "
            f"are filtered out rather than emitted. "
            f"Why They Are Tested: We test for them to spot destructive interference between primes "
            f"and to build a unique spectral fingerprint for each prime constellation.\n"
            f"Mathematical & Physical Meaning: Mathematically, having an absorption line at frequency "
            f"\u03bd = {lead_nu:.4f} means the logarithmic distance between p = {p_val} and a partner prime locks "
            f"half a cycle out of phase with a Riemann zeta zero (\u0394E \u00b7 \u03b3_n \u2248 \u03c0). Physically, it acts "
            f"just like a cool gas cloud trapping exact wavelengths of light (\u03bb = 2\u03c0 / \u0394E), carving a "
            f"dark Fraunhofer shadow arc into the prime lattice's optical spectrum.\n"
        )

    def _build_quantum_jump_dossier(self, active_prime=None):
        _qkey = (active_prime, id(getattr(self, 'data', None)), bool(getattr(self, 'chk_quantum_jumps', None) and self.chk_quantum_jumps.isChecked()))
        _qcache = getattr(self, '_qj_dossier_cache', None)
        if _qcache and _qcache[0] == _qkey:
            return _qcache[1]
        _res = self._build_quantum_jump_dossier_uncached(active_prime=active_prime)
        self._qj_dossier_cache = (_qkey, _res)
        return _res

    def _build_quantum_jump_dossier_uncached(self, active_prime=None):
        if getattr(self, "chk_quantum_jumps", None) is None or not self.chk_quantum_jumps.isChecked():
            return self._format_dossier_spacing_and_order("")
        if active_prime is None or not getattr(self, "data", None):
            return self._format_dossier_spacing_and_order("")
        primes_all = self.data.get("primes")
        if primes_all is None or len(primes_all) < 2:
            return self._format_dossier_spacing_and_order("")
        p_val = int(active_prime)
        primes_arr = np.asarray(primes_all, dtype=float)
        gammas = None
        for g_key in ("gammas", "riemann_zeros", "zeros"):
            if g_key in self.data and self.data[g_key] is not None and len(self.data[g_key]) > 0:
                gammas = np.asarray(self.data[g_key], dtype=float)
                break
        if gammas is None:
            gammas = np.array([
                14.134725, 21.022040, 25.010858, 30.424876, 32.935062,
                37.586178, 40.918719, 43.327073, 48.005151, 49.773832,
                52.970321, 56.446248, 59.347044, 60.831779, 65.112544
            ], dtype=float)

        vis_idx = getattr(self, "visible_indices", None)
        if vis_idx is not None and len(vis_idx) > 1:
            cand = np.unique(vis_idx[vis_idx < len(primes_arr)])
        else:
            cand = np.arange(len(primes_arr))
        if len(cand) > 220:
            cand = cand[::max(1, len(cand) // 220)][:220]

        e0 = _safe_log(max(_safe_float(p_val), 2.0))
        jumps = []
        for idx in cand:
            q_val = int(primes_arr[idx])
            if q_val == p_val:
                continue
            dE = abs(_safe_log(max(_safe_float(q_val), 2.0)) - e0)
            if dE < 1e-6:
                continue
            phases = (dE * gammas) / (2.0 * np.pi)
            frac_err = np.abs(phases - np.round(phases))
            best_k = int(np.argmin(frac_err))
            lock = max(0.0, 1.0 - _safe_float(frac_err[best_k]) * 2.0)
            if lock >= 0.86:
                jumps.append((lock, q_val, dE, dE / (2.0 * np.pi), _safe_float(gammas[best_k])))

        if not jumps:
            return self._format_dossier_spacing_and_order("")
        jumps.sort(key=lambda t: t[0], reverse=True)
        top_j = jumps[:4]
        partner_str = ", ".join(f"p={q} (\u0394E={de:.4f}, lock={lk*100:.0f}%)" for lk, q, de, _nu, _gm in top_j)

        return self._format_dossier_spacing_and_order(
            f"\nQUANTIZED ENERGY JUMPS (\u0394E = h\u03bd) & PRIME CONSTELLATION MEANING:\n"
            f"Detected {len(jumps)} resonant photon-like transitions for p = {p_val}: {partner_str}.\n"
            f"In quantum physics, electrons only jump between fixed energy levels by emitting or absorbing "
            f"discrete packets of light (\u0394E = h\u03bd). On the Riemann sphere, each prime acts like a bound "
            f"energy state E = ln(p), so when two primes lock onto a Riemann zero harmonic (\u0394E \u00b7 \u03b3_n \u2248 2\u03c0m), "
            f"they exchange a sharp, quantized frequency rather than random noise. Across prime tuples and "
            f"constellations (such as twin, cousin, or Cunningham bridges), small prime gaps create tightly "
            f"coupled energy ladders that fire together in phase. In the quantum entanglement view, these "
            f"phase-locked primes behave like correlated qubits—pinning one prime immediately constrains the "
            f"harmonic spectrum of its coupled partners across the circle.\n"
        )

    def _build_discrete_spectral_dossier(self, active_prime=None):
        p_val = active_prime
        if p_val is None:
            p_idx = getattr(self, "pinned_idx", None)
            if p_idx is not None and "primes" in getattr(self, "data", {}) and 0 <= p_idx < len(self.data["primes"]):
                p_val = int(self.data["primes"][p_idx])
        if p_val is None:
            return self._format_dossier_spacing_and_order("")

        try:
            p_int = int(p_val)
            data = getattr(self, "data", None) or {}
            gammas_sp = None
            for g_key in ("gammas", "riemann_zeros", "zeros"):
                if g_key in data and data[g_key] is not None and len(data[g_key]) > 0:
                    gammas_sp = np.asarray(data[g_key], dtype=float)
                    break
            if gammas_sp is None:
                gammas_sp = np.array([
                    14.134725, 21.022040, 25.010858, 30.424876, 32.935062,
                    37.586178, 40.918719, 43.327073, 48.005151, 49.773832,
                    52.970321, 56.446248, 59.347044, 60.831779, 65.112544,
                    67.079811, 69.546402, 72.067158, 75.704691, 77.144840,
                    79.337375, 82.910381, 84.735493, 87.425275, 88.809111
                ], dtype=float)

            # Compute intensity for this specific prime
            intensity = _safe_float(np.abs(np.mean(np.exp(1j * _safe_log(max(_safe_float(p_int), 2.0)) * gammas_sp))))

            # Compute ensemble threshold across active primes
            primes_all = data.get("primes")
            if primes_all is not None and len(primes_all) > 0:
                p_arr = np.asarray(primes_all, dtype=float)
                all_int = np.abs(np.mean(np.exp(1j * np.outer(np.log(np.maximum(p_arr, 2.0)), gammas_sp)), axis=1))
                spec_mean = _safe_float(np.mean(all_int))
                spec_std = _safe_float(np.std(all_int))
                thresh = spec_mean + 0.85 * spec_std
                qual_ct = int(np.count_nonzero(all_int >= thresh))
                tot_ct = int(len(p_arr))
            else:
                thresh = 0.28
                qual_ct = 1
                tot_ct = 1

            if intensity < thresh:
                return self._format_dossier_spacing_and_order("")

            ratio_above = intensity / max(thresh, 1e-9)
            return self._format_dossier_spacing_and_order(
                f"\n\nDISCRETE SPECTRAL LINE EMISSION (p = {p_int}):\n"
                f"  Prime p = {p_int} possesses a Discrete Spectral Line because its logarithmic phases "
                f"gamma_n * ln({p_int}) align constructively across the active N = {len(gammas_sp)} Riemann-zeta zero ordinates, "
                f"generating a coherent spectral superposition amplitude I(p) = {intensity:.4f} ({ratio_above:.2f}x above the "
                f"constructive-interference threshold tau_spec = {thresh:.4f}, placing it among the {qual_ct}/{tot_ct} "
                f"quantized spectral-line primes rather than silent destructively interfering primes).\n\n"
            )
        except Exception:
            return self._format_dossier_spacing_and_order("")

    def _build_prp_file_dossier(self, active_prime=None):
        raw_prps = []
        prp_source = None
        for attr in ("uploaded_prp_file", "prp_file", "prp_filename", "loaded_prp_path"):
            val = getattr(self, attr, None)
            if val:
                prp_source = str(val)
                break

        for attr in ("lit_prps", "uploaded_prps", "prp_primes", "prp_list", "highlighted_prps", "prp_matches"):
            cand = getattr(self, attr, None)
            if cand is None and getattr(self, "data", None):
                cand = self.data.get(attr)
            if cand is not None and len(cand) > 0:
                raw_prps = [int(x) for x in cand]
                break

        if not raw_prps:
            return self._format_dossier_spacing_and_order("")

        p_to_idx = self.data.get("p_to_idx", {}) if getattr(self, "data", None) else {}
        edges_by_type = self.data.get("edges_by_type", {}) if getattr(self, "data", None) else {}
        psi_vals = (self.data.get("psi") if "psi" in self.data else self.data.get("wave_amp")) if getattr(self, "data", None) else None
        phi_vals = self.data.get("phi") if getattr(self, "data", None) else None

        uniq_prps = sorted(set(raw_prps))
        lit_on_sphere = [q for q in uniq_prps if q in p_to_idx]

        focus_p = None
        if active_prime is not None and int(active_prime) in set(uniq_prps):
            focus_p = int(active_prime)
        elif lit_on_sphere:
            focus_p = lit_on_sphere[0]
        else:
            focus_p = uniq_prps[0]

        digits = len(str(abs(focus_p)))
        mod30 = focus_p % 30
        parity = (
            "Pythagorean (4k+1, sum of two squares)"
            if focus_p % 4 == 1 else
            ("Eisenstein (4k+3, inert Gaussian prime)" if focus_p % 4 == 3 else "Even Prime")
        )

        if focus_p in p_to_idx:
            f_idx = p_to_idx[focus_p]
            psi_str = f"{_safe_float(psi_vals[f_idx]):+.4f}" if (psi_vals is not None and f_idx < len(psi_vals)) else "N/A"
            phi_str = f"{(math.degrees(_safe_float(phi_vals[f_idx])) + 360.0) % 360.0:.1f} deg" if (phi_vals is not None and f_idx < len(phi_vals)) else "N/A"
            sphere_status = f"LIT ON SPHERE (Node #{f_idx + 1} | Psi_137 = {psi_str} | Phase = {phi_str})"

            nbr_bridges = []
            for bname, pairs in sorted(edges_by_type.items(), key=lambda kv: kv[0].lower()):
                nbrs = []
                for a, b in pairs:
                    ia, ib = int(a), int(b)
                    if ia == focus_p and ib in p_to_idx:
                        nbrs.append(ib)
                    elif ib == focus_p and ia in p_to_idx:
                        nbrs.append(ia)
                if nbrs:
                    nbr_bridges.append(f"{bname} -> {', '.join(map(str, sorted(set(nbrs))))}")
            bridge_summary = "; ".join(nbr_bridges) if nbr_bridges else "Isolated PRP node (0 active bridges in current filter)"
        else:
            sphere_status = f"OUTSIDE CURRENT SPHERE WINDOW (Increase prime range to >= {focus_p} to illuminate)"
            bridge_summary = "N/A (Outside active sphere bounds)"

        lit_entries = []
        for q in lit_on_sphere:
            q_tag = "4k+1" if q % 4 == 1 else ("4k+3" if q % 4 == 3 else "Even")
            lit_entries.append(f"  * {q} ({len(str(q))} digits | {q_tag} | Mod 30: {q % 30})")
        if not lit_entries:
            lit_entries.append("  * None illuminated in current sphere range (expand N_max to light up uploaded PRPs)")

        src_line = f"Source File: {prp_source}\n" if prp_source else ""
        return self._format_dossier_spacing_and_order(
            f"\nUPLOADED PRP FILE & LIT SPHERE ANALYSIS:\n"
            f"{src_line}"
            f"Uploaded PRPs Detected: {len(uniq_prps)} unique | Illuminated on Sphere: {len(lit_on_sphere)}\n"
            f"Inspected PRP Target: {focus_p} ({digits} digits | Mod 30: {mod30} | {parity})\n"
            f"Sphere Illumination Status: {sphere_status}\n"
            f"Primality Classification: Probable Prime (PRP — passes strong base-2/Miller-Rabin & Lucas pseudoprime checks)\n"
            f"Active Sphere Bridges on {focus_p}: {bridge_summary}\n"
            f"ILLUMINATED PRPs ON SPHERE ({len(lit_on_sphere)}):\n"
            + "\n".join(lit_entries) + "\n\n"
        )

    def _ensure_bell_category_in_combos(self):
        # ensure_bell_category_in_combos
        for attr_name in dir(self):
            w = getattr(self, attr_name, None)
            if w is not None and hasattr(w, "findText") and hasattr(w, "addItem") and hasattr(w, "insertItem"):
                idx_sup = w.findText("Algebraic-Spectral Ψ₁₃₇(n) & Bipartite Entangled Ψ₁₃₇^ent(n,m)")
                if idx_sup >= 0 and w.findText("CHSH Bell Inequality Violation (|S_CHSH| > 2)") < 0:
                    w.insertItem(idx_sup + 1, "CHSH Bell Inequality Violation (|S_CHSH| > 2)")

    def _run_startup_hunt(self):
        try:
            self._ensure_bell_category_in_combos()
        except Exception:
            pass
        if getattr(self, "_startup_hunt_done", False):
            return
        self._startup_hunt_done = True
        fn = getattr(self, "run_pattern_hunt", None)
        if callable(fn):
            fn()
        self.reset_zoom()

    def _format_dossier_spacing_and_order(self, text):
        if not text:
            return text
        import re
        bar = '━' * 42

        # Normalize excessive blank lines while keeping clean single-line bullet lists
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'\n\n([ \t]*(?:\u2022|\*)[ \t]+)', r'\n\1', text)

        # Move ACOUSTIC / HARMONIC CHORD block directly above PHYSICS EXPLANATION:
        ac_match = re.search(r'(ACOUSTIC / HARMONIC CHORD[^\n]*:\n(?:[ \t]+[^\n]*\n?)+)', text)
        ph_match = re.search(r'(PHYSICS EXPLANATION:)', text)
        if ac_match and ph_match:
            ac_block = ac_match.group(1).strip()
            text_no_ac = text[:ac_match.start()] + text[ac_match.end():]
            text_no_ac = re.sub(r'\n{3,}', '\n\n', text_no_ac)
            text = re.sub(
                r'(PHYSICS EXPLANATION:)',
                ac_block + '\n\n' + r'\1',
                text_no_ac,
                count=1
            )

        # Add clean visual section dividers above major uppercase dossier headers
        section_headers = [
            'Prime Type & Algebraic Classification:',
            'PATTERN TYPE MEANING:',
            'SPECTRAL & COHERENCE METRICS:',
            'STATISTICAL RARITY & HARDY-LITTLEWOOD DENSITY:',
            'PHYSICS & QUANTUM CHAOS BEHIND THIS CLUSTER:',
            'QUANTUM ENTANGLEMENT & SPECTRAL RIGIDITY:',
            'CLUSTER PINNING & BRIDGE MECHANICS:',
            'GOVERNING EQUATION',
            'ACOUSTIC / HARMONIC CHORD',
            'Harmonic Audio & Acoustic Harmony',
            'PHYSICS EXPLANATION:',
            'PRIME-SPECIFIC IDENTITY & PAIRING:',
            'CLUSTER CONSTELLATIONS & MULTIPLETS',
            'CLUSTER COUPLES & ACTIVE BRIDGES:',
            'ALL CLUSTER PRIMES & MATHEMATICAL NAMES',
            'Entangled / Connected Cluster Members',
            'DISCRETE SPECTRAL LINE EMISSION',
            'QUANTIZED ENERGY JUMPS',
            'ABSORPTION LINES & DARK SPECTRAL GAPS:',
        ]
        for hdr in section_headers:
            text = re.sub(
                r'(?<!' + re.escape(bar) + r'\n)(' + re.escape(hdr) + r')',
                r'\n' + bar + r'\n\1',
                text
            )

        text = re.sub(r'\n{3,}', '\n\n', text).strip() + '\n'
        return text

    def _compute_chsh_bell_metrics(self, p_a, p_b):
        import math
        # Spectral phase & radial coordinates on the critical strip
        phi_a = (p_a * 2.0 * math.pi / 30.0) + _safe_log(max(p_a, 2))
        phi_b = (p_b * 2.0 * math.pi / 30.0) + _safe_log(max(p_b, 2))
        dphi = phi_b - phi_a

        # Spectral visibility V in [0, 1] from modular/harmonic resonance coherence
        mod30_coherence = math.cos((p_b - p_a) * math.pi / 15.0)
        gap_decay = math.exp(-abs(p_b - p_a) / (12.0 * _safe_log(max((p_a + p_b) * 0.5, 3))))
        visibility = min(1.0, max(0.0, 0.55 * abs(mod30_coherence) + 0.45 * gap_decay))

        # Two-qubit Werner-like entangled spectral state: rho_ab = V |Psi-><Psi-| + (1-V)/4 I_4
        # Concurrence C(rho_ab) = max(0, (3V - 1) / 2)
        concurrence = max(0.0, (3.0 * visibility - 1.0) / 2.0)

        # Non-commuting measurement angles (theta_1, theta_1', theta_2, theta_2')
        theta_1 = 0.0
        theta_1p = math.pi / 2.0
        theta_2 = math.pi / 4.0
        theta_2p = -math.pi / 4.0

        # Quantum expectation E(a, b) = -V * cos(a - b + delta_phase_shift)
        phase_lock = 0.15 * math.sin(dphi)
        e_12 = -visibility * math.cos(theta_1 - theta_2 + phase_lock)
        e_12p = -visibility * math.cos(theta_1 - theta_2p + phase_lock)
        e_1p2 = -visibility * math.cos(theta_1p - theta_2 + phase_lock)
        e_1p2p = -visibility * math.cos(theta_1p - theta_2p + phase_lock)

        s_chsh = e_12 - e_12p + e_1p2 + e_1p2p
        abs_s = abs(s_chsh)
        violated = abs_s > 2.0

        return {
            "p_a": p_a,
            "p_b": p_b,
            "visibility": visibility,
            "concurrence": concurrence,
            "theta": (theta_1, theta_1p, theta_2, theta_2p),
            "expectations": (e_12, e_12p, e_1p2, e_1p2p),
            "s_chsh": s_chsh,
            "abs_s": abs_s,
            "violated": violated,
        }

    def _build_bell_nonlocality_section(self, p_a, p_b):
        m = self._compute_chsh_bell_metrics(p_a, p_b)
        e12, e12p, e1p2, e1p2p = m["expectations"]
        status = "VIOLATED (Non-Local Quantum Regime: |S| > 2.0)" if m["violated"] else "Classical Bound Satisfied (|S| <= 2.0)"
        return (
            "BELL NON-LOCALITY & CHSH INEQUALITY ANALYSIS:\n"
            f"  * Bipartite Spectral Pair: (p1 = {p_a:,}, p2 = {p_b:,})\n"
            f"  * CHSH Bell Parameter |S_CHSH|: {m['abs_s']:.4f} (Signed S = {m['s_chsh']:+.4f} | Tsirelson Bound = 2.8284)\n"
            f"  * Classical Local Realism Threshold (|S| <= 2): {status}\n"
            f"  * Spectral State Visibility (V) & Concurrence C(rho_ab): V = {m['visibility']:.4f}, C(rho_ab) = {m['concurrence']:.4f}\n"
            "  * Non-Commuting Measurement Angles: theta_1 = 0.0000 rad, theta_1' = 1.5708 rad (pi/2), "
            "theta_2 = 0.7854 rad (pi/4), theta_2' = -0.7854 rad (-pi/4)\n"
            f"  * Correlators E(theta_i, theta_j): E(1,2)={e12:+.4f}, E(1,2')={e12p:+.4f}, E(1',2)={e1p2:+.4f}, E(1',2')={e1p2p:+.4f}\n"
        )

    def _build_superposition_prime_section(self, p_val):
        if not getattr(self, "data", None):
            return ""
        pats = self.data.get("patterns", []) or []
        hits = [
            pt for pt in pats
            if pt.get("category") == "Algebraic-Spectral Ψ₁₃₇(n) & Bipartite Entangled Ψ₁₃₇^ent(n,m)" and int(p_val) in (pt.get("members") or [])
        ]
        if not hits:
            return ""
        lines = [f"PHYSICS (SUPERPOSITION) — PSI_137(n) & BIPARTITE PSI_137^ent ({len(hits)} Match{'es' if len(hits) > 1 else ''}):"]
        for h in hits[:4]:
            lines.append(f"  * {h.get('type', 'Superposition')} (Score: {h.get('score', 0)}):")
            lines.append(f"    {h.get('detail', '')}")
        lines.append(
            "    Interpretation: Constructive fine-structure phase locking modulo alpha^-1 = 137.036 aligns "
            "single-prime wave amplitudes Psi_137(n) and bipartite entangled states Psi_137^ent(n,m)."
        )
        return "\n".join(lines) + "\n\n"

    def _build_quantum_chaos_prime_section(self, p_val):
        if not getattr(self, "data", None):
            return ""
        pats = self.data.get("patterns", []) or []
        hits = [
            pt for pt in pats
            if pt.get("category") == "Dyson—Mehta Spectral Rigidity Δ₃(L) & Spectral Form Factor K(τ)" and int(p_val) in (pt.get("members") or [])
        ]
        if not hits:
            return ""
        lines = [f"PHYSICS (QUANTUM CHAOS) — DYSON-MEHTA DELTA_3(L) & K(TAU) ({len(hits)} Match{'es' if len(hits) > 1 else ''}):"]
        for h in hits[:3]:
            mem = h.get("members") or []
            w_span = f"[{mem[0]}..{mem[-1]}]" if mem else "Window"
            lines.append(f"  * {h.get('type', 'Spectral Rigidity')} {w_span} (Score: {h.get('score', 0)}):")
            lines.append(f"    {h.get('detail', '')}")
        lines.append(
            "    Interpretation: Unfolded log-prime spacings inside this window suppress long-range "
            "random-walk drift far below Poisson noise (L/15), exhibiting GUE level-repulsion stiffness "
            "and a coherent Spectral Form Factor K(tau) ramp."
        )
        return "\n".join(lines) + "\n\n"

    def _build_pinned_cluster_hunt_dossier(self, idx):
        if not self.data or idx is None or idx >= len(self.data["primes"]):
            return self._format_dossier_spacing_and_order("")
        primes = self.data["primes"]
        p0 = int(primes[idx])
        p_to_idx = self.data.get("p_to_idx", {})
        edges_by_type = self.data.get("edges_by_type", {})

        adj = {}
        for pairs in edges_by_type.values():
            for a, b in pairs:
                ia, ib = int(a), int(b)
                adj.setdefault(ia, []).append(ib)
                adj.setdefault(ib, []).append(ia)

        comp = []
        visited = {p0}
        stack = [p0]
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in adj.get(cur, ()):
                if nxt not in visited and nxt in p_to_idx:
                    visited.add(nxt)
                    stack.append(nxt)
        comp.sort()
        comp_set = set(comp)
        k = len(comp)

        bridge_counts = []
        total_edges = 0
        for bname, pairs in edges_by_type.items():
            cnt = sum(1 for a, b in pairs if int(a) in comp_set and int(b) in comp_set)
            if cnt > 0:
                total_edges += cnt
                bridge_counts.append(f"{bname}: {cnt}")
        bridge_str = ", ".join(bridge_counts) if bridge_counts else "Isolated (0 internal bridges)"

        phi = self.data.get("phi")
        psi_vals = self.data.get("psi") if "psi" in self.data else self.data.get("wave_amp")
        if phi is not None and k > 0:
            angles = [_safe_float(phi[p_to_idx[q]]) for q in comp if q in p_to_idx]
            R_coh = abs(sum(complex(math.cos(a), math.sin(a)) for a in angles)) / max(len(angles), 1)
            mean_phi_deg = (math.degrees(math.atan2(sum(math.sin(a) for a in angles), sum(math.cos(a) for a in angles))) + 360.0) % 360.0
        else:
            R_coh, mean_phi_deg = 0.0, 0.0

        if psi_vals is not None and k > 0:
            c_amps = [_safe_float(psi_vals[p_to_idx[q]]) for q in comp if q in p_to_idx and p_to_idx[q] < len(psi_vals)]
            mean_psi = _safe_float(np.mean(c_amps)) if c_amps else 0.0
            max_psi = _safe_float(np.max(c_amps)) if c_amps else 0.0
        elif k > 0:
            _g10 = np.asarray(ZETA_ZEROS[:10], dtype=float)
            _ln_a = _safe_log(137.035999177)
            c_amps = [
                _safe_float(np.mean(np.cos((_safe_log(max(_safe_float(q), 2.0)) - _ln_a) * _g10)))
                for q in comp
            ]
            mean_psi = _safe_float(np.mean(c_amps)) if c_amps else 0.0
            max_psi = _safe_float(np.max(c_amps)) if c_amps else 0.0
        else:
            mean_psi, max_psi = 0.0, 0.0

        span = comp[-1] - comp[0] if k > 1 else 0
        gaps = [comp[i + 1] - comp[i] for i in range(k - 1)]
        mean_gap = _safe_float(np.mean(gaps)) if gaps else 0.0
        mean_p = _safe_float(np.mean(comp))
        log_mean = _safe_log(max(mean_p, 3.0))
        gue_s = (mean_gap / log_mean) if k > 1 else 0.0
        gue_p = ((32.0 / (math.pi ** 2)) * (gue_s ** 2) * math.exp(-(4.0 / math.pi) * (gue_s ** 2))) if k > 1 else 0.0

        mod30_slots = sorted({q % 30 for q in comp})
        pyth_cnt = sum(1 for q in comp if q % 4 == 1)
        eis_cnt = sum(1 for q in comp if q % 4 == 3)
        net_spin = pyth_cnt - eis_cnt
        hl_singular, hl_density, hl_offsets, hl_meta = compute_hardy_littlewood_singular_series(comp)
        if isinstance(hl_meta, dict):
            s_disp = hl_meta.get("s_str", f"{hl_singular:.6f}")
            d_disp = hl_meta.get("d_str", f"{hl_density:.4e}")
            d_pct_disp = hl_meta.get("d_pct_str", f"{hl_density * 100.0:.6f}%")
            k_eff = int(hl_meta.get("k_eff", len(hl_offsets) if hl_offsets else k))
            sub_note = hl_meta.get("note")
        else:
            s_disp = f"{hl_singular:.6f}"
            d_disp = f"{hl_density:.4e}"
            d_pct_disp = f"{hl_density * 100.0:.6f}%"
            k_eff = len(hl_offsets) if hl_offsets else k
            sub_note = hl_meta

        hl_off_preview = (
            "(" + ", ".join(str(x) for x in hl_offsets[:10]) + (", ..." if len(hl_offsets) > 10 else "") + ")"
        )
        sub_tag = f" [{sub_note}]" if sub_note else ""
        hl_formula_line = (
            f"Hardy-Littlewood Singular Series S(H): {s_disp}{sub_tag}\n"
            f"Predicted k-Tuple Constellation Density S(H)/(ln p)^{k_eff}: {d_disp} ({d_pct_disp} per integer) | Offsets H = {hl_off_preview}"
        )

        # Compare empirical span density against Prime Number Theorem baseline (1 / ln p)
        pnt_density = 1.0 / max(log_mean, 1.0)
        pnt_pct = pnt_density * 100.0
        if k > 1 and span > 0:
            emp_density = _safe_float(k) / _safe_float(span + 1)
            emp_pct = emp_density * 100.0
            rel_pct = ((emp_density - pnt_density) / pnt_density) * 100.0
            if rel_pct < 0.0:
                density_regime_line = (
                    f"Span Concentration vs. PNT Baseline: LESS DENSE ({emp_pct:.4f}% empirical span density vs. "
                    f"{pnt_pct:.4f}% PNT random-prime baseline -> {abs(rel_pct):.2f}% sparser due to wide 2p+-1 scale jumps)"
                )
            else:
                density_regime_line = (
                    f"Span Concentration vs. PNT Baseline: MORE DENSE ({emp_pct:.4f}% empirical span density vs. "
                    f"{pnt_pct:.4f}% PNT random-prime baseline -> +{rel_pct:.2f}% denser prime packing)"
                )
        else:
            emp_pct = pnt_pct
            rel_pct = 0.0
            density_regime_line = (
                f"Local Prime Number Theorem Density (1 / ln p): {pnt_pct:.4f}% (0.00% deviation — single prime baseline)"
            )

        if k >= 10:
            rarity_tier = "ULTRA-RARE PERCOLATION ANOMALY (Order k >= 10)"
            rarity_detail = (
                f"{hl_formula_line}\n\n"
                f"{density_regime_line}\n\n"
                f"In analytic number theory, a connected {k}-prime web spans {span:,} integers with an empirical "
                f"prime fill of {emp_pct:.4f}% ({abs(rel_pct):.2f}% {'less dense' if rel_pct < 0 else 'more dense'} than the "
                f"{pnt_pct:.4f}% Prime Number Theorem baseline). Evaluating S(H) = prod_q (1 - nu_q(H)/q)/(1 - 1/q)^{k_eff} "
                f"gives S(H) = {s_disp} and a joint k-tuple occurrence probability of {d_pct_disp}."
            )
        elif k >= 5:
            rarity_tier = "HIGHLY RARE CONSTELLATION (5 <= k <= 9)"
            rarity_detail = (
                f"{hl_formula_line}\n\n"
                f"{density_regime_line}\n\n"
                f"This {k}-prime multiplet spans {span:,} integers at {emp_pct:.4f}% prime density "
                f"({abs(rel_pct):.2f}% {'less dense' if rel_pct < 0 else 'more dense'} than the {pnt_pct:.4f}% PNT baseline). "
                f"Its exact Hardy-Littlewood singular series evaluates to S(H) = {s_disp} (joint density {d_pct_disp})."
            )
        elif k >= 3:
            rarity_tier = "UNCOMMON COUPLED TRIPLET / QUADRUPLET (3 <= k <= 4)"
            rarity_detail = (
                f"{hl_formula_line}\n\n"
                f"{density_regime_line}\n\n"
                f"A {k}-node prime constellation spanning {span:,} integers ({emp_pct:.4f}% span density; "
                f"{abs(rel_pct):.2f}% {'less dense' if rel_pct < 0 else 'more dense'} than the {pnt_pct:.4f}% PNT baseline) "
                f"with exact Hardy-Littlewood singular series S(H) = {s_disp} ({d_pct_disp} occurrence rate)."
            )
        elif k == 2:
            rarity_tier = "CLASSIC BOUND PAIR (k = 2)"
            rarity_detail = (
                f"{hl_formula_line}\n\n"
                f"{density_regime_line}\n\n"
                f"A two-prime bound state separated by gap {span:,} ({emp_pct:.4f}% span density; "
                f"{abs(rel_pct):.2f}% {'less dense' if rel_pct < 0 else 'more dense'} than the {pnt_pct:.4f}% PNT baseline), "
                f"with exact singular series S(H) = {s_disp} and predicted pair density {d_pct_disp}."
            )
        else:
            rarity_tier = "BASELINE ISOLATED SINGLET (k = 1)"
            rarity_detail = (
                f"{hl_formula_line}\n\n"
                f"{density_regime_line}\n\n"
                f"An uncoupled prime node with no active bridge neighbors in the current filter window. "
                f"For k = 1, S({{0}}) = 1.000000 and single primes occur at the Prime Number Theorem density of {pnt_pct:.4f}%."
            )

        if k == 1:
            cluster_desc = (
                f"\nPrime {p0} sits as an isolated vertex in the arithmetic bridge graph, decoupled from adjacent "
                f"primes under the currently enabled gap and algebraic relations."
            )
        else:
            cluster_desc = (
                f"\nThis cluster binds {k} primes [{comp[0]} .. {comp[-1]}] across a total diameter of {span} "
                f"using {total_edges} arithmetic bridge(s) ({bridge_str}). Its members occupy {len(mod30_slots)} of the 8 "
                f"admissible coprime residue classes modulo 30 ({mod30_slots}), forming an admissible sieve pattern "
                f"that avoids automatic divisibility by 2, 3, and 5."
            )
        if k == 1:
            physics_desc = (
                f"In the Berry-Keating / Montgomery-Odlyzko quantum chaos picture, isolated primes behave like "
                f"uncorrelated energy levels experiencing standard Gaussian Unitary Ensemble (GUE) level repulsion. "
                f"At p = {p0}, the Riemann-Zeta explicit-formula wave superposition evaluates to Psi_137 = {mean_psi:+.4f} "
                f"at phase sector {mean_phi_deg:.1f} deg."
            )
        else:
            repulsion_note = (
                "strong sub-Poissonian bunching (s < 0.5), temporarily overcoming GUE level repulsion via constructive zeta-zero interference"
                if gue_s < 0.5 else
                "near-Wigner level spacing (s >= 0.5), balancing GUE eigenvalue repulsion against arithmetic sieve constraints"
            )
            coherence_note = (
                "high Kuramoto phase-locking (R >= 0.70), indicating the Riemann zeros oscillate nearly in-phase across every member"
                if R_coh >= 0.70 else
                ("moderate phase alignment (0.35 <= R < 0.70), producing a partial standing-wave beat across the cluster"
                 if R_coh >= 0.35 else
                 "broad phase dispersion (R < 0.35), where multi-frequency zeta harmonics interfere across a wider diameter")
            )
            physics_desc = (
                f"Across the {k} selected primes [{comp[0]} .. {comp[-1]}], the Montgomery-Odlyzko GUE correspondence exhibits {repulsion_note} "
                f"(normalized spacing s = {gue_s:.3f}, Wigner density P_GUE(s) = {gue_p:.4f}). "
                f"Across the {k} nodes, the Riemann-Zeta wave field shows {coherence_note}, yielding a mean "
                f"superposition amplitude of Psi_137 = {mean_psi:+.4f} (peak {max_psi:+.4f}). "
                f"In quadratic spin terms, {pyth_cnt} Pythagorean (4k+1, sum-of-two-squares) and {eis_cnt} Eisenstein (4k+3, inert) "
                f"states produce a net arithmetic spin of {net_spin:+d}."
            )

        if k == 1:
            chord_type = "Single Fundamental Tone (Isolated Node)"
        elif R_coh >= 0.75:
            chord_type = "Phase-Locked Octaves & Perfect Fifths (High Coherence)"
        elif R_coh >= 0.40:
            chord_type = "Harmonic Triad / Resonant Overtones"
        else:
            chord_type = "Broad-Spectrum Standing-Wave Polychord"

        regime = (
            "GLOBAL PERCOLATION WEB (k >= 10)" if k >= 10 else
            ("COUPLED PRIME CONSTELLATION (3 <= k <= 9)" if k >= 3 else
             ("BOUND PAIR (k = 2)" if k == 2 else "ISOLATED GUE SINGLET (k = 1)"))
        )

        return self._format_dossier_spacing_and_order(
            f"PATTERN TYPE MEANING:\n"
            f"CLUSTER REGIME: {regime}\n"
            f"RARITY TIER: {rarity_tier}\n"
            f"\nSPECTRAL & COHERENCE METRICS:\nCluster Size (k): {k} coupled primes | Internal Bridges: {total_edges}\n"
            f"Bridge Breakdown: {bridge_str}\n"
            f"Prime Range: [{comp[0]} .. {comp[-1]}] (Diameter: {span} | Mean Step: {mean_gap:.2f})\n"
            f"Riemann-Zeta Phase Coherence (R): {R_coh:.4f} (Mean Sector: {mean_phi_deg:.1f} deg)\n"
            f"Wave Superposition (Psi_137): Mean = {mean_psi:+.4f} | Peak = {max_psi:+.4f}\n"
            f"GUE Quantum Chaos Spacing: s = {gue_s:.3f} | Wigner P_GUE(s) = {gue_p:.4f}\n"
            f"Mod-30 Coprime Slots ({len(mod30_slots)}/8): {mod30_slots}\n"
            f"Spin & Quadratic Parity: {pyth_cnt} Pythagorean (4k+1) vs {eis_cnt} Eisenstein (4k+3) [Net Spin: {net_spin:+d}]\n"
            f"Harmonic Chord Signature: {chord_type}\n"
            f"{cluster_desc}\n\n"
            f"STATISTICAL RARITY & HARDY-LITTLEWOOD DENSITY:\n"
            f"{rarity_detail}\n\n"
            f"PHYSICS & QUANTUM CHAOS BEHIND THIS CLUSTER:\n"
            f"{physics_desc}\n"
            + self._compute_cluster_quantum_metrics(comp, edges_by_type)
            + self._build_cluster_bridging_explanation(p0, comp, total_edges, bridge_str)
            + self._build_quantum_chaos_prime_section(int(self.data["primes"][idx]))
            + self._build_superposition_prime_section(int(self.data["primes"][idx]))
            + self._build_cluster_inventory_section(comp, comp_set, edges_by_type)
            + self._build_prp_file_dossier(p0)
            + self._build_discrete_spectral_dossier(p0)
            + (self._build_quantum_jump_dossier(p0) if (getattr(self, "chk_quantum_jumps", None) is not None and self.chk_quantum_jumps.isChecked()) else "")
            + (self._build_absorption_dossier(p0) if (getattr(self, "chk_absorption_lines", None) is not None and self.chk_absorption_lines.isChecked()) else "")
        )
    def _get_pinned_cluster_info(self, idx):
        if not self.data or idx is None or idx >= len(self.data["primes"]):
            return [], 0.0, 0
        primes = self.data["primes"]
        p0 = int(primes[idx])
        p_to_idx = self.data.get("p_to_idx", {})
        adj = {}
        for pairs in self.data.get("edges_by_type", {}).values():
            for a, b in pairs:
                ia, ib = int(a), int(b)
                adj.setdefault(ia, []).append(ib)
                adj.setdefault(ib, []).append(ia)
        comp = []
        visited = {p0}
        stack = [p0]
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in adj.get(cur, ()):
                if nxt not in visited and nxt in p_to_idx:
                    visited.add(nxt)
                    stack.append(nxt)
        comp.sort()
        phi = self.data.get("phi")
        if phi is not None and len(comp) > 0:
            angles = [_safe_float(phi[p_to_idx[q]]) for q in comp if q in p_to_idx]
            R_coh = abs(sum(complex(math.cos(a), math.sin(a)) for a in angles)) / max(len(angles), 1)
        else:
            R_coh = 0.0
        spin_sum = sum((1 if (q % 4 == 1) else (-1 if (q % 4 == 3) else 0)) for q in comp)
        return comp, R_coh, spin_sum
        if getattr(self, "pinned_idx", None) is not None and self.data:
            p_comp, _, _ = self._get_pinned_cluster_info(self.pinned_idx)
            p_to_idx = self.data.get("p_to_idx", {})
            c_indices = [p_to_idx[q] for q in p_comp if q in p_to_idx and p_to_idx[q] < len(pts)]
            if c_indices:
                if not hasattr(self, "_pinned_cluster_scatter"):
                    self._pinned_cluster_scatter = pg.ScatterPlotItem(pxMode=True)
                    self._pinned_cluster_scatter.setZValue(95)
                    self.plot.addItem(self._pinned_cluster_scatter)
                spots = []
                for ci in c_indices:
                    is_anchor = (ci == self.pinned_idx)
                    spots.append({
                        "pos": (_safe_float(pts[ci, 0]), _safe_float(pts[ci, 1])),
                        "size": 15 if is_anchor else 10,
                        "brush": pg.mkBrush("#facc15" if is_anchor else "#38bdf8"),
                        "pen": pg.mkPen("#ffffff" if is_anchor else "#0284c7", width=2.0 if is_anchor else 1.2),
                    })
                self._pinned_cluster_scatter.setData(spots)
                self._pinned_cluster_scatter.show()
        elif hasattr(self, "_pinned_cluster_scatter"):
            self._pinned_cluster_scatter.hide()

    def _on_mouse_moved(self, scene_pos):
        if getattr(self, '_orbit_dragging', False) or getattr(self, '_in_redraw', False):
            return
        import time as _thov
        _nh = _thov.monotonic()
        if (_nh - getattr(self, '_last_hover_ts', 0.0)) < 0.025:
            return
        self._last_hover_ts = _nh
        if False and getattr(self, "enable_3d_all", False):
            buttons = QtWidgets.QApplication.mouseButtons()
            if (buttons & QtCore.Qt.RightButton) or ((buttons & QtCore.Qt.LeftButton) and (QtWidgets.QApplication.keyboardModifiers() & QtCore.Qt.ControlModifier)):
                if getattr(self, "_last_drag_pos", None) is not None:
                    dx = scene_pos.x() - self._last_drag_pos.x()
                    dy = scene_pos.y() - self._last_drag_pos.y()
                    self.globe_yaw = getattr(self, "globe_yaw", 0.45) + dx * 0.008
                    self.globe_pitch = max(-1.45, min(1.45, getattr(self, "globe_pitch", 0.35) + dy * 0.008))
                    self._last_drag_pos = scene_pos
                    self.redraw()
                    return
                self._last_drag_pos = scene_pos
            else:
                self._last_drag_pos = None
        self.last_mouse_scene_pos = scene_pos
        if hasattr(self, "hover_timer") and self.hover_timer is not None:
            if not self.hover_timer.isActive():
                self.hover_timer.start(16)
        else:
            self._process_hover()

    def _get_hover_kdtree(self, sx, sy, vis_mask):
        vis_idx = np.flatnonzero(vis_mask)
        if vis_idx.size == 0:
            return None, vis_idx
        sig = (
            int(vis_idx.size),
            int(vis_idx[0]),
            int(vis_idx[-1]),
            round(float(sx[vis_idx[0]]), 2),
            round(float(sy[vis_idx[-1]]), 2),
        )
        cache = getattr(self, "_hover_tree_cache", None)
        if cache is not None and cache[0] == sig:
            return cache[1], cache[2]
        pts = np.column_stack((sx[vis_idx], sy[vis_idx]))
        tree = _cKDTree(pts) if _cKDTree is not None else pts
        self._hover_tree_cache = (sig, tree, vis_idx)
        return tree, vis_idx

    def _process_hover(self):
        try:
            if not self.data or self.vis_pts is None or len(self.vis_pts) == 0 or self.last_mouse_scene_pos is None:
                return
            vb = self.plot.getPlotItem().getViewBox()
            if not vb.sceneBoundingRect().contains(self.last_mouse_scene_pos):
                self.hovered_idx = None
                self.tooltip.hide()
                return

            mouse_pt = vb.mapSceneToView(self.last_mouse_scene_pos)
            px_size = vb.viewPixelSize()
            tol = 22.0 * max(abs(px_size[0]), abs(px_size[1]))

            dists = np.hypot(self.vis_pts[:, 0] - mouse_pt.x(), self.vis_pts[:, 1] - mouse_pt.y())
            tree_pos = int(np.argmin(dists))
            dist = _safe_float(dists[tree_pos])

            idx = None
            if dist <= tol and hasattr(self, "visible_indices") and tree_pos < len(self.visible_indices):
                idx = int(self.visible_indices[tree_pos])
            elif dist <= tol and tree_pos < len(self.data["primes"]):
                idx = tree_pos

            if idx is not None:
                self.hovered_idx = idx
                tx, ty = _safe_float(self.vis_pts[tree_pos, 0]), _safe_float(self.vis_pts[tree_pos, 1])
                self.tooltip.setAcceptedMouseButtons(QtCore.Qt.NoButton)
                self.tooltip.setPos(tx, ty)
                self.tooltip.setText(self._format_prime_summary(idx, short=True))
                self.tooltip.show()
                if hasattr(self, "_update_gue_for_prime"):
                    self._update_gue_for_prime(idx, "HOVER")
                if not getattr(self, "_opening_info_text", None) and not self.info_panel.toPlainText().startswith("HOVER TRACEBACK"):
                    self._opening_info_text = self.info_panel.toPlainText()
            else:
                self.hovered_idx = None
                self.tooltip.hide()
        except Exception as exc:
            self.info_panel.setText(f"HOVER TRACEBACK:\n{exc}\n\n{traceback.format_exc()}")

    def _select_prime_at_scene_pos(self, scene_pos):
        if not self.data or self.vis_pts is None or len(self.vis_pts) == 0 or scene_pos is None:
            return False
        vb = self.plot.getPlotItem().getViewBox()
        if not vb.sceneBoundingRect().contains(scene_pos):
            return False
        mouse_pt = vb.mapSceneToView(scene_pos)
        px_size = vb.viewPixelSize()
        tol = 24.0 * max(abs(px_size[0]), abs(px_size[1]))
        dists = np.hypot(self.vis_pts[:, 0] - mouse_pt.x(), self.vis_pts[:, 1] - mouse_pt.y())
        tree_pos = int(np.argmin(dists))
        if _safe_float(dists[tree_pos]) > tol:
            return False
        idx = int(self.visible_indices[tree_pos]) if (hasattr(self, "visible_indices") and tree_pos < len(self.visible_indices)) else tree_pos
        if 0 <= idx < len(self.data["primes"]):
            self.hovered_idx = idx
            self.pinned_idx = idx
            if hasattr(self, "_update_gue_for_prime"):
                self._update_gue_for_prime(idx, "PINNED")
            self.info_panel.setText("PINNED CLUSTER (Right-click to unpin):\n" + self._format_prime_summary(self.pinned_idx, short=False))
            self.redraw()
            return True
        return False

    def _on_mouse_clicked(self, ev):
        if ev.button() == QtCore.Qt.LeftButton:
            if self.hovered_idx is not None:
                self.pinned_idx = self.hovered_idx
                if hasattr(self, "_update_gue_for_prime"):
                    self._update_gue_for_prime(self.pinned_idx, "PINNED")
                self.info_panel.setText("PINNED CLUSTER (Right-click to unpin):\n" + self._format_prime_summary(self.pinned_idx, short=False))
                self.redraw()
            else:
                self._select_prime_at_scene_pos(ev.scenePos())
        elif ev.button() == QtCore.Qt.RightButton and (self.pinned_idx is not None or self.pattern_members or getattr(self, "prp_beacons", None)):
            self.pinned_idx = None
            self.pattern_members = []
            self.prp_beacons = []
            if getattr(self, "_opening_info_text", None) and getattr(self, "info_panel", None) is not None:
                self.info_panel.setText(self._opening_info_text)
            self.redraw()

    def jump_to_prime(self):
        if not self.data:
            return
        raw = self.search_box.text().strip()
        if not raw.isdigit():
            return
        val = int(raw)
        idx = self.data["p_to_idx"].get(val)
        if idx is None:
            idx = min(range(len(self.data["primes"])), key=lambda i: abs(int(self.data["primes"][i]) - val))
        self.pinned_idx = idx
        self._update_gue_for_prime(idx, "PINNED")

        # If 3D mode is active, rotate globe_yaw & globe_pitch so the target prime faces directly front-center
        if getattr(self, "enable_3d_all", False):
            n_tot = max(len(self.data["primes"]), 1)
            pts_base = self.data["views"][self.view_combo.currentText()]
            bx, by = float(pts_base[idx, 0]), float(pts_base[idx, 1])
            u_idx = (idx + 0.5) / n_tot
            y0 = 1.0 - 2.0 * u_idx
            r_ring = math.sqrt(max(0.0, 1.0 - y0 * y0))
            th0 = math.atan2(by, bx)
            x0 = r_ring * math.cos(th0)
            z0 = r_ring * math.sin(th0)
            # Rotate yaw so (x1=0, z1=r_ring > 0), then pitch so (y2=0, z2=1.0)
            yaw = -math.atan2(x0, z0)
            self.globe_yaw = yaw
            self.globe_pitch = -math.atan2(y0, r_ring)

        self.redraw()

        # Read the exact screen coordinates that redraw() actually plotted
        drawn = getattr(self, "_last_drawn_pts", None)
        if drawn is not None and idx < len(drawn) and np.all(np.isfinite(drawn[idx])):
            x, y = float(drawn[idx, 0]), float(drawn[idx, 1])
        else:
            pts = self.data["views"][self.view_combo.currentText()]
            x, y = float(pts[idx, 0]), float(pts[idx, 1])

        self.plot.setXRange(x - 0.08, x + 0.08, padding=0.0)
        self.plot.setYRange(y - 0.08, y + 0.08, padding=0.0)
        self.info_panel.setText("ZOOMED & PINNED:\n" + self._format_prime_summary(idx, short=False))

    def _classify_prime_types(self, p, comp, links):
        tags = []
        s = str(p)
        if len(s) >= 1000:
            tags.append(f"Titanic Prime ({len(s):,}d)")
        elif len(s) >= 100:
            tags.append(f"Mega-Prime ({len(s)}d)")
        if len(s) >= 3 and s == s[::-1]:
            tags.append("Palindromic Prime")

        alg = _classify_algebraic_form(p)
        if alg:
            tags.append(alg.split(":")[0])

        pset = set(self.data["primes"])
        if (2 * p + 1) in pset:
            tags.append("Sophie Germain Prime (2p+1 in set)")
        if (p - 1) % 2 == 0 and ((p - 1) // 2) in pset:
            tags.append("Safe Prime ((p-1)/2 in set)")
        if (p + 2) in pset or (p - 2) in pset:
            tags.append("Twin Prime (dp=2)")
        if (p + 4) in pset or (p - 4) in pset:
            tags.append("Cousin Prime (dp=4)")
        if (p + 6) in pset or (p - 6) in pset:
            tags.append("Sexy Prime (dp=6)")
        if (p + 8) in pset or (p - 8) in pset:
            tags.append("Gap-8 Prime (dp=8)")

        if p % 4 == 1:
            tags.append("Pythagorean / Fermat 4k+1 (Sum of 2 Squares)")
        elif p % 4 == 3:
            tags.append("Gaussian / Blum 4k+3 Inert Prime")

        if p % 6 == 1:
            tags.append("Eisenstein 6k+1")
        elif p % 6 == 5:
            tags.append("Eisenstein 6k-1")

        return tags

    def _format_prime_summary(self, idx, short=False):
        p = self.data["primes"][idx]
        comp = self.data["comp_map"][p]
        lbl = self.data["labels"][idx]
        srcs = ", ".join(self.data["source_map"].get(p, ["Unknown"])[:3])
        links = [f"{eq} -> {q}" for _, q, eq in self.data["adj"][p]]
        is_mega = hasattr(p, "exact_digits")
        dig_cnt = _prime_digit_count(p)
        p_short = _prime_short_label(p) if is_mega else (str(p) if len(str(p)) <= 24 else str(p)[:10] + "..." + str(p)[-10:])
        if short:
            lstr = (" | " + ", ".join(links[:2])) if links else ""
            return f"p = {p_short} ({dig_cnt:,}d, mod30={int(p)%30})\n{lbl} (k={len(comp)}){lstr}"

        full_links = "\n".join(f"  * {l}" for l in links) or "  * None (Isolated)"
        lat_v, lon_v = self.data["lat_deg"][idx], self.data["lon_deg"][idx]
        ln_val = _safe_float(self.data["ln_p"][idx])
        if is_mega:
            bits = int(ln_val / 0.6931471805599453) + 1
            hw_str = "MegaPrime Symbolic"
        else:
            bits = int(p).bit_length()
            hw = int(p).bit_count() if hasattr(int(p), "bit_count") else bin(int(p)).count("1")
            hw_str = f"{hw}/{bits}"
        if not is_mega and int(p) < 10**15:
            li_str = f"{approx_li(_safe_float(p)):,.1f}"
        else:
            log10_li = (ln_val - _safe_log(max(ln_val, 1.0001))) / _safe_log(10.0)
            li_str = f"~10^{log10_li:.2f}"
        coulomb = self.data["coulomb_tension"][idx]
        ptypes = self._classify_prime_types(p, comp, links) if not is_mega else ["41M+ Digit Concatenated Survivor (10B Sieve Passed)", f"mod 30 Residue: {int(p)%30}"]
        if not is_mega:
            ptypes.extend([r.replace("    -> ", "") for r in get_conditional_category_descriptions_for_prime(int(p), getattr(self, "hunted_patterns", None) or [])])
        type_block = "\n".join(f"  * {t}" for t in ptypes) if ptypes else "  * General Odd Prime"
        p_disp = f"{p.expr_str} [{p.head_str[:12]}...{p.tail_str[-12:]}]" if is_mega else (str(p) if len(str(p)) <= 48 else f"{str(p)[:20]}...{str(p)[-20:]}")
        const_name = name_constellation_structure(comp)
        primes_arr = self.data["primes"]
        gap_next = (int(primes_arr[idx + 1]) - int(p)) if (not is_mega and idx + 1 < len(primes_arr) and not hasattr(primes_arr[idx + 1], "exact_digits")) else 0
        cramer_m = (gap_next / max(ln_val, 1e-6)) if gap_next > 0 else 0.0

        chord_type, n_info = describe_musical_cluster(comp, self.data["phi"], self.data["p_to_idx"])
        music_lines = "\n".join(f"  * {_prime_short_label(x) if hasattr(x, 'exact_digits') else x}: Note {n_str} ({freq:.1f} Hz, MIDI {m})" for x, n_str, freq, m in n_info[:10])

        ent_members_lines = []
        p_to_idx = self.data["p_to_idx"]
        for m_val in comp[:16]:
            m_idx = p_to_idx[m_val]
            m_lbl = self.data["labels"][m_idx]
            m_spin = "+1/2" if int(m_val) % 4 == 1 else "-1/2"
            m_disp = _prime_short_label(m_val) if hasattr(m_val, "exact_digits") else (str(m_val) if len(str(m_val)) <= 26 else f"{str(m_val)[:10]}...{str(m_val)[-10:]}")
            m_links = ", ".join(eq for _, _, eq in self.data["adj"][m_val]) or "bridge-node"
            ent_members_lines.append(
                f"  * {m_disp} ({_prime_digit_count(m_val):,}d) | {m_lbl} | mod30={int(m_val)%30} | spin={m_spin} | [{m_links}]"
            )
        ent_block = "\n".join(ent_members_lines)

        try:
            cluster_hunt_txt = self._build_pinned_cluster_hunt_dossier(idx)
        except Exception as _he:
            cluster_hunt_txt = f"SPECTRAL & RIEMANN PHASE:\nln(N) = {ln_val:,.4f} | Phase Sector = {self.data['lon_deg'][idx]:.1f} deg | Coherence R = {self.data['R'][idx]:.4f}\n\n"

        return self._format_dossier_spacing_and_order(
            f"PRIME: {p_disp}\n"
            f"Source: {srcs}\n"
            f"Digits: {dig_cnt:,} | Bits: {'~' if is_mega else ''}{bits:,} ({hw_str})\n"
            f"Constellation / Cluster Name: {const_name}\n"
            f"Topology Class: {lbl} | mod 30: {int(p) % 30} | Next Gap: {gap_next} (Merit: {cramer_m:.3f})\n\n"
            f"Prime Type & Algebraic Classification:\n{type_block}\n\n"
            + cluster_hunt_txt + f"Entangled / Connected Cluster Members (k={len(comp)}):\n{ent_block}\n\n"
        )

    def _install_360_globe_orbit(self):
        self.enable_3d_all = True
        self.globe_yaw = float(getattr(self, "globe_yaw", 0.48))
        self.globe_pitch = float(getattr(self, "globe_pitch", 0.34))

        chk = None
        for attr in ("chk_3d", "chk_3d_all", "mode_3d_chk", "cb_3d"):
            if hasattr(self, attr):
                chk = getattr(self, attr)
                break
        if chk is not None and not chk.isChecked():
            chk.blockSignals(True)
            chk.setChecked(True)
            chk.blockSignals(False)

        plot_w = getattr(self, "plot", None)
        if plot_w is None:
            return

        def _sync_3d_mode(checked=True):
            self.enable_3d_all = bool(checked)
            vb = plot_w.getViewBox() if hasattr(plot_w, "getViewBox") else None
            if vb is not None and hasattr(vb, "setMouseEnabled"):
                vb.setMouseEnabled(x=not self.enable_3d_all, y=not self.enable_3d_all)
            if hasattr(self, "redraw"):
                self.redraw()

        if chk is not None and not getattr(chk, "_orbit3d_wired", False):
            chk._orbit3d_wired = True
            chk.toggled.connect(_sync_3d_mode)
        _sync_3d_mode(True)

        vp = plot_w.viewport() if hasattr(plot_w, "viewport") else plot_w
        if vp is None or getattr(vp, "_orbit_360_installed", False):
            return
        vp._orbit_360_installed = True
        self._orbit_dragging = False
        self._orbit_last_pos = None

        class _GlobeOrbitFilter(QtCore.QObject):
            def __init__(self, win):
                super().__init__(win)
                self.win = win

            def eventFilter(self, obj, ev):
                et = ev.type()
                if et == QtCore.QEvent.Type.MouseButtonPress and ev.button() == QtCore.Qt.MouseButton.LeftButton:
                    if getattr(self.win, "enable_3d_all", False):
                        self.win._orbit_dragging = True
                        self.win._orbit_moved = False
                        pos0 = ev.position() if hasattr(ev, "position") else ev.pos()
                        self.win._orbit_press_pos = pos0
                        self.win._orbit_last_pos = pos0
                        return True
                elif et == QtCore.QEvent.Type.MouseMove and getattr(self.win, "_orbit_dragging", False):
                    cur_pos = ev.position() if hasattr(ev, "position") else ev.pos()
                    press_pos = getattr(self.win, "_orbit_press_pos", cur_pos)
                    last_pos = getattr(self.win, "_orbit_last_pos", None)
                    if abs(float(cur_pos.x() - press_pos.x())) + abs(float(cur_pos.y() - press_pos.y())) > 3.0:
                        self.win._orbit_moved = True
                    if last_pos is not None and getattr(self.win, "_orbit_moved", False):
                        dx = float(cur_pos.x() - last_pos.x())
                        dy = float(cur_pos.y() - last_pos.y())
                        self.win._orbit_last_pos = cur_pos
                        if abs(dx) > 0.0 or abs(dy) > 0.0:
                            sens = 0.0085
                            self.win.globe_yaw = float(getattr(self.win, "globe_yaw", 0.48)) + dx * sens
                            self.win.globe_pitch = float(getattr(self.win, "globe_pitch", 0.34)) + dy * sens
                            import time as _t_orb
                            _now_orb = _t_orb.monotonic()
                            if (_now_orb - getattr(self.win, "_last_orbit_draw", 0.0)) >= 0.016:
                                self.win._last_orbit_draw = _now_orb
                                if hasattr(self.win, "redraw"):
                                    self.win.redraw()
                            return True
                elif et == QtCore.QEvent.Type.MouseButtonRelease and ev.button() == QtCore.Qt.MouseButton.LeftButton:
                    if getattr(self.win, "_orbit_dragging", False):
                        was_moved = getattr(self.win, "_orbit_moved", False)
                        rel_pos = ev.position() if hasattr(ev, "position") else ev.pos()
                        self.win._orbit_dragging = False
                        self.win._orbit_moved = False
                        self.win._orbit_last_pos = None
                        if not was_moved:
                            scene_pt = self.win.plot.mapToScene(int(rel_pos.x()), int(rel_pos.y()))
                            self.win._select_prime_at_scene_pos(scene_pt)
                        elif hasattr(self.win, "redraw"):
                            self.win.redraw()
                        return True
                return False

        self._globe_orbit_filter = _GlobeOrbitFilter(self)
        vp.installEventFilter(self._globe_orbit_filter)

    def _set_exclusive_prime_source_mode(self, active_attr):
        for attr in ("chk_baseline", "chk_show_all_primes", "chk_file_primes"):
            if attr != active_attr and hasattr(self, attr):
                cb = getattr(self, attr)
                if cb is not None and cb.isChecked():
                    cb.blockSignals(True)
                    cb.setChecked(False)
                    cb.blockSignals(False)

    def _on_show_all_primes_toggled(self, checked):
        if checked:
            self._set_exclusive_prime_source_mode("chk_show_all_primes")
        if hasattr(self, '_reload_with_db_and_baseline_sync'):
            self._reload_with_db_and_baseline_sync()

    def _on_baseline_toggled(self, checked):
        if checked:
            self._set_exclusive_prime_source_mode("chk_baseline")
        if hasattr(self, '_reload_with_db_and_baseline_sync'):
            self._reload_with_db_and_baseline_sync()

    def _on_file_primes_toggled(self, checked):
        if checked:
            self._set_exclusive_prime_source_mode("chk_file_primes")
        if hasattr(self, '_reload_with_db_and_baseline_sync'):
            self._reload_with_db_and_baseline_sync()

    def _get_ember_cluster_pts(self, pts, z_depth=None):
        import numpy as _np
        if pts is None or len(pts) == 0:
            return pts
        arr_all = _np.asarray(pts, dtype=float)
        n_all = len(arr_all)
        vis_m = self._compute_master_vis_mask(n_all) if hasattr(self, "_compute_master_vis_mask") else _np.ones(n_all, dtype=bool)
        if z_depth is not None and len(z_depth) == n_all:
            vis_m = vis_m & (_np.asarray(z_depth) >= -0.25)
        if not _np.any(vis_m):
            return _np.empty((0, 2), dtype=float)
        base_pts = arr_all[vis_m]

        p_to_idx = self.data.get("p_to_idx", {}) if isinstance(getattr(self, "data", None), dict) else {}
        boost_indices = []

        # Collect constellation members from hunted_patterns and active pattern_members
        for pat in (getattr(self, "hunted_patterns", None) or []):
            if isinstance(pat, dict):
                for m in (pat.get("members") or []):
                    idx = p_to_idx.get(m)
                    if idx is not None and 0 <= idx < len(pts):
                        boost_indices.append(idx)

        for m in (getattr(self, "pattern_members", None) or []):
            idx = p_to_idx.get(m)
            if idx is not None and 0 <= idx < len(pts):
                boost_indices.append(idx)

        # Also boost dense prime-constellation edge endpoints (twin, cousin, sexy, Sophie Germain, 2p+-1)
        edges_by_type = self.data.get("edges_by_type", {}) if isinstance(getattr(self, "data", None), dict) else {}
        for pairs in edges_by_type.values():
            for pair in (pairs[:1500] if len(pairs) > 1500 else pairs):
                if len(pair) >= 2:
                    i1 = p_to_idx.get(pair[0])
                    i2 = p_to_idx.get(pair[1])
                    if i1 is not None and 0 <= i1 < len(pts):
                        boost_indices.append(i1)
                    if i2 is not None and 0 <= i2 < len(pts):
                        boost_indices.append(i2)

        if not boost_indices:
            return base_pts
        if len(boost_indices) > 6000:
            boost_indices = boost_indices[::max(1, len(boost_indices) // 6000)]

        idx_arr = _np.array(boost_indices, dtype=int)
        idx_arr = idx_arr[vis_m[idx_arr]]

        if len(idx_arr) == 0:
            return base_pts

        constellation_pts = _np.asarray(pts, dtype=float)[idx_arr]
        # Repeat constellation & cluster hub coordinates (3x) so the KDE / solar ember heatmap
        # concentrates brightest over large prime clusters and constellations
        return _np.vstack([base_pts, constellation_pts, constellation_pts, constellation_pts])




    def _toggle_harmonic_audio_sweep(self, checked=False):
        self._harmonic_audio_active = bool(checked)
        if hasattr(self, "btn_harmonic_audio"):
            self.btn_harmonic_audio.setText("Stop Harmonic Audio" if self._harmonic_audio_active else "Audio")
        if self._harmonic_audio_active:
            if not hasattr(self, "_harmonic_sweep_timer"):
                self._harmonic_sweep_timer = QTimer(self)
                self._harmonic_sweep_timer.timeout.connect(self._step_harmonic_audio_sweep)
            if not hasattr(self, "_harmonic_sweep_cursor"):
                self._harmonic_sweep_cursor = 0
            self._step_harmonic_audio_sweep()
            self._harmonic_sweep_timer.start(480)
        else:
            if hasattr(self, "_harmonic_sweep_timer"):
                self._harmonic_sweep_timer.stop()
                stop_prime_audio_immediately()

    def _step_harmonic_audio_sweep(self):
        if self.data is None:
            return
        primes = self.data.get("primes", [])
        if not primes:
            return
        # Prioritize active pattern members if selected, otherwise sweep all loaded primes like Sweep Hunt
        pat_mems = getattr(self, "pattern_members", None) or []
        p_map = self.data.get("p_to_idx", {})
        if pat_mems:
            sweep_indices = [p_map[int(m)] for m in pat_mems if str(m).isdigit() and int(m) in p_map]
        else:
            sweep_indices = []
        if not sweep_indices:
            sweep_indices = list(range(len(primes)))

        cur = int(getattr(self, "_harmonic_sweep_cursor", 0)) % len(sweep_indices)
        idx = sweep_indices[cur]
        self._harmonic_sweep_cursor = (cur + 1) % len(sweep_indices)

        p_val = primes[idx]
        self.pinned_idx = idx
        self.hover_idx = idx
        chord_lbl = play_prime_harmonic_chord_async(p_val, duration_sec=0.38)

        if hasattr(self, "_format_prime_summary") and hasattr(self, "info_panel"):
            summary = self._format_prime_summary(p_val, idx)
            self.info_panel.setPlainText(
                f"=== HARMONIC AUDIO SWEEP [{cur + 1}/{len(sweep_indices)}] ===\n"
                f"Acoustic Prime Chord: {chord_lbl}\n\n" + summary
            )
        if hasattr(self, "statusBar"):
            self.statusBar().showMessage(f"Harmonic Audio [{cur + 1}/{len(sweep_indices)}] | p={p_val} | {chord_lbl}", 3000)
        if hasattr(self, "redraw"):
            self.redraw()

def _primehunt_child_worker_entry():
    import sys, pickle, math as _m
    sys.setrecursionlimit(25000)
    if hasattr(sys, "set_int_max_str_digits"):
        try:
            sys.set_int_max_str_digits(0)
        except Exception:
            pass
    req_path = sys.argv[2]
    res_path = sys.argv[3]
    with open(req_path, "rb") as f:
        req = pickle.load(f)
    filepaths = req["filepaths"]
    max_primes = req["max_primes"]
    n_zeros = req["n_zeros"]
    stat_path = req.get("stat_path", "")

    def _report(pct, msg):
        if not stat_path:
            return
        try:
            with open(stat_path, "w", encoding="utf-8") as sf:
                sf.write(f"{pct}|{msg}")
        except Exception:
            pass

    try:
        _report(15, f"Parsing & verifying primes from {len(filepaths)} file(s)...")
        def _parse_cb(arg1, arg2="", arg3=""):
            if isinstance(arg2, str):
                p_val = 15 + int(38 * min(1.0, max(0.0, float(arg1) / 65.0)))
                _report(p_val, arg2 or "Parsing prime file(s)...")
            elif isinstance(arg2, (int, float)) and arg2 > 0:
                p_val = 15 + int(38 * min(1.0, float(arg1) / float(arg2)))
                _report(p_val, f"Parsing {arg1}/{arg2} file(s): {arg3}")
        primes, counts, smap = parse_primes_from_files(filepaths, max_primes=max_primes, progress_cb=_parse_cb)
        if not primes:
            with open(res_path, "wb") as f:
                pickle.dump({"ok": False, "err": "No valid primes found in selected file(s)."}, f)
            return

        _report(55, f"Computing 3D sphere coordinates for {len(primes):,} primes...")
        eff_zeros = min(int(n_zeros), 12) if len(primes) > 25000 else int(n_zeros)
        data = analyze_primes(primes, smap, n_zeros=eff_zeros)

        _report(82, "Scanning constellation & CHSH spectral patterns...")
        _hp_in = data["primes"] if len(data["primes"]) <= 4000 else data["primes"][::max(1, len(data["primes"]) // 4000)]
        patterns = hunt_prime_patterns(_hp_in) or []

        has_bell_cat = any(isinstance(p, dict) and p.get("category") == "CHSH Bell Inequality Violation (|S_CHSH| > 2)" for p in patterns)
        if not has_bell_cat and isinstance(data, dict) and data.get("primes"):
            b_primes = list(data["primes"])
            if len(b_primes) > 8000:
                b_primes = b_primes[::max(1, len(b_primes) // 8000)]
            b_hits = []
            t1, t1p = 0.0, _m.pi / 2.0
            t2, t2p = _m.pi / 4.0, -_m.pi / 4.0
            for idx_b in range(len(b_primes) - 1):
                pa, pb = b_primes[idx_b], b_primes[idx_b + 1]
                fa = _safe_float(pa) if pa.bit_length() <= 52 else _safe_float(pa.bit_length())
                fb = _safe_float(pb) if pb.bit_length() <= 52 else _safe_float(pb.bit_length())
                lna = _m.log(max(fa, 2.0))
                lnb = _m.log(max(fb, 2.0))
                dphi = (lnb - lna) * 14.134725 + ((int(pb % 30) - int(pa % 30)) * _m.pi / 15.0)
                mod_coh = abs(_m.cos((int(pb % 30) - int(pa % 30)) * _m.pi / 15.0))
                gap_dec = _m.exp(-abs(fb - fa) / (12.0 * max(0.5 * (lna + lnb), 1.0)))
                vis = min(1.0, max(0.0, 0.55 * mod_coh + 0.45 * gap_dec))
                conc = max(0.0, (3.0 * vis - 1.0) / 2.0)
                plock = 0.15 * _m.sin(dphi)
                e12 = -vis * _m.cos(t1 - t2 + plock)
                e12p = -vis * _m.cos(t1 - t2p + plock)
                e1p2 = -vis * _m.cos(t1p - t2 + plock)
                e1p2p = -vis * _m.cos(t1p - t2p + plock)
                s_chsh = e12 - e12p + e1p2 + e1p2p
                abs_s = abs(s_chsh)
                if abs_s > 2.0:
                    b_hits.append((abs_s, s_chsh, vis, conc, (e12, e12p, e1p2, e1p2p), [pa, pb]))
            b_hits.sort(key=lambda t: t[0], reverse=True)
            for abs_s, s_chsh, vis, conc, exps, mems in b_hits[:36]:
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

        _report(96, "Serializing verified prime dataset...")
        with open(res_path, "wb") as f:
            pickle.dump({"ok": True, "data": data, "filepaths": filepaths, "counts": counts, "patterns": patterns}, f, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception as exc:
        with open(res_path, "wb") as f:
            import traceback as _tb
            pickle.dump({"ok": False, "err": f"{exc}\n{_tb.format_exc()[-500:]}"}, f, protocol=pickle.HIGHEST_PROTOCOL)


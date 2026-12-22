import sys
if hasattr(sys, "set_int_max_str_digits"):
    try: sys.set_int_max_str_digits(0)
    except Exception: pass
from pyqtgraph.Qt import QtWidgets
from prime_workbench.ui_window import PrimeWorkbenchWindow, _primehunt_child_worker_entry
if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "--child-worker":
        _primehunt_child_worker_entry()
        sys.exit(0)
    app = QtWidgets.QApplication(sys.argv)
    w = PrimeWorkbenchWindow()
    w._reload_with_db_and_baseline_sync()
    w.view_combo.setCurrentText("Golden-Angle Phyllotaxis (Vogel Spiral)")
    w.showMaximized()
    sys.exit(app.exec_())

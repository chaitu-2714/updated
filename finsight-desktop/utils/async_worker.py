from PySide6.QtCore import QThread, Signal


class BackgroundTask(QThread):
    """Run a blocking callable off the Qt UI thread and emit its result or error."""

    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, parent=None, **kwargs):
        super().__init__(parent)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self):
        try:
            result = self._fn(*self._args, **self._kwargs)
            self.finished_ok.emit(result)
        except Exception as exc:  # noqa: BLE001 - forward any service error safely to UI
            self.failed.emit(str(exc))

"""Background work tracking and context-bound UI dispatch."""
import threading

_lock = threading.Lock()
_active = 0


def has_active_tasks():
    with _lock:
        return _active > 0


class WorkerThread(threading.Thread):
    def start(self):
        global _active
        with _lock:
            _active += 1
        try:
            super().start()
        except BaseException:
            with _lock:
                _active -= 1
            raise

    def run(self):
        global _active
        try:
            super().run()
        finally:
            with _lock:
                _active -= 1


class ViewContext:
    def __init__(self, app):
        self.root = app
        self.generation = app.generation
        self.credentials = app.active_context

    def get_auth_data(self):
        return self.credentials[:2]

    def get_target_user(self):
        return self.credentials[2]

    def after(self, delay, callback, *args):
        # Workers never invoke Tcl/Tk; the root drains this queue on its UI thread.
        self.root.ui_queue.put((self.generation, delay, callback, args))

    def __getattr__(self, name):
        return getattr(self.root, name)

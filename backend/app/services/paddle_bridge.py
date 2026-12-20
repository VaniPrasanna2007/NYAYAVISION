"""One bounded local model worker per API process, with PP-OCRv4 fallback."""
import atexit
import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / ".venv-paddle" / ("Scripts/python.exe" if os.name=="nt" else "bin/python")
MODEL_DIR = ROOT / ".paddle-models/official_models"
MODELS = ("en_PP-OCRv5_mobile_rec", "PP-OCRv5_mobile_det", "devanagari_PP-OCRv5_mobile_rec", "te_PP-OCRv3_mobile_rec")
LOCK = threading.Lock()
worker = None
cooldown = 0.
late_since = None


def available():
    return PYTHON.is_file() and all((MODEL_DIR/n/"inference.pdiparams").is_file() for n in MODELS)


def read_lines(proc, output):
    for line in proc.stdout:
        if line.startswith(b"NYV:"):
            output.put(line[4:])
    output.put(None)


@atexit.register
def close():
    global worker, late_since
    if worker and worker.poll() is None:
        worker.kill()
        worker.wait()
    worker = None
    late_since = None


def _start():
    global worker, responses
    responses = queue.Queue()
    worker = subprocess.Popen([str(PYTHON), str(Path(__file__).with_name("paddle_worker.py"))],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    threading.Thread(target=read_lines, args=(worker,responses),daemon=True).start()


def warmup():
    if available() and worker is None:
        with LOCK:
            if worker is None or worker.poll() is not None:
                try:
                    _start()
                except OSError:
                    pass


def predict(path, languages=()):
    global worker, responses, cooldown, late_since
    if not available():
        return None
    with LOCK:
        # Exactly one outstanding request. Drain a late answer before sending
        # any new image so it can never be attributed to another inspection.
        if late_since is not None:
            try:
                responses.get_nowait()
                late_since = None
            except queue.Empty:
                if time.monotonic() - late_since < 45:
                    return None
                close()
        if time.monotonic() < cooldown:
            return None
        try:
            cold = worker is None or worker.poll() is not None
            if cold:
                _start()
            worker.stdin.write((json.dumps(dict(path=str(path),languages=languages))+"\n").encode())
            worker.stdin.flush()
            raw = responses.get(timeout=90 if cold else 35)
            data = json.loads(raw or "{}")
            if not data.get("rows"):
                return None
            return data
        except queue.Empty:
            late_since = time.monotonic()
            return None
        except (OSError, ValueError):
            close()
            cooldown = time.monotonic()+60
            return None

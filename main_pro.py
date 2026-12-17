import os
import sys
import threading
import subprocess
import webview

# PyInstaller (.exe) içindeyken veya normal çalışırken gömülü ffmpeg/web_ui yolunu otomatik bul
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
os.environ["PATH"] = BASE_DIR + os.pathsep + os.environ.get("PATH", "")

from config.settings import OUTPUT_DIR
from config.settings_manager import SettingsManager
from core.pro_pipeline import ProPipeline
from database.db_manager import DatabaseManager


class ProBridgeAPI:
    def __init__(self):
        self._window = None
        self._db = DatabaseManager()

    def set_window(self, window):
        self._window = window

    def get_settings(self):
        return SettingsManager.load()

    def save_settings(self, payload: dict):
        cfg = SettingsManager.load()
        cfg.update(payload)
        SettingsManager.save(cfg)
        return {"ok": True}

    def pick_video(self):
        script = (
            "import tkinter as tk; from tkinter import filedialog; "
            "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True); "
            "p = filedialog.askopenfilename(title='Oyun Kaydı Seç', "
            "filetypes=[('Video', '*.mp4 *.mkv *.mov *.avi')]); "
            "print(p, end='')"
        )
        try:
            res = subprocess.run(
                [sys.executable, "-c", script],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            path = res.stdout.strip()
            if path and os.path.exists(path):
                return {"path": path, "name": os.path.basename(path)}
        except Exception as e:
            print("Dosya seçme hatası:", e)
        return None

    def run_pipeline(self, video_path: str, options: dict):
        def worker():
            def on_prog(pct, msg):
                safe = str(msg).replace("'", "").replace("\\", "/")
                try:
                    self._window.evaluate_js(f"updateProgress({pct}, '{safe}')")
                except Exception:
                    pass

            try:
                ProPipeline.run(video_path, options, on_progress=on_prog)
            except Exception as err:
                safe_err = str(err).replace("'", "").replace("\n", " ")
                try:
                    self._window.evaluate_js(f"updateProgress(100, 'Hata: {safe_err}')")
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True).start()
        return {"started": True}

    def get_clips(self):
        rows = self._db.get_recent_clips(limit=30)
        items = []
        for r in rows:
            _, _, clip_path, _, _, hype, mode, _ = r
            if os.path.exists(clip_path):
                items.append({
                    "name": os.path.basename(clip_path),
                    "path": clip_path,
                    "hype": hype,
                    "mode": mode,
                })
        return items

    def open_file(self, path: str):
        if os.path.exists(path):
            os.startfile(path)

    def open_output_folder(self):
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        os.startfile(OUTPUT_DIR)


if __name__ == "__main__":
    api = ProBridgeAPI()
    ui_path = os.path.join(BASE_DIR, "web_ui", "index.html")
    window = webview.create_window(
        "ClipForge AI v5.0 PRO — Auto-Pilot Shorts Studio",
        url=f"file:///{ui_path.replace(os.sep, '/')}",
        js_api=api,
        width=1080,
        height=720,
        min_size=(940, 620),
    )
    api.set_window(window)
    webview.start(gui="edgechromium", debug=False)

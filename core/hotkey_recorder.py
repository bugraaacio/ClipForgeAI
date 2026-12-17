import os
import subprocess
import threading
import time
from datetime import datetime
import keyboard


class HotkeyRecorder:
    """F9 tuşuna basıldığında anlık ekran kaydı alır ve callback fonksiyonuna video yolunu döndürür."""

    def __init__(self, hotkey: str = "f9", duration: int = 20, temp_dir: str = "input_videos", on_recorded=None):
        self.hotkey = hotkey
        self.duration = duration
        self.temp_dir = temp_dir
        self.on_recorded = on_recorded
        self.is_recording = False
        os.makedirs(self.temp_dir, exist_ok=True)

    def start(self):
        keyboard.add_hotkey(self.hotkey, self._trigger_record)

    def stop(self):
        try:
            keyboard.remove_hotkey(self.hotkey)
        except Exception:
            pass

    def _trigger_record(self):
        if self.is_recording:
            return
        self.is_recording = True
        threading.Thread(target=self._record_screen, daemon=True).start()

    def _record_screen(self):
        try:
            ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            out_path = os.path.join(self.temp_dir, f"live_clip_{ts}.mp4")

            command = [
                "ffmpeg",
                "-y",
                "-f", "gdigrab",
                "-framerate", "60",
                "-t", str(self.duration),
                "-i", "desktop",
                "-c:v", "h264_nvenc",
                "-preset", "p4",
                "-cq", "23",
                "-pix_fmt", "yuv420p",
                out_path
            ]

            result = subprocess.run(command, capture_output=True, text=True)

            # NVENC çalışmazsa CPU'ya (libx264) düş
            if result.returncode != 0:
                fallback_cmd = [
                    "ffmpeg",
                    "-y",
                    "-f", "gdigrab",
                    "-framerate", "60",
                    "-t", str(self.duration),
                    "-i", "desktop",
                    "-c:v", "libx264",
                    "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p",
                    out_path
                ]
                result = subprocess.run(fallback_cmd, capture_output=True, text=True)

            if result.returncode == 0 and os.path.exists(out_path):
                if self.on_recorded:
                    self.on_recorded(out_path)
        finally:
            self.is_recording = False

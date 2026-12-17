import time
import threading
import psutil


SUPPORTED_EXES = {
    "cs2.exe": "CS2",
    "valorant-win64-shipping.exe": "Valorant",
    "league of legends.exe": "League of Legends",
    "gtaiv.exe": "GTA",
    "gta5.exe": "GTA",
    "fc26.exe": "FC / FIFA",
    "fc27.exe": "FC / FIFA",
    "tslgame.exe": "PUBG",
}


class LiveGameWatcher:
    """Arka planda çalışan oyunları psutil ile otomatik tespit eder."""

    def __init__(self, on_game_change=None, poll_interval: float = 3.0):
        self.on_game_change = on_game_change
        self.poll_interval = poll_interval
        self._running = False
        self._thread = None
        self.current_game = None

    @staticmethod
    def detect_running_game() -> str | None:
        for proc in psutil.process_iter(["name"]):
            try:
                name = (proc.info["name"] or "").lower()
                if name in SUPPORTED_EXES:
                    return SUPPORTED_EXES[name]
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return None

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def _loop(self):
        while self._running:
            detected = self.detect_running_game()
            if detected != self.current_game:
                self.current_game = detected
                if self.on_game_change:
                    self.on_game_change(detected)
            time.sleep(self.poll_interval)

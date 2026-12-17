import json
import os

SETTINGS_FILE = "settings.json"

DEFAULT_SETTINGS = {
    "threshold": 0.65,
    "mode": "blur_bg",
    "cam_corner": "Sol Üst",
    "use_gpu": True,
    "normalize_audio": True,
    "auto_sub": True,
    "sub_lang": "TR",
    "sub_color": "Sarı",
    "watermark_enabled": True,
    "watermark_text": "kick.com/pat16nce",
    "live_hotkey_enabled": True,
    "hotkey": "F9",
    "hotkey_duration": "20 sn",
}


class SettingsManager:
    """Kullanıcı ayarlarını settings.json dosyasında otomatik saklar ve yükler."""

    @staticmethod
    def load() -> dict:
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                merged = DEFAULT_SETTINGS.copy()
                merged.update(data)
                return merged
            except Exception:
                pass
        return DEFAULT_SETTINGS.copy()

    @staticmethod
    def save(data: dict):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

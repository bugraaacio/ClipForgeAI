import os
import re


GAME_PROFILES = {
    "CS2": {
        "keywords": [r"\bcs2\b", r"counter[\s_-]*strike", r"\bfaceit\b", r"\besea\b", r"\bcsgo\b"],
        "threshold": 0.65,
        "folder": "CS2",
        "facecam_corner": "Sol Üst",
    },
    "Valorant": {
        "keywords": [r"\bvalorant\b", r"\bvalo\b"],
        "threshold": 0.65,
        "folder": "Valorant",
        "facecam_corner": "Sol Üst",
    },
    "League of Legends": {
        "keywords": [r"\blol\b", r"league[\s_-]*of[\s_-]*legends", r"\baram\b"],
        "threshold": 0.60,
        "folder": "LoL",
        "facecam_corner": "Sol Alt",
    },
    "GTA": {
        "keywords": [r"\bgta\b", r"grand[\s_-]*theft[\s_-]*auto", r"\bfivem\b"],
        "threshold": 0.55,
        "folder": "GTA",
        "facecam_corner": "Sol Üst",
    },
    "FC / FIFA": {
        "keywords": [r"\bfc[\s_-]*2[4-7]\b", r"\bfifa\b", r"\bea[\s_-]*sports[\s_-]*fc\b"],
        "threshold": 0.62,
        "folder": "FC",
        "facecam_corner": "Sağ Üst",
    },
    "PUBG": {
        "keywords": [r"\bpubg\b", r"battlegrounds"],
        "threshold": 0.65,
        "folder": "PUBG",
        "facecam_corner": "Sol Üst",
    },
    "Minecraft": {
        "keywords": [r"\bminecraft\b", r"\bmc\b"],
        "threshold": 0.55,
        "folder": "Minecraft",
        "facecam_corner": "Sol Üst",
    },
}

DEFAULT_PROFILE = {
    "name": "Genel",
    "threshold": 0.65,
    "folder": "Genel",
    "facecam_corner": "Sol Üst",
}


class GameDetector:
    """Video dosya adı ve klasör yoluna göre oyunu otomatik tanır ve profil ayarlarını döndürür."""

    @staticmethod
    def detect(video_path: str) -> dict:
        normalized = video_path.lower()
        for game_name, profile in GAME_PROFILES.items():
            for pattern in profile["keywords"]:
                if re.search(pattern, normalized):
                    return {
                        "name": game_name,
                        "threshold": profile["threshold"],
                        "folder": profile["folder"],
                        "facecam_corner": profile["facecam_corner"],
                    }

        parent_folder = os.path.basename(os.path.dirname(video_path)).lower()
        for game_name, profile in GAME_PROFILES.items():
            for pattern in profile["keywords"]:
                if re.search(pattern, parent_folder):
                    return {
                        "name": game_name,
                        "threshold": profile["threshold"],
                        "folder": profile["folder"],
                        "facecam_corner": profile["facecam_corner"],
                    }

        return DEFAULT_PROFILE.copy()

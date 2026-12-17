import os
import sys

# Eğer .exe olarak çalışıyorsa .exe'nin bulunduğu klasörü, Python olarak çalışıyorsa proje dizinini al
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Klasör Yolları
INPUT_DIR = os.path.join(BASE_DIR, "input_videos")
OUTPUT_DIR = os.path.join(BASE_DIR, "output_clips")
DB_PATH = os.path.join(BASE_DIR, "database", "clipforge.db")

# Ses Analiz ve Klip Kesim Parametreleri
SAMPLE_RATE = 16000
PEAK_THRESHOLD_RATIO = 0.65
MIN_CLIP_DURATION = 15
PRE_PEAK_SECONDS = 8
POST_PEAK_SECONDS = 7
MIN_GAP_BETWEEN_CLIPS = 12

# Video Çıktı Ayarları (9:16 Dikey Shorts/TikTok/Reels)
TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920
VIDEO_FPS = 60

# ⚡ ClipForge AI — Otomatik Hype & 9:16 Shorts Üretim Stüdyosu

**ClipForge AI**, uzun oyun ve yayın kayıtlarını (OBS vb.) ses enerjisi analiziyle tarayarak heyecanlı (hype) anları otomatik tespit eden, 9:16 dikey Shorts/TikTok/Reels formatına dönüştüren ve yerel yapay zeka (Whisper) ile dinamik Türkçe altyazı gömen Python tabanlı bir masaüstü otomasyon yazılımıdır.

## 🚀 Temel Özellikler
- **Akıllı Ses Zirvesi (Hype) Tespiti:** `FFmpeg`, `NumPy` ve `SciPy` kullanarak videonun ses kanalını bellekte analiz eder ve ani ses yükselmelerini yakalar.
- **9:16 Dikey Format Motoru:** Yatay (16:9) kayıtları otomatik olarak `1080x1920` çözünürlüğe uyarlar (*Bulanık Arka Plan* veya *Merkezden Tam Kırpma* modları).
- **Yerel Yapay Zeka Altyazı (Faster-Whisper):** Konuşmaları kelime bazlı zaman damgalarıyla çözer ve kısa, dikkat çekici altyazılar halinde videoya işler.
- **SQLite Veritabanı Yönetimi:** Üretilen tüm kliplerin zaman aralıklarını, hype skorlarını ve dosya yollarını kalıcı olarak saklar.
- **Modern Karanlık Arayüz (CustomTkinter):** Arka plan iş parçacıkları (`threading`) sayesinde arayüzü dondurmadan canlı ilerleme takibi sunar.

## 📂 Proje Mimarisi
```text
ClipForgeAI/
├── main.py                  # Uygulama giriş noktası
├── requirements.txt         # Bağımlılık listesi
├── config/
│   └── settings.py          # Sistem sabitleri ve ses/video parametreleri
├── core/
│   ├── audio_analyzer.py    # RMS ses enerjisi ve zirve tespit motoru
│   ├── video_processor.py   # FFmpeg 9:16 dikey render motoru
│   └── subtitle_engine.py   # Faster-Whisper altyazı üretim ve gömme motoru
├── database/
│   └── db_manager.py        # SQLite veritabanı yöneticisi
└── ui/
    └── app_window.py        # Masaüstü kullanıcı arayüzü

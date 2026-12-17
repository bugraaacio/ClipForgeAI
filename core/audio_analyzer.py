import subprocess
import numpy as np
from scipy.signal import find_peaks
from config.settings import (
    SAMPLE_RATE,
    PEAK_THRESHOLD_RATIO,
    PRE_PEAK_SECONDS,
    POST_PEAK_SECONDS,
    MIN_GAP_BETWEEN_CLIPS
)


class AudioAnalyzer:
    """Video dosyalarındaki ses dalgalarını analiz ederek heyecanlı (hype) anları tespit eder."""

    def __init__(self, threshold_ratio: float = PEAK_THRESHOLD_RATIO):
        self.threshold_ratio = threshold_ratio

    def _extract_audio_pcm(self, video_path: str) -> np.ndarray:
        """FFmpeg kullanarak videonun sesini geçici dosya oluşturmadan doğrudan RAM'e (NumPy array) aktarır."""
        command = [
            "ffmpeg",
            "-i", video_path,
            "-vn",                   # Video akışını yoksay
            "-acodec", "pcm_s16le",  # 16-bit ham PCM ses formatı
            "-ar", str(SAMPLE_RATE), # 16kHz örnekleme hızı
            "-ac", "1",              # Mono kanal
            "-f", "s16le",
            "pipe:1"                 # Çıktıyı doğrudan belleğe yönlendir
        ]

        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL
        )
        raw_audio, _ = process.communicate()

        if not raw_audio:
            raise ValueError(f"Ses verisi okunamadı: {video_path}")

        # Byte verisini normalize edilmiş float dizisine çevir (-1.0 ile 1.0 arası)
        audio_data = np.frombuffer(raw_audio, dtype=np.int16).astype(np.float32) / 32768.0
        return audio_data

    def detect_highlights(self, video_path: str) -> list[dict]:
        """
        Videodaki yüksek ses enerjili (hype) anları bulur ve klip başlangıç/bitiş saniyelerini döndürür.
        """
        audio = self._extract_audio_pcm(video_path)
        total_duration = len(audio) / SAMPLE_RATE

        # Sesi 0.5 saniyelik pencerelere bölerek her pencerenin RMS (ses enerjisi) değerini hesapla
        window_size = int(SAMPLE_RATE * 0.5)
        num_windows = len(audio) // window_size

        if num_windows == 0:
            return []

        reshaped = audio[:num_windows * window_size].reshape((num_windows, window_size))
        rms_energy = np.sqrt(np.mean(reshaped ** 2, axis=1))

        # Eşik değerini belirle ve zirve noktalarını (peaks) tespit et
        max_energy = np.max(rms_energy)
        if max_energy == 0:
            return []

        threshold = max_energy * self.threshold_ratio
        min_distance_windows = int(MIN_GAP_BETWEEN_CLIPS / 0.5)

        peaks, properties = find_peaks(
            rms_energy,
            height=threshold,
            distance=min_distance_windows
        )

        highlights = []
        for idx, peak_window in enumerate(peaks, start=1):
            peak_second = peak_window * 0.5
            start_time = max(0.0, round(peak_second - PRE_PEAK_SECONDS, 2))
            end_time = min(total_duration, round(peak_second + POST_PEAK_SECONDS, 2))
            intensity = round(float(rms_energy[peak_window] / max_energy) * 100, 1)

            highlights.append({
                "clip_id": idx,
                "peak_second": round(peak_second, 2),
                "start_time": start_time,
                "end_time": end_time,
                "duration": round(end_time - start_time, 2),
                "hype_score": intensity
            })

        return highlights

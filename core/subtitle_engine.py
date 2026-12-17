import os
import subprocess
import numpy as np
from faster_whisper import WhisperModel


COLOR_MAP = {
    "Sarı": "&H0000FFFF",
    "Beyaz": "&H00FFFFFF",
    "Neon Yeşil": "&H0000FF66",
    "Açık Mavi": "&H00FFFF00",
}


class SubtitleEngine:
    """Faster-Whisper ile videodaki konuşmaları özelleştirilebilir Shorts altyazılarına dönüştürür."""

    def __init__(self, model_size: str = "small"):
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    @staticmethod
    def _extract_audio_for_whisper(video_path: str) -> np.ndarray:
        command = [
            "ffmpeg",
            "-i", video_path,
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            "-f", "s16le",
            "pipe:1"
        ]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        raw_audio, _ = process.communicate()
        return np.frombuffer(raw_audio, dtype=np.int16).astype(np.float32) / 32768.0

    @staticmethod
    def _format_timestamp(seconds: float) -> str:
        hrs = int(seconds // 3600)
        mins = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int(round((seconds - int(seconds)) * 1000))
        return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"

    def generate_srt(self, video_path: str, language: str = "tr", max_words: int = 3) -> tuple[str, str]:
        """SRT dosyası üretir ve (srt_yolu, tam_transkript_metni) döndürür."""
        audio_array = self._extract_audio_for_whisper(video_path)
        if len(audio_array) == 0:
            return "", ""

        segments, _ = self.model.transcribe(
            audio_array,
            language=language,
            beam_size=5,
            vad_filter=True,
            word_timestamps=True
        )

        srt_path = os.path.splitext(video_path)[0] + ".srt"
        chunk_index = 1
        transcript_parts = []

        with open(srt_path, "w", encoding="utf-8") as f:
            for seg in segments:
                if not seg.words:
                    continue

                for i in range(0, len(seg.words), max_words):
                    word_group = seg.words[i:i + max_words]
                    text = " ".join(w.word.strip() for w in word_group).upper()
                    if not text:
                        continue

                    transcript_parts.append(text)
                    start_ts = self._format_timestamp(word_group[0].start)
                    end_ts = self._format_timestamp(word_group[-1].end)
                    f.write(f"{chunk_index}\n{start_ts} --> {end_ts}\n{text}\n\n")
                    chunk_index += 1

        if chunk_index == 1 and os.path.exists(srt_path):
            os.remove(srt_path)
            return "", ""

        return srt_path, " ".join(transcript_parts)

    def burn_subtitles(
        self,
        video_path: str,
        srt_path: str,
        use_gpu: bool = True,
        color_name: str = "Sarı"
    ) -> str:
        if not srt_path or not os.path.exists(srt_path):
            return video_path

        temp_output = os.path.splitext(video_path)[0] + "_subbed.mp4"
        escaped_srt = srt_path.replace("\\", "/").replace(":", "\\:")
        primary_color = COLOR_MAP.get(color_name, "&H0000FFFF")

        subtitle_style = (
            f"FontName=Arial Black,FontSize=12,Bold=1,PrimaryColour={primary_color},"
            "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,"
            "Alignment=2,MarginV=240"
        )

        encoder_args = (
            ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "21", "-rc", "vbr"]
            if use_gpu
            else ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]
        )

        command = [
            "ffmpeg",
            "-y",
            "-i", video_path,
            "-vf", f"subtitles='{escaped_srt}':force_style='{subtitle_style}'",
            *encoder_args,
            "-c:a", "copy",
            temp_output
        ]

        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0 and use_gpu:
            command = [
                "ffmpeg",
                "-y",
                "-i", video_path,
                "-vf", f"subtitles='{escaped_srt}':force_style='{subtitle_style}'",
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "20",
                "-c:a", "copy",
                temp_output
            ]
            result = subprocess.run(command, capture_output=True, text=True)

        if result.returncode == 0 and os.path.exists(temp_output):
            os.replace(temp_output, video_path)
            os.remove(srt_path)

        return video_path

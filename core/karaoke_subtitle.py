import os
import subprocess
from faster_whisper import WhisperModel


ASS_COLOR_MAP = {
    "Sarı": "&H0000FFFF",
    "Neon Yeşil": "&H0039FF14",
    "Açık Mavi": "&H00FFFF00",
    "Kırmızı": "&H000000FF",
    "Beyaz": "&H00FFFFFF",
}


def _fmt_ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


class KaraokeSubtitleEngine:
    """Kelime kelime parlayan (TikTok/Shorts tarzı) dinamik .ass altyazı üretir ve videoya gömer."""

    def __init__(self, model_size: str = "small"):
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def generate_karaoke_ass(
        self,
        video_path: str,
        language: str = "tr",
        highlight_color: str = "Sarı",
        words_per_line: int = 3,
    ) -> str:
        base, _ = os.path.splitext(video_path)
        ass_path = f"{base}_karaoke.ass"

        segments, _ = self.model.transcribe(
            video_path,
            language=language.lower(),
            word_timestamps=True,
            vad_filter=True,
        )

        hl_hex = ASS_COLOR_MAP.get(highlight_color, "&H0000FFFF")

        header = (
            "[Script Info]\n"
            "ScriptType: v4.00+\n"
            "PlayResX: 1080\n"
            "PlayResY: 1920\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Karaoke,Arial,74,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,40,40,340,1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )

        all_words = []
        for seg in segments:
            if not seg.words:
                continue
            for w in seg.words:
                txt = (w.word or "").strip()
                if txt:
                    all_words.append((w.start, w.end, txt.upper()))

        lines = []
        for i in range(0, len(all_words), words_per_line):
            group = all_words[i:i + words_per_line]
            for active_idx in range(len(group)):
                w_start, w_end, _ = group[active_idx]
                parts = []
                for j, (_, _, word_txt) in enumerate(group):
                    if j == active_idx:
                        # Konuşulan aktif kelimeyi renklendir ve hafif büyüt
                        parts.append(f"{{\\c{hl_hex}\\fscx112\\fscy112}}{word_txt}{{\\r}}")
                    else:
                        parts.append(word_txt)
                line_text = " ".join(parts)
                lines.append(
                    f"Dialogue: 0,{_fmt_ass_time(w_start)},{_fmt_ass_time(w_end)},Karaoke,,0,0,0,,{line_text}\n"
                )

        with open(ass_path, "w", encoding="utf-8") as f:
            f.write(header + "".join(lines))

        return ass_path

    @staticmethod
    def burn_ass(video_path: str, ass_path: str, use_gpu: bool = True) -> str:
        base, ext = os.path.splitext(video_path)
        out_path = f"{base}_karaoke{ext}"

        safe_ass = ass_path.replace("\\", "/").replace(":", "\\:")
        v_codec = "h264_nvenc" if use_gpu else "libx264"

        cmd = [
            "ffmpeg", "-y", "-i", video_path,
            "-vf", f"ass='{safe_ass}'",
            "-c:v", v_codec, "-preset", "p4" if use_gpu else "ultrafast",
            "-cq", "21", "-c:a", "copy", out_path
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 and use_gpu:
            cmd[cmd.index("h264_nvenc")] = "libx264"
            cmd[cmd.index("p4")] = "ultrafast"
            res = subprocess.run(cmd, capture_output=True, text=True)

        if res.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError("Karaoke altyazı gömülemedi.")

        return out_path

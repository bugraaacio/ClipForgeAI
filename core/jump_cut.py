import os
import re
import subprocess


class JumpCutter:
    """Videodaki sessiz / boş anları FFmpeg silencedetect ile tespit edip otomatik keser."""

    @staticmethod
    def remove_silence(
        video_path: str,
        out_path: str = "",
        noise_db: int = -30,
        min_silence: float = 0.65,
        pad: float = 0.08,
        use_gpu: bool = True,
    ) -> str:
        if not out_path:
            base, ext = os.path.splitext(video_path)
            out_path = f"{base}_jumpcut{ext}"

        # 1. Videonun toplam süresini al
        dur_cmd = [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", video_path
        ]
        dur_res = subprocess.run(dur_cmd, capture_output=True, text=True)
        try:
            total_dur = float(dur_res.stdout.strip())
        except ValueError:
            total_dur = 0.0

        if total_dur <= 0:
            raise RuntimeError("Video süresi okunamadı.")

        # 2. Sessiz aralıkları tespit et
        detect_cmd = [
            "ffmpeg", "-i", video_path,
            "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}",
            "-f", "null", "-"
        ]
        res = subprocess.run(detect_cmd, capture_output=True, text=True)
        log = res.stderr or ""

        silence_starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", log)]
        silence_ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", log)]

        if not silence_starts:
            # Sessiz an yoksa orijinal videoyu olduğu gibi kopyala
            subprocess.run(["ffmpeg", "-y", "-i", video_path, "-c", "copy", out_path], check=True)
            return out_path

        # 3. Konuşmalı/aksiyonlu (korunacak) aralıkları hesapla
        keep_segments = []
        cursor = 0.0
        for i, s_start in enumerate(silence_starts):
            seg_end = min(total_dur, s_start + pad)
            if seg_end - cursor > 0.15:
                keep_segments.append((round(cursor, 3), round(seg_end, 3)))
            if i < len(silence_ends):
                cursor = max(0.0, silence_ends[i] - pad)
            else:
                cursor = total_dur

        if total_dur - cursor > 0.15:
            keep_segments.append((round(cursor, 3), round(total_dur, 3)))

        if not keep_segments:
            subprocess.run(["ffmpeg", "-y", "-i", video_path, "-c", "copy", out_path], check=True)
            return out_path

        # 4. Parçaları trim + concat ile tek seferde birleştir
        fc_parts = []
        concat_in = []
        for idx, (st, en) in enumerate(keep_segments):
            fc_parts.append(f"[0:v]trim=start={st}:end={en},setpts=PTS-STARTPTS[v{idx}];")
            fc_parts.append(f"[0:a]atrim=start={st}:end={en},asetpts=PTS-STARTPTS[a{idx}];")
            concat_in.append(f"[v{idx}][a{idx}]")

        n = len(keep_segments)
        filter_complex = "".join(fc_parts) + "".join(concat_in) + f"concat=n={n}:v=1:a=1[outv][outa]"

        v_codec = "h264_nvenc" if use_gpu else "libx264"
        cmd = [
            "ffmpeg", "-y", "-i", video_path,
            "-filter_complex", filter_complex,
            "-map", "[outv]", "-map", "[outa]",
            "-c:v", v_codec, "-preset", "p4" if use_gpu else "ultrafast",
            "-cq", "21", "-c:a", "aac", "-b:a", "192k", out_path
        ]
        run_res = subprocess.run(cmd, capture_output=True, text=True)
        if run_res.returncode != 0 and use_gpu:
            cmd[cmd.index("h264_nvenc")] = "libx264"
            cmd[cmd.index("p4")] = "ultrafast"
            run_res = subprocess.run(cmd, capture_output=True, text=True)

        if run_res.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError("Jump Cut işlemi başarısız oldu.")

        return out_path

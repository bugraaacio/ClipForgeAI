import os
import subprocess
from datetime import datetime


class MetadataExporter:
    """Klip için YouTube Shorts / TikTok / Reels uyumlu başlık, açıklama ve hashtag paketi (.txt) üretir."""

    @staticmethod
    def export_txt_pack(
        clip_path: str,
        game_name: str = "CS2",
        custom_title: str = "",
        watermark_text: str = "kick.com/pat16nce",
    ) -> str:
        base, _ = os.path.splitext(clip_path)
        txt_path = f"{base}_aciklama.txt"

        title = custom_title.strip() if custom_title.strip() else f"Efsane {game_name} Anı! 🔥"
        game_tag = game_name.lower().replace(" ", "").replace("/", "")
        channel_tag = "#pat16nce" if "pat16nce" in watermark_text.lower() else ""

        content = (
            f"=== ClipForge AI v3.4 — Paylaşım Paketi ===\n"
            f"Dosya: {os.path.basename(clip_path)}\n"
            f"Tarih: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
            f"[YOUTUBE SHORTS BAŞLIK]\n"
            f"{title} | #{game_tag} #shorts\n\n"
            f"[YOUTUBE AÇIKLAMA]\n"
            f"{title}\n"
            f"Canlı yayınlar için: {watermark_text}\n\n"
            f"#{game_tag} #gaming #shorts #klip #oyun {channel_tag}\n\n"
            f"[TIKTOK / REELS AÇIKLAMA]\n"
            f"{title} 🎯 #{game_tag} #fyp #keşfet #tiktok #gaming {channel_tag}\n"
        )

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(content)

        return txt_path


class ImpactFX:
    """Videonun aksiyon/vuruş anına (veya seçilen saniyeye) kısa Zoom-In & Shake efekti uygular."""

    @staticmethod
    def apply_hit_zoom_shake(
        video_path: str,
        hit_sec: float,
        duration: float = 0.45,
        use_gpu: bool = True,
    ) -> str:
        base, ext = os.path.splitext(video_path)
        out_path = f"{base}_impact{ext}"

        st = max(0.0, float(hit_sec))
        en = round(st + max(0.2, float(duration)), 2)

        # Belirlenen saniye aralığında hafif zoom + titreşim (shake) uygula
        vf = (
            f"scale=iw*1.12:ih*1.12,"
            f"crop=iw/1.12:ih/1.12:"
            f"x='if(between(t,{st},{en}),(iw-ow)/2+sin(t*55)*18,(iw-ow)/2)':"
            f"y='if(between(t,{st},{en}),(ih-oh)/2+cos(t*60)*14,(ih-oh)/2)'"
        )

        v_codec = "h264_nvenc" if use_gpu else "libx264"
        cmd = [
            "ffmpeg", "-y", "-i", video_path,
            "-vf", vf,
            "-c:v", v_codec, "-preset", "p4" if use_gpu else "ultrafast",
            "-cq", "21", "-c:a", "copy", out_path
        ]

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 and use_gpu:
            cmd[cmd.index("h264_nvenc")] = "libx264"
            cmd[cmd.index("p4")] = "ultrafast"
            res = subprocess.run(cmd, capture_output=True, text=True)

        if res.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError("Zoom/Shake efekti uygulanamadı.")

        return out_path

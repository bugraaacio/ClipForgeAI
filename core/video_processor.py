import os
import subprocess
from config.settings import OUTPUT_DIR, TARGET_WIDTH, TARGET_HEIGHT, VIDEO_FPS


class VideoProcessor:
    """Tespit edilen heyecanlı anları FFmpeg (NVENC/CPU) ile kesip 9:16 dikey Shorts formatına dönüştürür."""

    def __init__(self, output_dir: str = OUTPUT_DIR):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        self._nvenc_available = self._check_nvenc()

    @staticmethod
    def _check_nvenc() -> bool:
        try:
            res = subprocess.run(
                ["ffmpeg", "-hide_banner", "-encoders"],
                capture_output=True,
                text=True
            )
            return "h264_nvenc" in res.stdout
        except Exception:
            return False

    def _get_encoder_args(self, use_gpu: bool) -> list[str]:
        if use_gpu and self._nvenc_available:
            return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "21", "-rc", "vbr"]
        return ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]

    def _build_facecam_crop(self, corner: str) -> str:
        cam_w = "iw*0.20"
        cam_h = "ih*0.28"
        if corner == "top_left":
            return f"crop={cam_w}:{cam_h}:0:0"
        elif corner == "top_right":
            return f"crop={cam_w}:{cam_h}:iw-{cam_w}:0"
        elif corner == "bottom_left":
            return f"crop={cam_w}:{cam_h}:0:ih-{cam_h}"
        else:
            return f"crop={cam_w}:{cam_h}:iw-{cam_w}:ih-{cam_h}"

    def export_vertical_clip(
        self,
        video_path: str,
        start_time: float,
        end_time: float,
        clip_index: int,
        mode: str = "blur_bg",
        facecam_corner: str = "top_left",
        use_gpu: bool = True,
        watermark_text: str = "",
        normalize_audio: bool = True,
        bg_music_path: str = "",
        bg_music_volume: float = 0.12
    ) -> str:
        base_name = os.path.splitext(os.path.basename(video_path))[0]
        output_filename = f"{base_name}_clip_{clip_index:02d}.mp4"
        output_path = os.path.join(self.output_dir, output_filename)
        duration = round(end_time - start_time, 2)

        command = [
            "ffmpeg",
            "-y",
            "-ss", str(start_time),
            "-i", video_path,
        ]

        has_music = bool(bg_music_path and os.path.exists(bg_music_path))
        if has_music:
            command.extend(["-stream_loop", "-1", "-i", bg_music_path])

        command.extend(["-t", str(duration)])

        wm_filter = ""
        if watermark_text:
            safe_text = watermark_text.replace(":", "\\:").replace("'", "")
            wm_filter = (
                f",drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':"
                f"text='{safe_text}':fontcolor=white@0.85:fontsize=34:"
                f"borderw=2:bordercolor=black@0.8:x=(w-text_w)/2:y=h-120"
            )

        # Video filtresi
        if mode == "center_crop":
            v_chain = f"[0:v]crop=ih*9/16:ih,scale={TARGET_WIDTH}:{TARGET_HEIGHT}{wm_filter},format=yuv420p[outv]"
        elif mode == "split_facecam":
            cam_crop = self._build_facecam_crop(facecam_corner)
            v_chain = (
                f"[0:v]{cam_crop},scale={TARGET_WIDTH}:640:force_original_aspect_ratio=increase,"
                f"crop={TARGET_WIDTH}:640[cam];"
                f"[0:v]scale={TARGET_WIDTH}:1280:force_original_aspect_ratio=increase,"
                f"crop={TARGET_WIDTH}:1280[game];"
                f"[cam][game]vstack=inputs=2{wm_filter},format=yuv420p[outv]"
            )
        else:
            v_chain = (
                f"[0:v]scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=increase,"
                f"crop={TARGET_WIDTH}:{TARGET_HEIGHT},boxblur=25:5[bg];"
                f"[0:v]scale={TARGET_WIDTH}:-2[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2{wm_filter},format=yuv420p[outv]"
            )

        # Ses filtresi (loudnorm + opsiyonel arka plan müziği)
        if has_music:
            game_a = "[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[ga]" if normalize_audio else "[0:a]anull[ga]"
            filter_complex = (
                f"{v_chain};"
                f"{game_a};"
                f"[1:a]volume={bg_music_volume}[ma];"
                f"[ga][ma]amix=inputs=2:duration=first:dropout_transition=2[outa]"
            )
            command.extend(["-filter_complex", filter_complex, "-map", "[outv]", "-map", "[outa]"])
        else:
            command.extend(["-filter_complex", v_chain, "-map", "[outv]", "-map", "0:a?"])
            if normalize_audio:
                command.extend(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"])

        command.extend(["-r", str(VIDEO_FPS)])
        command.extend(self._get_encoder_args(use_gpu))
        command.extend(["-c:a", "aac", "-b:a", "192k", output_path])

        result = subprocess.run(command, capture_output=True, text=True)

        if result.returncode != 0 and use_gpu and self._nvenc_available:
            fallback_cmd = (
                command[:command.index("-c:v")]
                + ["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", output_path]
            )
            result = subprocess.run(fallback_cmd, capture_output=True, text=True)

        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg hatası:\n{result.stderr}")

        return output_path

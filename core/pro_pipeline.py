import os
from config.settings import OUTPUT_DIR
from core.audio_analyzer import AudioAnalyzer
from core.game_detector import GameDetector
from core.video_processor import VideoProcessor
from core.smart_detector import SmartFacecamDetector, VisualMotionAnalyzer
from core.jump_cut import JumpCutter
from core.karaoke_subtitle import KaraokeSubtitleEngine
from core.media_tools import generate_thumbnail_jpg
from core.metadata_exporter import MetadataExporter, ImpactFX
from database.db_manager import DatabaseManager


class ProPipeline:
    """Tek tıkla tüm zinciri çalıştıran ticari Auto-Pilot motoru."""

    @staticmethod
    def run(
        video_path: str,
        options: dict,
        on_progress=None,
    ) -> list[dict]:
        def report(pct: int, msg: str):
            if on_progress:
                on_progress(pct, msg)

        report(5, "Oyun ve AI Facecam konumu tespit ediliyor...")
        game_info = GameDetector.detect(video_path)
        auto_corner = SmartFacecamDetector.detect_corner(video_path)
        mode = options.get("mode", "blur_bg")
        use_gpu = options.get("use_gpu", True)
        do_jumpcut = options.get("jump_cut", True)
        do_karaoke = options.get("karaoke", True)
        do_impact = options.get("impact_fx", True)
        do_thumb = options.get("thumbnail", True)
        do_txt = options.get("metadata_txt", True)
        threshold = float(options.get("threshold", 0.65))
        wm_text = options.get("watermark", "kick.com/pat16nce")
        lang = options.get("lang", "tr")

        report(18, "Ses + Görsel (Kill-Feed) hibrit analiz yapılıyor...")
        audio_hits = AudioAnalyzer(threshold_ratio=threshold).detect_highlights(video_path)
        visual_hits = VisualMotionAnalyzer.detect_visual_peaks(video_path, max_clips=2)

        # Hibrit listeyi birleştir (çakışanları ele)
        highlights = list(audio_hits)
        for v in visual_hits:
            if all(abs(v["start_time"] - a["start_time"]) > 10 for a in highlights):
                v["clip_id"] = len(highlights) + 1
                highlights.append(v)

        if not highlights:
            report(100, "Uygun aksiyon anı bulunamadı. Eşik değerini düşürün.")
            return []

        out_dir = os.path.join(OUTPUT_DIR, game_info["folder"])
        processor = VideoProcessor(output_dir=out_dir)
        db = DatabaseManager()
        karaoke_eng = KaraokeSubtitleEngine(model_size="small") if do_karaoke else None
        results = []

        total = len(highlights)
        for idx, item in enumerate(highlights, start=1):
            base_pct = 25 + int((idx - 1) / total * 70)
            report(base_pct, f"Klip {idx}/{total} işleniyor (9:16 + {auto_corner})...")

            clip_path = processor.export_vertical_clip(
                video_path=video_path,
                start_time=item["start_time"],
                end_time=item["end_time"],
                clip_index=item["clip_id"],
                mode=mode,
                facecam_corner=auto_corner,
                use_gpu=use_gpu,
                watermark_text=wm_text,
                normalize_audio=True,
            )

            if do_jumpcut:
                report(base_pct + 4, f"Klip {idx}/{total}: Sessiz anlar kesiliyor...")
                try:
                    clip_path = JumpCutter.remove_silence(clip_path, use_gpu=use_gpu)
                except Exception:
                    pass

            if do_impact:
                report(base_pct + 7, f"Klip {idx}/{total}: Zoom/Shake vuruşu ekleniyor...")
                try:
                    clip_path = ImpactFX.apply_hit_zoom_shake(clip_path, hit_sec=2.0, use_gpu=use_gpu)
                except Exception:
                    pass

            if karaoke_eng:
                report(base_pct + 10, f"Klip {idx}/{total}: Karaoke altyazı gömülüyor...")
                try:
                    ass_p = karaoke_eng.generate_karaoke_ass(clip_path, language=lang, highlight_color="Sarı")
                    clip_path = karaoke_eng.burn_ass(clip_path, ass_p, use_gpu=use_gpu)
                except Exception:
                    pass

            thumb_path = ""
            if do_thumb:
                try:
                    thumb_path = generate_thumbnail_jpg(
                        clip_path, sec=2.0, title_text=f"{game_info['name']} ANİ!"
                    )
                except Exception:
                    pass

            txt_path = ""
            if do_txt:
                try:
                    txt_path = MetadataExporter.export_txt_pack(
                        clip_path, game_name=game_info["name"], watermark_text=wm_text
                    )
                except Exception:
                    pass

            tag = f"{game_info['folder']}:PRO_PIPELINE"
            db.add_clip_record(video_path, clip_path, item["start_time"], item["end_time"], item["hype_score"], tag)
            results.append({
                "name": os.path.basename(clip_path),
                "path": clip_path,
                "hype": item["hype_score"],
                "thumb": thumb_path,
                "txt": txt_path,
                "game": game_info["name"],
            })

        report(100, f"Tamamlandı! {len(results)} adet Pro Shorts + Kapak + TXT hazır.")
        return results

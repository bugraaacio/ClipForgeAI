import os
import subprocess
import threading
from tkinter import filedialog
import customtkinter as ctk
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from config.settings import OUTPUT_DIR
from config.settings_manager import SettingsManager
from core.audio_analyzer import AudioAnalyzer
from core.video_processor import VideoProcessor
from core.subtitle_engine import SubtitleEngine
from core.game_detector import GameDetector
from core.live_watcher import LiveGameWatcher
from core.hotkey_recorder import HotkeyRecorder
from core.media_tools import overlay_logo_on_pil, generate_thumbnail_jpg
from core.jump_cut import JumpCutter
from core.karaoke_subtitle import KaraokeSubtitleEngine
from core.metadata_exporter import MetadataExporter, ImpactFX
from database.db_manager import DatabaseManager
from ui.clip_merger import ClipMergerWindow


ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class ClipForgeApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("ClipForge AI v4.1 — Premiere Tarzı Shorts & Renk Stüdyosu")
        self.geometry("1180x840")
        self.minsize(1020, 740)

        self.cfg = SettingsManager.load()
        self.db = DatabaseManager()
        self.selected_video_paths = []
        self.active_video_path = None
        self.bg_music_path = ""
        self.detected_game = GameDetector.detect("")
        self.is_processing = False
        self.last_metadata = ""

        # Stüdyo önizleme
        self.preview_cap = None
        self.preview_duration = 0.0
        self.preview_fps = 30.0
        self.current_preview_sec = 0.0

        # Renk & Efekt (Premiere) sekmesi değişkenleri
        self.fx_video_path = None
        self.fx_cap = None
        self.fx_fps = 30.0
        self.fx_duration = 0.0
        self.fx_sec = 0.0
        self.fx_raw_frame = None
        self.fx_logo_path = ""
        self.is_fx_rendering = False

        self._build_ui()
        self._refresh_history()

        self.watcher = LiveGameWatcher(on_game_change=self._on_live_game_detected)
        self.watcher.start()

        dur_str = str(self.cfg.get("hotkey_duration", "20 sn")).replace(" sn", "").strip()
        dur_int = int(dur_str) if dur_str.isdigit() else 20
        self.hotkey_recorder = HotkeyRecorder(
            hotkey=self.cfg.get("hotkey", "F9").lower(),
            duration=dur_int,
            on_recorded=self._on_hotkey_clip_ready
        )
        if self.cfg.get("live_hotkey_enabled", True):
            self.hotkey_recorder.start()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _save_current_settings(self):
        SettingsManager.save({
            "threshold": round(float(self.threshold_slider.get()), 2),
            "mode": self.mode_var.get(),
            "cam_corner": self.cam_corner_var.get(),
            "use_gpu": self.use_gpu_var.get(),
            "normalize_audio": self.normalize_audio_var.get(),
            "auto_sub": self.auto_sub_var.get(),
            "sub_lang": self.sub_lang_var.get(),
            "sub_color": self.sub_color_var.get(),
            "watermark_enabled": self.watermark_var.get(),
            "watermark_text": self.watermark_entry.get().strip(),
            "live_hotkey_enabled": self.live_hotkey_var.get(),
            "hotkey": self.hotkey_var.get(),
            "hotkey_duration": self.hotkey_duration_var.get(),
        })

    def _build_ui(self):
        # --- ÜST BAŞLIK ÇUBUĞU ---
        topbar = ctk.CTkFrame(self, height=54, corner_radius=0, fg_color="#111827")
        topbar.pack(fill="x", side="top")

        ctk.CTkLabel(
            topbar, text="⚡ ClipForge AI", font=ctk.CTkFont(size=19, weight="bold")
        ).pack(side="left", padx=(20, 8), pady=10)

        ctk.CTkLabel(
            topbar, text="v4.1", font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#2563EB", corner_radius=6, width=40, height=20
        ).pack(side="left", pady=10)

        self.live_badge = ctk.CTkLabel(
            topbar, text="⚪ Canlı: Bekleniyor...",
            font=ctk.CTkFont(size=12, weight="bold"), text_color="#9CA3AF"
        )
        self.live_badge.pack(side="right", padx=20)

        self.game_badge = ctk.CTkLabel(
            topbar, text="🎮 Oyun: Seçilmedi",
            font=ctk.CTkFont(size=12, weight="bold"), text_color="#60A5FA"
        )
        self.game_badge.pack(side="right", padx=16)

        # --- ANA SEKMELER ---
        self.tabs = ctk.CTkTabview(self, corner_radius=12)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(6, 6))

        tab_studio = self.tabs.add("🎬 Stüdyo & Analiz")
        tab_fx = self.tabs.add("🎛️ Renk & Efektler")
        tab_clips = self.tabs.add("📚 Klipler & Montaj")
        tab_settings = self.tabs.add("⚙️ Ayarlar & Canlı")

        self._build_studio_tab(tab_studio)
        self._build_fx_tab(tab_fx)
        self._build_clips_tab(tab_clips)
        self._build_settings_tab(tab_settings)

        # --- ALT DURUM ÇUBUĞU ---
        statusbar = ctk.CTkFrame(self, height=40, corner_radius=0, fg_color="#111827")
        statusbar.pack(fill="x", side="bottom")

        self.status_label = ctk.CTkLabel(
            statusbar, text="Hazır — Video seçin veya kısayol tuşuyla anlık klip alın.",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        self.status_label.pack(side="left", padx=20, pady=6)

        self.progress_bar = ctk.CTkProgressBar(statusbar, width=220)
        self.progress_bar.set(0)
        self.progress_bar.pack(side="right", padx=20, pady=10)

    # ==========================================================
    # 1. SEKME: STÜDYO & ANALİZ
    # ==========================================================
    def _build_studio_tab(self, parent):
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        action_bar = ctk.CTkFrame(parent, fg_color="transparent")
        action_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(4, 6))

        self.select_btn = ctk.CTkButton(
            action_bar, text="📁 Video Seç (Tekli / Çoklu)", height=36,
            font=ctk.CTkFont(size=13, weight="bold"), command=self._select_videos
        )
        self.select_btn.pack(side="left", padx=(0, 10))

        self.file_label = ctk.CTkLabel(
            action_bar, text="Henüz video seçilmedi", font=ctk.CTkFont(size=12), text_color="#9CA3AF"
        )
        self.file_label.pack(side="left", padx=4)

        self.start_btn = ctk.CTkButton(
            action_bar, text="🚀 Analiz Et ve Üret", height=36, width=180,
            fg_color="#10B981", hover_color="#059669",
            font=ctk.CTkFont(size=13, weight="bold"), command=self._start_processing
        )
        self.start_btn.pack(side="right")

        preview_card = ctk.CTkFrame(parent, corner_radius=12)
        preview_card.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 8))

        self.preview_label = ctk.CTkLabel(
            preview_card, text="🎬 Video seçildiğinde önizleme burada görünür",
            width=600, height=290, fg_color="#0F172A", corner_radius=10
        )
        self.preview_label.pack(pady=(12, 8), padx=16)

        self.waveform_label = ctk.CTkLabel(
            preview_card, text="📊 Ses / Hype grafiği video seçildiğinde çizilir",
            height=48, fg_color="#0F172A", corner_radius=6,
            font=ctk.CTkFont(size=11), text_color="#64748B"
        )
        self.waveform_label.pack(fill="x", padx=28, pady=(0, 6))

        self.timeline_info = ctk.CTkLabel(
            preview_card, text="0.0 / 0.0 sn", font=ctk.CTkFont(size=12, weight="bold")
        )
        self.timeline_info.pack()

        self.timeline_slider = ctk.CTkSlider(
            preview_card, from_=0, to=100, command=self._on_timeline_scrub
        )
        self.timeline_slider.set(0)
        self.timeline_slider.pack(fill="x", padx=28, pady=(4, 10))

        bottom_card = ctk.CTkFrame(parent, corner_radius=12)
        bottom_card.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 4))

        ctk.CTkLabel(
            bottom_card, text="✂️ Manuel Kesim:", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="left", padx=(14, 8), pady=10)

        self.manual_start_entry = ctk.CTkEntry(bottom_card, width=68, placeholder_text="Baş")
        self.manual_start_entry.pack(side="left", padx=3)
        ctk.CTkButton(bottom_card, text="⏪", width=32, height=28, fg_color="#374151", command=self._set_start_from_preview).pack(side="left", padx=(0, 8))

        self.manual_end_entry = ctk.CTkEntry(bottom_card, width=68, placeholder_text="Bit")
        self.manual_end_entry.pack(side="left", padx=3)
        ctk.CTkButton(bottom_card, text="⏩", width=32, height=28, fg_color="#374151", command=self._set_end_from_preview).pack(side="left", padx=(0, 10))

        self.manual_cut_btn = ctk.CTkButton(
            bottom_card, text="Kes ve Oluştur", width=130, height=30,
            fg_color="#2563EB", hover_color="#1D4ED8",
            font=ctk.CTkFont(size=12, weight="bold"), command=self._start_manual_cut
        )
        self.manual_cut_btn.pack(side="left", padx=4)

        self.copy_meta_btn = ctk.CTkButton(
            bottom_card, text="📋 Başlık/Etiket Kopyala", width=165, height=30,
            fg_color="#4F46E5", hover_color="#4338CA",
            font=ctk.CTkFont(size=12, weight="bold"), command=self._copy_metadata
        )
        self.copy_meta_btn.pack(side="right", padx=14)

    # ==========================================================
    # 2. SEKME: PREMIERE TARZI RENK & EFEKTLER (LUMETRI STÜDYO)
    # ==========================================================
    def _build_fx_tab(self, parent):
        parent.grid_columnconfigure(0, weight=3)
        parent.grid_columnconfigure(1, weight=2)
        parent.grid_rowconfigure(0, weight=1)

        # Sol: Program Monitor (Büyük Canlı Önizleme)
        monitor = ctk.CTkFrame(parent, corner_radius=12, fg_color="#0B0F19")
        monitor.grid(row=0, column=0, sticky="nsew", padx=(8, 6), pady=6)

        m_top = ctk.CTkFrame(monitor, fg_color="transparent")
        m_top.pack(fill="x", padx=14, pady=(10, 4))

        self.fx_file_label = ctk.CTkLabel(
            m_top, text="🎛️ Video veya klip yükleyin", font=ctk.CTkFont(size=12, weight="bold"), text_color="#9CA3AF"
        )
        self.fx_file_label.pack(side="left")

        ctk.CTkButton(
            m_top, text="📂 Başka Video Aç", height=28, width=130,
            fg_color="#374151", hover_color="#4B5563", command=self._fx_browse_video
        ).pack(side="right")

        self.fx_preview_label = ctk.CTkLabel(
            monitor, text="Önizleme için klip seçin",
            width=460, height=400, fg_color="#030712", corner_radius=8
        )
        self.fx_preview_label.pack(pady=8, padx=14, expand=True)

        self.fx_time_label = ctk.CTkLabel(monitor, text="0.0 / 0.0 sn", font=ctk.CTkFont(size=12, weight="bold"))
        self.fx_time_label.pack()

        self.fx_timeline = ctk.CTkSlider(monitor, from_=0, to=100, command=self._fx_on_scrub)
        self.fx_timeline.set(0)
        self.fx_timeline.pack(fill="x", padx=20, pady=(2, 8))

        m_btns = ctk.CTkFrame(monitor, fg_color="transparent")
        m_btns.pack(pady=(0, 12))
        ctk.CTkButton(m_btns, text="⏪ Başlangıç Yap", width=115, height=28, fg_color="#374151", command=lambda: self._fx_set_trim("start")).pack(side="left", padx=4)
        ctk.CTkButton(m_btns, text="⏩ Bitiş Yap", width=115, height=28, fg_color="#374151", command=lambda: self._fx_set_trim("end")).pack(side="left", padx=4)
        ctk.CTkButton(m_btns, text="↺ Sıfırla", width=85, height=28, fg_color="#475569", command=self._fx_reset_all).pack(side="left", padx=4)

        # Sağ: Effect Controls / Lumetri Color Paneli
        controls = ctk.CTkFrame(parent, corner_radius=12)
        controls.grid(row=0, column=1, sticky="nsew", padx=(6, 8), pady=6)
        controls.grid_rowconfigure(0, weight=1)
        controls.grid_columnconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(controls, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 4))

        # --- Renk (Lumetri Basic Correction) ---
        ctk.CTkLabel(scroll, text="🎨 Temel Renk Ayarları", font=ctk.CTkFont(size=13, weight="bold"), text_color="#60A5FA").pack(anchor="w", padx=8, pady=(4, 4))
        self.fx_brightness = self._fx_slider(scroll, "Parlaklık", -0.35, 0.35, 0.0)
        self.fx_contrast = self._fx_slider(scroll, "Kontrast", 0.5, 2.0, 1.0)
        self.fx_saturation = self._fx_slider(scroll, "Doygunluk", 0.0, 2.5, 1.0)

        self.fx_preset_var = ctk.StringVar(value="Yok")
        ctk.CTkOptionMenu(
            scroll, values=["Yok", "Siyah-Beyaz", "Keskinleştir (Sharpen)", "Vinyet (Sinematik)"],
            variable=self.fx_preset_var, command=lambda _: self._fx_update_preview()
        ).pack(fill="x", padx=8, pady=(4, 12))

        # --- Kırpma, Hız & Kararma ---
        ctk.CTkLabel(scroll, text="✂️ Kırpma, Hız & Geçiş", font=ctk.CTkFont(size=13, weight="bold"), text_color="#60A5FA").pack(anchor="w", padx=8, pady=(4, 4))
        t_row = ctk.CTkFrame(scroll, fg_color="transparent")
        t_row.pack(fill="x", padx=8, pady=(0, 6))
        self.fx_start_entry = ctk.CTkEntry(t_row, placeholder_text="Baş (sn)")
        self.fx_start_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.fx_end_entry = ctk.CTkEntry(t_row, placeholder_text="Bit (sn)")
        self.fx_end_entry.pack(side="right", fill="x", expand=True, padx=(4, 0))

        self.fx_speed_var = ctk.StringVar(value="1.0x (Normal)")
        ctk.CTkOptionMenu(
            scroll, values=["0.5x (Slow-Mo)", "0.75x", "1.0x (Normal)", "1.25x", "1.5x (Hızlı)", "2.0x"],
            variable=self.fx_speed_var
        ).pack(fill="x", padx=8, pady=(0, 6))

        self.fx_fade_in = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(scroll, text="Baştan Açılarak Başla (Fade In)", variable=self.fx_fade_in).pack(anchor="w", padx=8, pady=2)
        self.fx_fade_out = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(scroll, text="Sonda Karararak Bit (Fade Out)", variable=self.fx_fade_out).pack(anchor="w", padx=8, pady=(2, 10))

        # --- Logo & Yazı ---
        ctk.CTkLabel(scroll, text="🖼️ Logo & Üst Yazı", font=ctk.CTkFont(size=13, weight="bold"), text_color="#60A5FA").pack(anchor="w", padx=8, pady=(4, 4))
        lr = ctk.CTkFrame(scroll, fg_color="transparent")
        lr.pack(fill="x", padx=8, pady=(0, 4))
        ctk.CTkButton(lr, text="📁 Logo Seç (PNG/JPG)", height=28, fg_color="#4F46E5", command=self._fx_select_logo).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(lr, text="✖", width=32, height=28, fg_color="#7F1D1D", command=self._fx_clear_logo).pack(side="right", padx=(4, 0))
        self.fx_logo_opacity = self._fx_slider(scroll, "Logo Şeffaflığı", 0.1, 1.0, 0.85)
        self.fx_logo_scale = self._fx_slider(scroll, "Logo Boyutu", 0.08, 0.50, 0.22)
        self.fx_logo_pos = ctk.StringVar(value="Sağ Üst")
        ctk.CTkOptionMenu(scroll, values=["Sol Üst", "Sağ Üst", "Sol Alt", "Sağ Alt", "Orta"], variable=self.fx_logo_pos, command=lambda _: self._fx_update_preview()).pack(fill="x", padx=8, pady=(2, 6))

        self.fx_text_entry = ctk.CTkEntry(scroll, placeholder_text="Üst yazı / kapak başlığı...")
        self.fx_text_entry.pack(fill="x", padx=8, pady=(2, 10))
        self.fx_text_entry.bind("<KeyRelease>", lambda _: self._fx_update_preview())

        # --- Tek Tık Araçlar ---
        ctk.CTkLabel(scroll, text="⚡ Tek Tık AI Araçları", font=ctk.CTkFont(size=13, weight="bold"), text_color="#60A5FA").pack(anchor="w", padx=8, pady=(4, 4))
        g1 = ctk.CTkFrame(scroll, fg_color="transparent")
        g1.pack(fill="x", padx=8, pady=2)
        ctk.CTkButton(g1, text="📸 Kapak", height=28, fg_color="#2563EB", command=self._fx_save_thumb).pack(side="left", fill="x", expand=True, padx=(0, 3))
        ctk.CTkButton(g1, text="📄 .TXT", height=28, fg_color="#475569", command=self._fx_save_txt).pack(side="right", fill="x", expand=True, padx=(3, 0))

        g2 = ctk.CTkFrame(scroll, fg_color="transparent")
        g2.pack(fill="x", padx=8, pady=(2, 6))
        ctk.CTkButton(g2, text="⚡ Jump Cut", height=28, fg_color="#059669", command=self._fx_run_jump_cut).pack(side="left", fill="x", expand=True, padx=(0, 3))
        ctk.CTkButton(g2, text="✨ Karaoke", height=28, fg_color="#7C3AED", command=self._fx_run_karaoke).pack(side="right", fill="x", expand=True, padx=(3, 0))

        ctk.CTkButton(scroll, text="💥 Bu Saniyeye Zoom/Shake Vur", height=28, fg_color="#DC2626", command=self._fx_run_impact).pack(fill="x", padx=8, pady=(0, 8))

        # Alt Sabit Render Butonu
        self.fx_apply_btn = ctk.CTkButton(
            controls, text="💾 Ayarları Videoya Uygula ve Kaydet", height=40,
            fg_color="#10B981", hover_color="#059669",
            font=ctk.CTkFont(size=13, weight="bold"), command=self._fx_start_render
        )
        self.fx_apply_btn.grid(row=1, column=0, sticky="ew", padx=12, pady=(4, 12))

    def _fx_slider(self, parent, label, vmin, vmax, default):
        ctk.CTkLabel(parent, text=label, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=8)
        s = ctk.CTkSlider(parent, from_=vmin, to=vmax, command=lambda _: self._fx_update_preview())
        s.set(default)
        s.pack(fill="x", padx=8, pady=(0, 4))
        return s

    def _fx_load_video(self, path: str):
        if not path or not os.path.exists(path):
            return
        if self.fx_cap:
            self.fx_cap.release()
        self.fx_video_path = path
        self.fx_cap = cv2.VideoCapture(path)
        self.fx_fps = self.fx_cap.get(cv2.CAP_PROP_FPS) or 30.0
        frames = int(self.fx_cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        self.fx_duration = round(frames / self.fx_fps, 1) if self.fx_fps > 0 else 1.0
        self.fx_timeline.configure(from_=0, to=max(0.1, self.fx_duration))
        self.fx_timeline.set(0)
        self.fx_file_label.configure(text=f"🎬 {os.path.basename(path)}", text_color="#E5E7EB")
        self._fx_show_frame(0.0)

    def _fx_browse_video(self):
        p = filedialog.askopenfilename(title="Düzenlenecek Videoyu Seç", filetypes=[("Video", "*.mp4 *.mkv *.mov *.avi")])
        if p:
            self._fx_load_video(p)

    def _fx_on_scrub(self, val):
        self._fx_show_frame(float(val))

    def _fx_show_frame(self, sec: float):
        if not self.fx_cap or not self.fx_cap.isOpened():
            return
        self.fx_sec = round(sec, 1)
        self.fx_time_label.configure(text=f"{self.fx_sec} / {self.fx_duration} sn")
        self.fx_cap.set(cv2.CAP_PROP_POS_FRAMES, int(sec * self.fx_fps))
        ret, frame = self.fx_cap.read()
        if ret:
            self.fx_raw_frame = frame
            self._fx_update_preview()

    def _fx_update_preview(self):
        if self.fx_raw_frame is None:
            return
        frame = self.fx_raw_frame.copy()
        frame = cv2.convertScaleAbs(
            frame, alpha=float(self.fx_contrast.get()), beta=float(self.fx_brightness.get()) * 255.0
        )
        sat = float(self.fx_saturation.get())
        preset = self.fx_preset_var.get()
        if sat != 1.0 or preset == "Siyah-Beyaz":
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
            hsv[:, :, 1] = 0.0 if preset == "Siyah-Beyaz" else np.clip(hsv[:, :, 1] * sat, 0, 255)
            frame = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
        if preset == "Keskinleştir (Sharpen)":
            frame = cv2.filter2D(frame, -1, np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]]))
        if preset == "Vinyet (Sinematik)":
            h, w = frame.shape[:2]
            mask = cv2.getGaussianKernel(h, h / 2.2) * cv2.getGaussianKernel(w, w / 2.2).T
            mask /= mask.max()
            for c in range(3):
                frame[:, :, c] = (frame[:, :, c] * mask).astype(np.uint8)

        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        img.thumbnail((460, 400))

        if self.fx_logo_path and os.path.exists(self.fx_logo_path):
            img = overlay_logo_on_pil(
                img, self.fx_logo_path, float(self.fx_logo_opacity.get()),
                float(self.fx_logo_scale.get()), self.fx_logo_pos.get(), 10
            )
        txt = self.fx_text_entry.get().strip()
        if txt:
            draw = ImageDraw.Draw(img)
            try:
                font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 20)
            except Exception:
                font = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), txt, font=font)
            draw.text(((img.width - (bbox[2] - bbox[0])) // 2, int(img.height * 0.08)), txt, font=font, fill="yellow", stroke_width=2, stroke_fill="black")

        ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
        self.fx_preview_label.configure(image=ctk_img, text="")
        self.fx_preview_label.image = ctk_img

    def _fx_set_trim(self, which: str):
        entry = self.fx_start_entry if which == "start" else self.fx_end_entry
        entry.delete(0, "end")
        entry.insert(0, str(self.fx_sec))

    def _fx_reset_all(self):
        self.fx_brightness.set(0.0)
        self.fx_contrast.set(1.0)
        self.fx_saturation.set(1.0)
        self.fx_preset_var.set("Yok")
        self.fx_speed_var.set("1.0x (Normal)")
        self._fx_update_preview()

    def _fx_select_logo(self):
        p = filedialog.askopenfilename(title="Logo Seç", filetypes=[("Resim", "*.png *.jpg *.jpeg *.webp")])
        if p:
            self.fx_logo_path = p
            self._fx_update_preview()

    def _fx_clear_logo(self):
        self.fx_logo_path = ""
        self._fx_update_preview()

    def _fx_save_thumb(self):
        if not self.fx_video_path:
            return
        try:
            out = generate_thumbnail_jpg(
                self.fx_video_path, self.fx_sec, self.fx_text_entry.get().strip(),
                self.fx_logo_path, float(self.fx_logo_opacity.get()),
                float(self.fx_logo_scale.get()), self.fx_logo_pos.get()
            )
            self.status_label.configure(text=f"📸 Kapak kaydedildi: {os.path.basename(out)}")
        except Exception as err:
            self.status_label.configure(text=f"Kapak hatası: {err}")

    def _fx_save_txt(self):
        if not self.fx_video_path:
            return
        out = MetadataExporter.export_txt_pack(self.fx_video_path, game_name=self.detected_game["name"], custom_title=self.fx_text_entry.get().strip())
        self.status_label.configure(text=f"📄 Kaydedildi: {os.path.basename(out)}")

    def _fx_run_bg(self, msg: str, fn, label: str):
        if self.is_fx_rendering or not self.fx_video_path:
            return
        self.is_fx_rendering = True
        self.status_label.configure(text=msg)
        def worker():
            try:
                out = fn()
                self.after(0, lambda p=out: self.status_label.configure(text=f"✅ {label} hazır: {os.path.basename(p)}"))
                self.after(0, self._refresh_history)
            except Exception as err:
                self.after(0, lambda e=str(err): self.status_label.configure(text=f"{label} hatası: {e}"))
            finally:
                self.is_fx_rendering = False
        threading.Thread(target=worker, daemon=True).start()

    def _fx_run_jump_cut(self):
        self._fx_run_bg("⚡ Sessiz anlar kesiliyor...", lambda: JumpCutter.remove_silence(self.fx_video_path, use_gpu=self.use_gpu_var.get()), "Jump Cut")

    def _fx_run_karaoke(self):
        def task():
            eng = KaraokeSubtitleEngine(model_size="small")
            return eng.burn_ass(self.fx_video_path, eng.generate_karaoke_ass(self.fx_video_path, language=self.sub_lang_var.get().lower(), highlight_color=self.sub_color_var.get()), use_gpu=self.use_gpu_var.get())
        self._fx_run_bg("✨ Karaoke altyazı üretiliyor...", task, "Karaoke")

    def _fx_run_impact(self):
        hs = self.fx_sec
        self._fx_run_bg(f"💥 {hs}s için Zoom/Shake...", lambda: ImpactFX.apply_hit_zoom_shake(self.fx_video_path, hit_sec=hs, use_gpu=self.use_gpu_var.get()), "Zoom/Shake")

    def _fx_start_render(self):
        if self.is_fx_rendering or not self.fx_video_path:
            self.status_label.configure(text="Önce Renk & Efektler sekmesinde bir video açın.")
            return
        self.is_fx_rendering = True
        self.fx_apply_btn.configure(state="disabled")
        self.status_label.configure(text="Renk & efektler uygulanıyor...")
        threading.Thread(target=self._fx_render_worker, daemon=True).start()

    def _fx_render_worker(self):
        try:
            speed = {"0.5x (Slow-Mo)": 0.5, "0.75x": 0.75, "1.0x (Normal)": 1.0, "1.25x": 1.25, "1.5x (Hızlı)": 1.5, "2.0x": 2.0}.get(self.fx_speed_var.get(), 1.0)
            base, ext = os.path.splitext(self.fx_video_path)
            out_path = f"{base}_edited{ext}"
            s_txt, e_txt = self.fx_start_entry.get().strip().replace(",", "."), self.fx_end_entry.get().strip().replace(",", ".")
            clip_dur = max(1.0, ((float(e_txt) if e_txt else self.fx_duration) - (float(s_txt) if s_txt else 0.0)) / speed)

            cmd = ["ffmpeg", "-y"]
            if s_txt:
                cmd.extend(["-ss", s_txt])
            cmd.extend(["-i", self.fx_video_path])
            if e_txt:
                cmd.extend(["-to", e_txt])

            has_logo = bool(self.fx_logo_path and os.path.exists(self.fx_logo_path))
            if has_logo:
                cmd.extend(["-i", self.fx_logo_path])

            v_filters = [f"eq=contrast={round(float(self.fx_contrast.get()), 2)}:saturation={round(float(self.fx_saturation.get()), 2)}:brightness={round(float(self.fx_brightness.get()), 2)}"]
            if self.fx_preset_var.get() == "Siyah-Beyaz":
                v_filters.append("hue=s=0")
            elif self.fx_preset_var.get() == "Keskinleştir (Sharpen)":
                v_filters.append("unsharp=5:5:1.0:5:5:0.0")
            elif self.fx_preset_var.get() == "Vinyet (Sinematik)":
                v_filters.append("vignette=PI/4")
            if speed != 1.0:
                v_filters.append(f"setpts={round(1.0 / speed, 4)}*PTS")
            if self.fx_fade_in.get():
                v_filters.append("fade=t=in:st=0:d=0.8")
            if self.fx_fade_out.get() and clip_dur > 1.0:
                v_filters.append(f"fade=t=out:st={round(clip_dur - 0.8, 2)}:d=0.8")
            if self.fx_text_entry.get().strip():
                safe = self.fx_text_entry.get().strip().replace(":", "\\:").replace("'", "")
                v_filters.append(f"drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='{safe}':fontcolor=yellow:fontsize=52:borderw=3:bordercolor=black:x=(w-text_w)/2:y=160")

            if has_logo:
                lw = max(32, int(int(self.fx_cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1080) * float(self.fx_logo_scale.get())))
                pos = self.fx_logo_pos.get()
                xy = "28:28" if pos == "Sol Üst" else ("main_w-overlay_w-28:28" if pos == "Sağ Üst" else ("28:main_h-overlay_h-28" if pos == "Sol Alt" else ("main_w-overlay_w-28:main_h-overlay_h-28" if pos == "Sağ Alt" else "(main_w-overlay_w)/2:(main_h-overlay_h)/2")))
                cmd.extend(["-filter_complex", f"[0:v]{','.join(v_filters)}[base];[1:v]scale={lw}:-1,format=rgba,colorchannelmixer=aa={round(float(self.fx_logo_opacity.get()), 2)}[lg];[base][lg]overlay={xy}[outv]", "-map", "[outv]", "-map", "0:a?"])
            else:
                cmd.extend(["-vf", ",".join(v_filters)])

            a_filters = ([f"atempo={speed}"] if speed != 1.0 else []) + (["afade=t=in:st=0:d=0.8"] if self.fx_fade_in.get() else []) + ([f"afade=t=out:st={round(clip_dur - 0.8, 2)}:d=0.8"] if self.fx_fade_out.get() and clip_dur > 1.0 else [])
            if a_filters:
                cmd.extend(["-af", ",".join(a_filters)])

            cmd.extend(["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "21", "-c:a", "aac", "-b:a", "192k", out_path])
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                cmd[cmd.index("h264_nvenc")] = "libx264"
                res = subprocess.run(cmd, capture_output=True, text=True)

            if res.returncode == 0 and os.path.exists(out_path):
                self.after(0, lambda: self.status_label.configure(text=f"✅ Kaydedildi: {os.path.basename(out_path)}"))
                self.after(0, self._refresh_history)
            else:
                self.after(0, lambda: self.status_label.configure(text="Render hatası oluştu."))
        finally:
            self.is_fx_rendering = False
            self.after(0, lambda: self.fx_apply_btn.configure(state="normal"))

    def _open_in_fx_tab(self, clip_path: str):
        self._fx_load_video(clip_path)
        self.tabs.set("🎛️ Renk & Efektler")

    # ==========================================================
    # 3. SEKME: KLİPLER & MONTAJ
    # ==========================================================
    def _build_clips_tab(self, parent):
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        top_bar = ctk.CTkFrame(parent, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 8))

        ctk.CTkLabel(top_bar, text="Üretilen Klipler", font=ctk.CTkFont(size=16, weight="bold")).pack(side="left")
        ctk.CTkButton(top_bar, text="📂 Klasörü Aç", height=32, width=120, fg_color="#374151", command=self._open_output_folder).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            top_bar, text="🎬 Klip Birleştir (Montaj)", height=32, width=180,
            fg_color="#7C3AED", hover_color="#6D28D9", font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: ClipMergerWindow(self)
        ).pack(side="right", padx=6)

        self.history_scroll = ctk.CTkScrollableFrame(parent, corner_radius=12)
        self.history_scroll.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 6))

    # ==========================================================
    # 4. SEKME: AYARLAR & CANLI
    # ==========================================================
    def _build_settings_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=6)
        scroll.grid_columnconfigure((0, 1), weight=1)

        c1 = ctk.CTkFrame(scroll, corner_radius=12)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=6)

        ctk.CTkLabel(c1, text="⌨️ Canlı Oto Klip & Format", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=16, pady=(14, 8))
        self.live_hotkey_var = ctk.BooleanVar(value=self.cfg.get("live_hotkey_enabled", True))
        ctk.CTkCheckBox(c1, text="Canlı Oto Klip (Kısayol) Aktif", variable=self.live_hotkey_var, command=self._apply_live_settings).pack(anchor="w", padx=16, pady=(0, 6))

        hk_row = ctk.CTkFrame(c1, fg_color="transparent")
        hk_row.pack(fill="x", padx=16, pady=(0, 12))
        self.hotkey_var = ctk.StringVar(value=self.cfg.get("hotkey", "F9"))
        ctk.CTkOptionMenu(hk_row, values=["F8", "F9", "F10", "F11"], width=90, variable=self.hotkey_var, command=lambda _: self._apply_live_settings()).pack(side="left")
        self.hotkey_duration_var = ctk.StringVar(value=self.cfg.get("hotkey_duration", "20 sn"))
        ctk.CTkOptionMenu(hk_row, values=["10 sn", "15 sn", "20 sn", "30 sn", "45 sn", "60 sn"], variable=self.hotkey_duration_var, command=lambda _: self._apply_live_settings()).pack(side="left", padx=8)

        init_thr = float(self.cfg.get("threshold", 0.65))
        self.threshold_title = ctk.CTkLabel(c1, text=f"Ses Zirve Eşiği: %{int(init_thr * 100)}", font=ctk.CTkFont(size=12, weight="bold"))
        self.threshold_title.pack(anchor="w", padx=16, pady=(4, 2))
        self.threshold_slider = ctk.CTkSlider(c1, from_=0.30, to=0.90, number_of_steps=60, command=self._on_threshold_change)
        self.threshold_slider.set(init_thr)
        self.threshold_slider.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkLabel(c1, text="9:16 Dikey Format:", font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w", padx=16, pady=(4, 4))
        self.mode_var = ctk.StringVar(value=self.cfg.get("mode", "blur_bg"))
        ctk.CTkRadioButton(c1, text="Bulanık Arka Plan (Tam Oyun)", variable=self.mode_var, value="blur_bg", command=self._save_current_settings).pack(anchor="w", padx=20, pady=2)
        ctk.CTkRadioButton(c1, text="Merkezden Tam Kırpma (Zoom)", variable=self.mode_var, value="center_crop", command=self._save_current_settings).pack(anchor="w", padx=20, pady=2)
        ctk.CTkRadioButton(c1, text="Facecam Üstte / Oyun Altta", variable=self.mode_var, value="split_facecam", command=self._save_current_settings).pack(anchor="w", padx=20, pady=(2, 8))

        self.cam_corner_var = ctk.StringVar(value=self.cfg.get("cam_corner", "Sol Üst"))
        ctk.CTkOptionMenu(c1, values=["Sol Üst", "Sağ Üst", "Sol Alt", "Sağ Alt"], variable=self.cam_corner_var, command=lambda _: self._save_current_settings()).pack(fill="x", padx=20, pady=(0, 16))

        c2 = ctk.CTkFrame(scroll, corner_radius=12)
        c2.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=6)

        ctk.CTkLabel(c2, text="🤖 Performans, Altyazı & Filigran", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=16, pady=(14, 8))
        self.use_gpu_var = ctk.BooleanVar(value=self.cfg.get("use_gpu", True))
        ctk.CTkCheckBox(c2, text="RTX NVENC Hızlandırma (GPU)", variable=self.use_gpu_var, command=self._save_current_settings).pack(anchor="w", padx=16, pady=4)
        self.normalize_audio_var = ctk.BooleanVar(value=self.cfg.get("normalize_audio", True))
        ctk.CTkCheckBox(c2, text="Ses Dengeleme (loudnorm)", variable=self.normalize_audio_var, command=self._save_current_settings).pack(anchor="w", padx=16, pady=(4, 10))

        music_row = ctk.CTkFrame(c2, fg_color="transparent")
        music_row.pack(fill="x", padx=16, pady=(0, 2))
        ctk.CTkButton(music_row, text="🎵 Müzik Seç", height=28, fg_color="#374151", command=self._select_music).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(music_row, text="✖", width=32, height=28, fg_color="#7F1D1D", command=self._clear_music).pack(side="right", padx=(6, 0))
        self.music_label = ctk.CTkLabel(c2, text="Müzik yok", font=ctk.CTkFont(size=11), text_color="#9CA3AF")
        self.music_label.pack(anchor="w", padx=16, pady=(0, 10))

        self.auto_sub_var = ctk.BooleanVar(value=self.cfg.get("auto_sub", True))
        ctk.CTkCheckBox(c2, text="AI Otomatik Altyazı", variable=self.auto_sub_var, command=self._save_current_settings).pack(anchor="w", padx=16, pady=(4, 4))
        sub_row = ctk.CTkFrame(c2, fg_color="transparent")
        sub_row.pack(fill="x", padx=16, pady=(0, 10))
        self.sub_lang_var = ctk.StringVar(value=self.cfg.get("sub_lang", "TR"))
        ctk.CTkOptionMenu(sub_row, values=["TR", "EN"], width=80, variable=self.sub_lang_var, command=lambda _: self._save_current_settings()).pack(side="left")
        self.sub_color_var = ctk.StringVar(value=self.cfg.get("sub_color", "Sarı"))
        ctk.CTkOptionMenu(sub_row, values=["Sarı", "Beyaz", "Neon Yeşil", "Açık Mavi"], variable=self.sub_color_var, command=lambda _: self._save_current_settings()).pack(side="left", padx=8, fill="x", expand=True)

        self.watermark_var = ctk.BooleanVar(value=self.cfg.get("watermark_enabled", True))
        ctk.CTkCheckBox(c2, text="Yazı Filigranı Ekle", variable=self.watermark_var, command=self._toggle_watermark_entry).pack(anchor="w", padx=16, pady=(4, 4))
        self.watermark_entry = ctk.CTkEntry(c2, placeholder_text="kick.com/pat16nce", height=32)
        self.watermark_entry.insert(0, self.cfg.get("watermark_text", "kick.com/pat16nce"))
        self.watermark_entry.pack(fill="x", padx=16, pady=(0, 16))
        self.watermark_entry.bind("<FocusOut>", lambda _: self._save_current_settings())

    # ==========================================================
    # ORTAK FONKSİYONLAR
    # ==========================================================
    def _generate_waveform_async(self, video_path: str):
        def worker():
            try:
                cmd = ["ffmpeg", "-i", video_path, "-vn", "-ac", "1", "-ar", "4000", "-f", "s16le", "-"]
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                if not proc.stdout:
                    return
                samples = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32)
                w, h = 860, 48
                if len(samples) < w:
                    return
                chunks = np.array_split(np.abs(samples), w)
                peaks = np.array([c.max() if len(c) else 0 for c in chunks])
                norm = peaks / (peaks.max() or 1.0)
                img = Image.new("RGB", (w, h), (15, 23, 42))
                draw = ImageDraw.Draw(img)
                for x in range(w):
                    bar_h = int(norm[x] * (h - 6))
                    color = (239, 68, 68) if norm[x] > 0.72 else (16, 185, 129)
                    draw.line([(x, h - 3 - bar_h), (x, h - 3)], fill=color)
                ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))
                self.after(0, lambda i=ctk_img: self._set_waveform_image(i))
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _set_waveform_image(self, ctk_img):
        self.waveform_label.configure(image=ctk_img, text="")
        self.waveform_label.image = ctk_img

    def _apply_live_settings(self):
        enabled = self.live_hotkey_var.get()
        hk = self.hotkey_var.get().lower()
        dur_str = self.hotkey_duration_var.get().replace(" sn", "").strip()
        duration = int(dur_str) if dur_str.isdigit() else 20
        self.hotkey_recorder.update_settings(hotkey=hk, duration=duration, enabled=enabled)
        self._save_current_settings()
        self.status_label.configure(text=f"Oto Klip: [{hk.upper()}] ({duration} sn)" if enabled else "Oto Klip devre dışı.")

    def _on_live_game_detected(self, game_name: str | None):
        if game_name:
            self.after(0, lambda g=game_name: self.live_badge.configure(text=f"🟢 Canlı: {g}", text_color="#34D399"))
        else:
            self.after(0, lambda: self.live_badge.configure(text="⚪ Canlı: Bekleniyor...", text_color="#9CA3AF"))

    def _on_hotkey_clip_ready(self, recorded_path: str, duration: int):
        hk = self.hotkey_var.get()
        self.after(0, lambda: self.status_label.configure(text=f"⚡ {hk}: {duration}sn kayıt işleniyor..."))
        threading.Thread(target=self._process_live_clip, args=(recorded_path, duration), daemon=True).start()

    def _process_live_clip(self, video_path: str, duration: int):
        try:
            game_name = self.watcher.current_game or "Canli"
            processor = VideoProcessor(output_dir=os.path.join(OUTPUT_DIR, game_name))
            clip_idx = len(self.db.get_recent_clips(limit=200)) + 1
            out_path = processor.export_vertical_clip(
                video_path=video_path, start_time=0.0, end_time=float(duration),
                clip_index=clip_idx, mode=self.mode_var.get(), facecam_corner=self._get_corner_key(),
                use_gpu=self.use_gpu_var.get(),
                watermark_text=self.watermark_entry.get().strip() if self.watermark_var.get() else "",
                normalize_audio=self.normalize_audio_var.get(), bg_music_path=self.bg_music_path
            )
            self.db.add_clip_record(video_path, out_path, 0.0, float(duration), 100.0, f"{game_name}:{self.hotkey_var.get()}_Canli")
            self.after(0, lambda g=game_name: self.status_label.configure(text=f"✅ Oto klip hazır: output_clips/{g}"))
            self.after(0, self._refresh_history)
        except Exception as err:
            self.after(0, lambda e=str(err): self.status_label.configure(text=f"Oto Klip Hatası: {e}"))

    def _on_close(self):
        self._save_current_settings()
        if hasattr(self, "watcher"):
            self.watcher.stop()
        if hasattr(self, "hotkey_recorder"):
            self.hotkey_recorder.stop()
        if self.preview_cap:
            self.preview_cap.release()
        if self.fx_cap:
            self.fx_cap.release()
        self.destroy()

    def _load_preview(self, video_path: str):
        if self.preview_cap:
            self.preview_cap.release()
        self.preview_cap = cv2.VideoCapture(video_path)
        if not self.preview_cap.isOpened():
            self.preview_label.configure(text="Önizleme açılamadı", image=None)
            return
        self.preview_fps = self.preview_cap.get(cv2.CAP_PROP_FPS) or 30.0
        frame_count = self.preview_cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        self.preview_duration = round(frame_count / self.preview_fps, 1) if self.preview_fps > 0 else 0.0
        self.timeline_slider.configure(from_=0, to=max(1.0, self.preview_duration))
        self.timeline_slider.set(0)
        self._show_frame_at(0.0)
        self._generate_waveform_async(video_path)
        self._fx_load_video(video_path)

    def _show_frame_at(self, sec: float):
        if not self.preview_cap or not self.preview_cap.isOpened():
            return
        self.current_preview_sec = round(sec, 1)
        self.timeline_info.configure(text=f"{self.current_preview_sec} / {self.preview_duration} sn")
        self.preview_cap.set(cv2.CAP_PROP_POS_FRAMES, int(sec * self.preview_fps))
        ret, frame = self.preview_cap.read()
        if ret:
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            img.thumbnail((600, 290))
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
            self.preview_label.configure(image=ctk_img, text="")
            self.preview_label.image = ctk_img

    def _on_timeline_scrub(self, value):
        self._show_frame_at(float(value))

    def _set_start_from_preview(self):
        self.manual_start_entry.delete(0, "end")
        self.manual_start_entry.insert(0, str(self.current_preview_sec))

    def _set_end_from_preview(self):
        self.manual_end_entry.delete(0, "end")
        self.manual_end_entry.insert(0, str(self.current_preview_sec))

    def _select_videos(self):
        file_paths = filedialog.askopenfilenames(
            title="Video Kayıtları Seç", filetypes=[("Video Dosyaları", "*.mp4 *.mkv *.mov *.avi")]
        )
        if file_paths:
            self.selected_video_paths = list(file_paths)
            self.active_video_path = self.selected_video_paths[0]
            self.detected_game = GameDetector.detect(self.active_video_path)
            self.file_label.configure(
                text=os.path.basename(self.active_video_path) if len(self.selected_video_paths) == 1
                else f"{len(self.selected_video_paths)} video seçildi",
                text_color="#E5E7EB"
            )
            self.game_badge.configure(text=f"🎮 {self.detected_game['name']}", text_color="#34D399")
            self.threshold_slider.set(self.detected_game["threshold"])
            self._on_threshold_change(self.detected_game["threshold"])
            self.cam_corner_var.set(self.detected_game["facecam_corner"])
            self._load_preview(self.active_video_path)
            self.status_label.configure(text=f"{len(self.selected_video_paths)} video hazır.")

    def _generate_metadata(self, game_name: str, transcript: str, wm_text: str) -> str:
        snippet = (transcript[:65].strip() + "...") if len(transcript) > 65 else transcript.strip()
        title = snippet if snippet else f"Efsane {game_name} Anı!"
        game_tag = game_name.lower().replace(" ", "").replace("/", "")
        tags = f"#{game_tag} #gaming #shorts #tiktok #klip"
        if "pat16nce" in wm_text.lower():
            tags += " #pat16nce"
        return f"{title}\n\n{tags}"

    def _copy_metadata(self):
        if not self.last_metadata:
            self.status_label.configure(text="Henüz kopyalanacak başlık yok.")
            return
        self.clipboard_clear()
        self.clipboard_append(self.last_metadata)
        self.status_label.configure(text="Başlık ve hashtag'ler kopyalandı!")

    def _select_music(self):
        path = filedialog.askopenfilename(title="Müzik Seç", filetypes=[("Ses", "*.mp3 *.wav *.m4a *.ogg")])
        if path:
            self.bg_music_path = path
            self.music_label.configure(text=os.path.basename(path), text_color="#34D399")

    def _clear_music(self):
        self.bg_music_path = ""
        self.music_label.configure(text="Müzik yok", text_color="#9CA3AF")

    def _toggle_watermark_entry(self):
        self.watermark_entry.configure(state="normal" if self.watermark_var.get() else "disabled")
        self._save_current_settings()

    def _on_threshold_change(self, value):
        self.threshold_title.configure(text=f"Ses Zirve Eşiği: %{int(float(value) * 100)}")
        self._save_current_settings()

    def _open_output_folder(self):
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        os.startfile(OUTPUT_DIR)

    def _delete_clip(self, clip_id: int, clip_path: str):
        if os.path.exists(clip_path):
            try:
                os.remove(clip_path)
            except Exception:
                pass
        self.db.delete_clip_record(clip_id)
        self._refresh_history()

    def _refresh_history(self):
        for widget in self.history_scroll.winfo_children():
            widget.destroy()
        records = self.db.get_recent_clips(limit=40)
        if not records:
            ctk.CTkLabel(self.history_scroll, text="Henüz kayıtlı klip yok.", text_color="#9CA3AF").pack(pady=32)
            return

        for rec in records:
            rec_id, src_vid, clip_path, start_t, end_t, hype, mode, created_at = rec
            card = ctk.CTkFrame(self.history_scroll, corner_radius=10)
            card.pack(fill="x", pady=5, padx=6)

            info_col = ctk.CTkFrame(card, fg_color="transparent")
            info_col.pack(side="left", padx=14, pady=10, fill="x", expand=True)
            ctk.CTkLabel(info_col, text=f"#{rec_id}  •  {os.path.basename(clip_path)}", font=ctk.CTkFont(size=13, weight="bold"), anchor="w").pack(fill="x")
            ctk.CTkLabel(info_col, text=f"{start_t}s - {end_t}s   |   Hype: %{hype}   |   {mode}", font=ctk.CTkFont(size=11), text_color="#9CA3AF", anchor="w").pack(fill="x")

            btn_col = ctk.CTkFrame(card, fg_color="transparent")
            btn_col.pack(side="right", padx=12, pady=10)
            if os.path.exists(clip_path):
                ctk.CTkButton(btn_col, text="▶ İzle", width=74, height=30, command=lambda p=clip_path: os.startfile(p)).pack(side="left", padx=4)
                ctk.CTkButton(
                    btn_col, text="🎛️ Düzenle", width=98, height=30, fg_color="#D97706", hover_color="#B45309",
                    command=lambda p=clip_path: self._open_in_fx_tab(p)
                ).pack(side="left", padx=4)
            ctk.CTkButton(btn_col, text="🗑 Sil", width=66, height=30, fg_color="#DC2626", hover_color="#B91C1C", command=lambda cid=rec_id, cp=clip_path: self._delete_clip(cid, cp)).pack(side="left", padx=(4, 0))

    def _set_busy(self, busy: bool):
        self.is_processing = busy
        state = "disabled" if busy else "normal"
        self.start_btn.configure(state=state)
        self.select_btn.configure(state=state)
        self.manual_cut_btn.configure(state=state)

    def _get_corner_key(self) -> str:
        return {"Sol Üst": "top_left", "Sağ Üst": "top_right", "Sol Alt": "bottom_left", "Sağ Alt": "bottom_right"}.get(self.cam_corner_var.get(), "top_left")

    def _start_manual_cut(self):
        if self.is_processing or not self.active_video_path:
            return
        try:
            start_t = float(self.manual_start_entry.get().strip().replace(",", "."))
            end_t = float(self.manual_end_entry.get().strip().replace(",", "."))
        except ValueError:
            self.status_label.configure(text="Geçerli saniye girin.")
            return
        if end_t <= start_t or start_t < 0:
            self.status_label.configure(text="Bitiş başlangıçtan büyük olmalı.")
            return
        self._set_busy(True)
        self.progress_bar.set(0.2)
        threading.Thread(target=self._run_manual_worker, args=(start_t, end_t), daemon=True).start()

    def _run_manual_worker(self, start_t: float, end_t: float):
        try:
            game_info = GameDetector.detect(self.active_video_path)
            processor = VideoProcessor(output_dir=os.path.join(OUTPUT_DIR, game_info["folder"]))
            clip_idx = len(self.db.get_recent_clips(limit=200)) + 1
            wm_text = self.watermark_entry.get().strip() if self.watermark_var.get() else ""
            out_path = processor.export_vertical_clip(
                video_path=self.active_video_path, start_time=start_t, end_time=end_t,
                clip_index=clip_idx, mode=self.mode_var.get(), facecam_corner=self._get_corner_key(),
                use_gpu=self.use_gpu_var.get(), watermark_text=wm_text,
                normalize_audio=self.normalize_audio_var.get(), bg_music_path=self.bg_music_path
            )
            transcript = ""
            if self.auto_sub_var.get():
                sub_engine = SubtitleEngine(model_size="small")
                srt_file, transcript = sub_engine.generate_srt(out_path, language=self.sub_lang_var.get().lower())
                sub_engine.burn_subtitles(out_path, srt_file, use_gpu=self.use_gpu_var.get(), color_name=self.sub_color_var.get())
            self.last_metadata = self._generate_metadata(game_info["name"], transcript, wm_text)
            self.db.add_clip_record(self.active_video_path, out_path, start_t, end_t, 100.0, f"{game_info['folder']}:manuel")
            self.after(0, lambda: self.progress_bar.set(1.0))
            self.after(0, lambda: self.status_label.configure(text="Tamamlandı! Manuel klip kaydedildi."))
            self.after(0, self._refresh_history)
        except Exception as err:
            self.after(0, lambda e=str(err): self.status_label.configure(text=f"Hata: {e}"))
        finally:
            self.after(0, lambda: self._set_busy(False))

    def _start_processing(self):
        if self.is_processing or not self.selected_video_paths:
            return
        self._set_busy(True)
        self.progress_bar.set(0.05)
        threading.Thread(target=self._run_batch_worker, daemon=True).start()

    def _run_batch_worker(self):
        try:
            threshold = round(float(self.threshold_slider.get()), 2)
            wm_text = self.watermark_entry.get().strip() if self.watermark_var.get() else ""
            sub_engine = SubtitleEngine(model_size="small") if self.auto_sub_var.get() else None
            videos = list(self.selected_video_paths)
            total_created = 0

            for v_idx, video_path in enumerate(videos, start=1):
                game_info = GameDetector.detect(video_path)
                self.after(0, lambda vi=v_idx, tv=len(videos), gn=game_info['name']: self.status_label.configure(text=f"[{vi}/{tv}] {gn} taranıyor..."))
                highlights = AudioAnalyzer(threshold_ratio=threshold).detect_highlights(video_path)
                if not highlights:
                    continue
                processor = VideoProcessor(output_dir=os.path.join(OUTPUT_DIR, game_info["folder"]))
                for item in highlights:
                    out_path = processor.export_vertical_clip(
                        video_path=video_path, start_time=item["start_time"], end_time=item["end_time"],
                        clip_index=item["clip_id"], mode=self.mode_var.get(), facecam_corner=self._get_corner_key(),
                        use_gpu=self.use_gpu_var.get(), watermark_text=wm_text,
                        normalize_audio=self.normalize_audio_var.get(), bg_music_path=self.bg_music_path
                    )
                    transcript = ""
                    if sub_engine:
                        srt_file, transcript = sub_engine.generate_srt(out_path, language=self.sub_lang_var.get().lower())
                        sub_engine.burn_subtitles(out_path, srt_file, use_gpu=self.use_gpu_var.get(), color_name=self.sub_color_var.get())
                    self.last_metadata = self._generate_metadata(game_info["name"], transcript, wm_text)
                    self.db.add_clip_record(video_path, out_path, item["start_time"], item["end_time"], item["hype_score"], f"{game_info['folder']}:{self.mode_var.get()}")
                    total_created += 1
                self.after(0, lambda p=(v_idx / len(videos)): self.progress_bar.set(p))
                self.after(0, self._refresh_history)

            self.after(0, lambda tc=total_created: self.status_label.configure(text=f"Tamamlandı! {tc} klip üretildi."))
        except Exception as err:
            self.after(0, lambda e=str(err): self.status_label.configure(text=f"Hata: {e}"))
        finally:
            self.after(0, lambda: self._set_busy(False))

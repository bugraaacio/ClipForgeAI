import os
import subprocess
import threading
from tkinter import filedialog
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import customtkinter as ctk

from core.media_tools import overlay_logo_on_pil, generate_thumbnail_jpg
from core.jump_cut import JumpCutter
from core.karaoke_subtitle import KaraokeSubtitleEngine
from core.metadata_exporter import MetadataExporter, ImpactFX


class ClipEditorWindow(ctk.CTkToplevel):
    """Modern sekmeli ClipForge AI v4.0 Klip Editörü."""

    def __init__(self, parent, clip_path: str, on_saved=None):
        super().__init__(parent)
        self.clip_path = clip_path
        self.on_saved = on_saved
        self.is_rendering = False
        self.logo_path = ""

        self.cap = cv2.VideoCapture(self.clip_path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        self.duration = round(self.frame_count / self.fps, 1) if self.fps > 0 else 1.0
        self.current_raw_frame = None
        self.current_sec = 0.0

        self.title(f"✂️ ClipForge Editör v4.0 — {os.path.basename(clip_path)}")
        self.geometry("920x680")
        self.minsize(860, 620)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()
        self._load_frame(0.0)

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # --- SOL PANEL: SADE CANLI ÖNİZLEME ---
        left = ctk.CTkFrame(self, corner_radius=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=16)

        self.preview_label = ctk.CTkLabel(
            left, text="Yükleniyor...", width=280, height=460, fg_color="#0F172A", corner_radius=10
        )
        self.preview_label.pack(pady=(16, 8), padx=16)

        self.time_label = ctk.CTkLabel(left, text=f"0.0 / {self.duration} sn", font=ctk.CTkFont(size=12, weight="bold"))
        self.time_label.pack()

        self.timeline_slider = ctk.CTkSlider(left, from_=0, to=max(0.1, self.duration), command=self._on_scrub)
        self.timeline_slider.set(0)
        self.timeline_slider.pack(fill="x", padx=24, pady=(4, 8))

        t_btns = ctk.CTkFrame(left, fg_color="transparent")
        t_btns.pack(pady=(0, 12))
        ctk.CTkButton(t_btns, text="⏪ Başlangıç", width=110, height=28, fg_color="#374151", command=self._set_start).pack(side="left", padx=4)
        ctk.CTkButton(t_btns, text="⏩ Bitiş", width=110, height=28, fg_color="#374151", command=self._set_end).pack(side="left", padx=4)

        # --- SAĞ PANEL: 3 SEKMELİ KONTROL ---
        right = ctk.CTkFrame(self, corner_radius=12)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)

        tabs = ctk.CTkTabview(right, corner_radius=10)
        tabs.grid(row=0, column=0, sticky="nsew", padx=12, pady=(8, 4))

        t_brand = tabs.add("🖼️ Logo & Yazı")
        t_fx = tabs.add("🎨 Efekt & Hız")
        t_ai = tabs.add("⚡ Hızlı Araçlar")

        # Sekme 1: Logo & Yazı
        l_row = ctk.CTkFrame(t_brand, fg_color="transparent")
        l_row.pack(fill="x", padx=12, pady=(12, 4))
        ctk.CTkButton(l_row, text="📁 Logo Seç (PNG/JPG)", height=32, fg_color="#4F46E5", command=self._select_logo).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(l_row, text="✖", width=34, height=32, fg_color="#7F1D1D", command=self._clear_logo).pack(side="right", padx=(6, 0))

        self.logo_label = ctk.CTkLabel(t_brand, text="Logo seçilmedi", font=ctk.CTkFont(size=11), text_color="#9CA3AF")
        self.logo_label.pack(anchor="w", padx=12, pady=(0, 8))

        self.logo_opacity_slider = self._add_slider(t_brand, "Şeffaflık:", 0.1, 1.0, 0.85)
        self.logo_scale_slider = self._add_slider(t_brand, "Boyut:", 0.08, 0.50, 0.22)

        self.logo_pos_var = ctk.StringVar(value="Sağ Üst")
        ctk.CTkOptionMenu(t_brand, values=["Sol Üst", "Sağ Üst", "Sol Alt", "Sağ Alt", "Orta"], variable=self.logo_pos_var, command=lambda _: self._update_preview_image()).pack(fill="x", padx=12, pady=(4, 14))

        ctk.CTkLabel(t_brand, text="Üst Yazı / Kapak Başlığı:", font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w", padx=12, pady=(4, 4))
        self.overlay_text = ctk.CTkEntry(t_brand, placeholder_text="Örn: ACE VURUŞ!")
        self.overlay_text.pack(fill="x", padx=12, pady=(0, 8))
        self.overlay_text.bind("<KeyRelease>", lambda _: self._update_preview_image())

        # Sekme 2: Efekt & Hız
        trim_row = ctk.CTkFrame(t_fx, fg_color="transparent")
        trim_row.pack(fill="x", padx=12, pady=(12, 8))
        self.start_entry = ctk.CTkEntry(trim_row, placeholder_text="Baş (sn)")
        self.start_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.end_entry = ctk.CTkEntry(trim_row, placeholder_text="Bit (sn)")
        self.end_entry.pack(side="right", fill="x", expand=True, padx=(6, 0))

        self.fade_in_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(t_fx, text="Baştan Açılarak Başla (Fade In 0.8s)", variable=self.fade_in_var).pack(anchor="w", padx=12, pady=3)
        self.fade_out_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(t_fx, text="Sonda Karararak Bit (Fade Out 0.8s)", variable=self.fade_out_var).pack(anchor="w", padx=12, pady=(3, 10))

        self.speed_var = ctk.StringVar(value="1.0x (Normal)")
        ctk.CTkOptionMenu(t_fx, values=["0.5x (Slow-Mo)", "0.75x", "1.0x (Normal)", "1.25x", "1.5x (Hızlı)", "2.0x"], variable=self.speed_var).pack(fill="x", padx=12, pady=(0, 10))

        self.contrast_slider = self._add_slider(t_fx, "Kontrast:", 0.5, 2.0, 1.0)
        self.saturation_slider = self._add_slider(t_fx, "Doygunluk:", 0.0, 2.5, 1.0)
        self.brightness_slider = self._add_slider(t_fx, "Parlaklık:", -0.3, 0.3, 0.0)

        self.preset_var = ctk.StringVar(value="Yok")
        ctk.CTkOptionMenu(t_fx, values=["Yok", "Siyah-Beyaz", "Keskinleştir (Sharpen)", "Vinyet (Sinematik)"], variable=self.preset_var, command=lambda _: self._update_preview_image()).pack(fill="x", padx=12, pady=(4, 8))

        # Sekme 3: Hızlı Araçlar
        ctk.CTkButton(t_ai, text="📸 Bu Kareden Kapak Kaydet (.jpg)", height=38, fg_color="#2563EB", font=ctk.CTkFont(size=12, weight="bold"), command=self._save_thumbnail).pack(fill="x", padx=16, pady=(16, 8))
        ctk.CTkButton(t_ai, text="⚡ Sessiz Anları Kes (Jump Cut)", height=38, fg_color="#059669", font=ctk.CTkFont(size=12, weight="bold"), command=self._run_jump_cut).pack(fill="x", padx=16, pady=8)
        ctk.CTkButton(t_ai, text="✨ Karaoke Altyazı Ekle (.ass)", height=38, fg_color="#7C3AED", font=ctk.CTkFont(size=12, weight="bold"), command=self._run_karaoke).pack(fill="x", padx=16, pady=8)
        ctk.CTkButton(t_ai, text="💥 Bu Saniyeye Zoom/Shake Vur", height=38, fg_color="#DC2626", font=ctk.CTkFont(size=12, weight="bold"), command=self._run_impact_fx).pack(fill="x", padx=16, pady=8)
        ctk.CTkButton(t_ai, text="📄 Açıklama Paketi Kaydet (.txt)", height=38, fg_color="#475569", font=ctk.CTkFont(size=12, weight="bold"), command=self._save_txt_pack).pack(fill="x", padx=16, pady=8)

        # Alt Sabit Kaydet Alanı
        self.status_label = ctk.CTkLabel(right, text="Hazır.", font=ctk.CTkFont(size=12), text_color="#9CA3AF")
        self.status_label.grid(row=1, column=0, pady=(2, 4))

        self.apply_btn = ctk.CTkButton(
            right, text="💾 Değişiklikleri Videoya Uygula ve Kaydet", height=42,
            fg_color="#10B981", hover_color="#059669",
            font=ctk.CTkFont(size=13, weight="bold"), command=self._start_render
        )
        self.apply_btn.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 14))

    def _add_slider(self, parent, label_text, vmin, vmax, default):
        ctk.CTkLabel(parent, text=label_text, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=12)
        s = ctk.CTkSlider(parent, from_=vmin, to=vmax, command=lambda _: self._update_preview_image())
        s.set(default)
        s.pack(fill="x", padx=12, pady=(0, 6))
        return s

    def _select_logo(self):
        path = filedialog.askopenfilename(title="Logo veya Resim Seç", filetypes=[("Resim", "*.png *.jpg *.jpeg *.webp")])
        if path:
            self.logo_path = path
            self.logo_label.configure(text=os.path.basename(path), text_color="#34D399")
            self._update_preview_image()

    def _clear_logo(self):
        self.logo_path = ""
        self.logo_label.configure(text="Logo seçilmedi", text_color="#9CA3AF")
        self._update_preview_image()

    def _save_thumbnail(self):
        try:
            out = generate_thumbnail_jpg(
                video_path=self.clip_path, sec=self.current_sec,
                title_text=self.overlay_text.get().strip(), logo_path=self.logo_path,
                logo_opacity=float(self.logo_opacity_slider.get()),
                logo_scale=float(self.logo_scale_slider.get()), logo_pos=self.logo_pos_var.get()
            )
            self.status_label.configure(text=f"📸 Kaydedildi: {os.path.basename(out)}", text_color="#34D399")
        except Exception as err:
            self.status_label.configure(text=f"Kapak hatası: {err}", text_color="#EF4444")

    def _save_txt_pack(self):
        try:
            out = MetadataExporter.export_txt_pack(self.clip_path, game_name="CS2", custom_title=self.overlay_text.get().strip())
            self.status_label.configure(text=f"📄 Kaydedildi: {os.path.basename(out)}", text_color="#34D399")
        except Exception as err:
            self.status_label.configure(text=f"TXT hatası: {err}", text_color="#EF4444")

    def _on_scrub(self, val):
        self._load_frame(float(val))

    def _set_start(self):
        self.start_entry.delete(0, "end")
        self.start_entry.insert(0, str(self.current_sec))

    def _set_end(self):
        self.end_entry.delete(0, "end")
        self.end_entry.insert(0, str(self.current_sec))

    def _load_frame(self, sec: float):
        if not self.cap or not self.cap.isOpened():
            return
        self.current_sec = round(sec, 1)
        self.time_label.configure(text=f"{self.current_sec} / {self.duration} sn")
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, int(sec * self.fps))
        ret, frame = self.cap.read()
        if ret:
            self.current_raw_frame = frame
            self._update_preview_image()

    def _update_preview_image(self):
        if self.current_raw_frame is None:
            return
        frame = self.current_raw_frame.copy()
        frame = cv2.convertScaleAbs(frame, alpha=float(self.contrast_slider.get()), beta=float(self.brightness_slider.get()) * 255.0)
        sat = float(self.saturation_slider.get())
        preset = self.preset_var.get()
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
        img.thumbnail((270, 450))
        if self.logo_path and os.path.exists(self.logo_path):
            img = overlay_logo_on_pil(img, self.logo_path, float(self.logo_opacity_slider.get()), float(self.logo_scale_slider.get()), self.logo_pos_var.get(), 10)
        extra_text = self.overlay_text.get().strip()
        if extra_text:
            draw = ImageDraw.Draw(img)
            try:
                font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 18)
            except Exception:
                font = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), extra_text, font=font)
            draw.text(((img.width - (bbox[2] - bbox[0])) // 2, int(img.height * 0.08)), extra_text, font=font, fill="yellow", stroke_width=2, stroke_fill="black")

        ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
        self.preview_label.configure(image=ctk_img, text="")
        self.preview_label.image = ctk_img

    def _start_render(self):
        if self.is_rendering:
            return
        self.is_rendering = True
        self.apply_btn.configure(state="disabled")
        self.status_label.configure(text="İşleniyor...", text_color="#FBBF24")
        threading.Thread(target=self._render_worker, daemon=True).start()

    def _render_worker(self):
        try:
            speed = {"0.5x (Slow-Mo)": 0.5, "0.75x": 0.75, "1.0x (Normal)": 1.0, "1.25x": 1.25, "1.5x (Hızlı)": 1.5, "2.0x": 2.0}.get(self.speed_var.get(), 1.0)
            base, ext = os.path.splitext(self.clip_path)
            out_path = f"{base}_edited{ext}"
            s_txt, e_txt = self.start_entry.get().strip().replace(",", "."), self.end_entry.get().strip().replace(",", ".")
            clip_dur = max(1.0, ((float(e_txt) if e_txt else self.duration) - (float(s_txt) if s_txt else 0.0)) / speed)

            cmd = ["ffmpeg", "-y"]
            if s_txt:
                cmd.extend(["-ss", s_txt])
            cmd.extend(["-i", self.clip_path])
            if e_txt:
                cmd.extend(["-to", e_txt])

            has_logo = bool(self.logo_path and os.path.exists(self.logo_path))
            if has_logo:
                cmd.extend(["-i", self.logo_path])

            v_filters = [f"eq=contrast={round(float(self.contrast_slider.get()), 2)}:saturation={round(float(self.saturation_slider.get()), 2)}:brightness={round(float(self.brightness_slider.get()), 2)}"]
            if self.preset_var.get() == "Siyah-Beyaz":
                v_filters.append("hue=s=0")
            elif self.preset_var.get() == "Keskinleştir (Sharpen)":
                v_filters.append("unsharp=5:5:1.0:5:5:0.0")
            elif self.preset_var.get() == "Vinyet (Sinematik)":
                v_filters.append("vignette=PI/4")
            if speed != 1.0:
                v_filters.append(f"setpts={round(1.0 / speed, 4)}*PTS")
            if self.fade_in_var.get():
                v_filters.append("fade=t=in:st=0:d=0.8")
            if self.fade_out_var.get() and clip_dur > 1.0:
                v_filters.append(f"fade=t=out:st={round(clip_dur - 0.8, 2)}:d=0.8")
            if self.overlay_text.get().strip():
                safe = self.overlay_text.get().strip().replace(":", "\\:").replace("'", "")
                v_filters.append(f"drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='{safe}':fontcolor=yellow:fontsize=52:borderw=3:bordercolor=black:x=(w-text_w)/2:y=160")

            if has_logo:
                lw = max(32, int(int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1080) * float(self.logo_scale_slider.get())))
                pos = self.logo_pos_var.get()
                xy = "28:28" if pos == "Sol Üst" else ("main_w-overlay_w-28:28" if pos == "Sağ Üst" else ("28:main_h-overlay_h-28" if pos == "Sol Alt" else ("main_w-overlay_w-28:main_h-overlay_h-28" if pos == "Sağ Alt" else "(main_w-overlay_w)/2:(main_h-overlay_h)/2")))
                cmd.extend(["-filter_complex", f"[0:v]{','.join(v_filters)}[base];[1:v]scale={lw}:-1,format=rgba,colorchannelmixer=aa={round(float(self.logo_opacity_slider.get()), 2)}[lg];[base][lg]overlay={xy}[outv]", "-map", "[outv]", "-map", "0:a?"])
            else:
                cmd.extend(["-vf", ",".join(v_filters)])

            a_filters = ([f"atempo={speed}"] if speed != 1.0 else []) + (["afade=t=in:st=0:d=0.8"] if self.fade_in_var.get() else []) + ([f"afade=t=out:st={round(clip_dur - 0.8, 2)}:d=0.8"] if self.fade_out_var.get() and clip_dur > 1.0 else [])
            if a_filters:
                cmd.extend(["-af", ",".join(a_filters)])

            cmd.extend(["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "21", "-c:a", "aac", "-b:a", "192k", out_path])
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                cmd[cmd.index("h264_nvenc")] = "libx264"
                res = subprocess.run(cmd, capture_output=True, text=True)

            if res.returncode == 0 and os.path.exists(out_path):
                self.after(0, lambda: self.status_label.configure(text=f"✅ Kaydedildi: {os.path.basename(out_path)}", text_color="#34D399"))
                if self.on_saved:
                    self.after(0, lambda p=out_path: self.on_saved(p))
            else:
                self.after(0, lambda: self.status_label.configure(text="Render hatası.", text_color="#EF4444"))
        finally:
            self.is_rendering = False
            self.after(0, lambda: self.apply_btn.configure(state="normal"))

    def _run_jump_cut(self):
        self._run_bg_tool("⚡ Sessiz anlar kesiliyor...", lambda: JumpCutter.remove_silence(self.clip_path, use_gpu=True), "Jump Cut")

    def _run_karaoke(self):
        def task():
            eng = KaraokeSubtitleEngine(model_size="small")
            return eng.burn_ass(self.clip_path, eng.generate_karaoke_ass(self.clip_path, language="tr", highlight_color="Sarı"), use_gpu=True)
        self._run_bg_tool("✨ Karaoke altyazı üretiliyor...", task, "Karaoke")

    def _run_impact_fx(self):
        hit_s = self.current_sec
        self._run_bg_tool(f"💥 {hit_s}s için Zoom/Shake...", lambda: ImpactFX.apply_hit_zoom_shake(self.clip_path, hit_sec=hit_s, use_gpu=True), "Zoom/Shake")

    def _run_bg_tool(self, start_msg: str, fn, label: str):
        if self.is_rendering:
            return
        self.is_rendering = True
        self.status_label.configure(text=start_msg, text_color="#FBBF24")
        def worker():
            try:
                out = fn()
                self.after(0, lambda p=out: self.status_label.configure(text=f"✅ {label} hazır: {os.path.basename(p)}", text_color="#34D399"))
                if self.on_saved:
                    self.after(0, lambda p=out: self.on_saved(p))
            except Exception as err:
                self.after(0, lambda e=str(err): self.status_label.configure(text=f"{label} hatası: {e}", text_color="#EF4444"))
            finally:
                self.is_rendering = False
        threading.Thread(target=worker, daemon=True).start()

    def _on_close(self):
        if self.cap:
            self.cap.release()
        self.destroy()

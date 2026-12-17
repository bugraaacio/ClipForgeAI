import os
import subprocess
import threading
from tkinter import filedialog
import customtkinter as ctk

from config.settings import OUTPUT_DIR


class ClipMergerWindow(ctk.CTkToplevel):
    """Birden fazla klibi sırayla birleştirip araya kararma (fade) efekti ekleyen v3.0 montaj aracı."""

    def __init__(self, parent, on_merged=None):
        super().__init__(parent)
        self.on_merged = on_merged
        self.clip_paths = []
        self.is_merging = False

        self.title("🎬 Klip Birleştirici (Montaj Studio) — v3.0")
        self.geometry("560x520")
        self.minsize(500, 460)
        self.grab_set()

        self._build_ui()

    def _build_ui(self):
        ctk.CTkLabel(
            self, text="🎬 Klip Birleştirici & Montaj", font=ctk.CTkFont(size=18, weight="bold")
        ).pack(pady=(16, 4), padx=20, anchor="w")

        ctk.CTkLabel(
            self, text="Birden fazla klibi seçip tek bir Shorts / Özet videosu haline getir.",
            font=ctk.CTkFont(size=12), text_color="#9CA3AF"
        ).pack(pady=(0, 12), padx=20, anchor="w")

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkButton(
            btn_row, text="➕ Klipleri Seç", height=32,
            fg_color="#2563EB", hover_color="#1D4ED8",
            font=ctk.CTkFont(size=12, weight="bold"), command=self._add_clips
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            btn_row, text="🗑 Listeyi Temizle", height=32,
            fg_color="#7F1D1D", hover_color="#991B1B",
            command=self._clear_clips
        ).pack(side="left")

        self.list_scroll = ctk.CTkScrollableFrame(self, height=210, corner_radius=10)
        self.list_scroll.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        self._refresh_list()

        # Kararma & Çıktı Ayarları
        opts_frame = ctk.CTkFrame(self, corner_radius=8)
        opts_frame.pack(fill="x", padx=20, pady=(0, 12))

        self.fade_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            opts_frame, text="🌑 Kliplerin başına/sonuna yumuşak kararma (0.5 sn Fade)",
            variable=self.fade_var, font=ctk.CTkFont(size=12, weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 6))

        name_row = ctk.CTkFrame(opts_frame, fg_color="transparent")
        name_row.pack(fill="x", padx=12, pady=(0, 10))
        ctk.CTkLabel(name_row, text="Çıktı Adı:", font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 8))
        self.output_name_entry = ctk.CTkEntry(name_row, placeholder_text="montaj_v3")
        self.output_name_entry.insert(0, "montaj_klip")
        self.output_name_entry.pack(side="left", fill="x", expand=True)

        self.status_label = ctk.CTkLabel(
            self, text="Hazır — En az 2 klip seçin.", font=ctk.CTkFont(size=12), text_color="#9CA3AF"
        )
        self.status_label.pack(pady=(0, 6))

        self.merge_btn = ctk.CTkButton(
            self, text="🚀 Klipleri Birleştir ve Kaydet", height=40,
            fg_color="#10B981", hover_color="#059669",
            font=ctk.CTkFont(size=13, weight="bold"), command=self._start_merge
        )
        self.merge_btn.pack(fill="x", padx=20, pady=(0, 16))

    def _add_clips(self):
        paths = filedialog.askopenfilenames(
            title="Birleştirilecek Klipleri Seç",
            initialdir=OUTPUT_DIR if os.path.exists(OUTPUT_DIR) else None,
            filetypes=[("Video Dosyaları", "*.mp4 *.mkv *.mov")]
        )
        if paths:
            self.clip_paths.extend(paths)
            self._refresh_list()
            self.status_label.configure(text=f"{len(self.clip_paths)} klip sırada.")

    def _clear_clips(self):
        self.clip_paths.clear()
        self._refresh_list()
        self.status_label.configure(text="Liste temizlendi.")

    def _refresh_list(self):
        for w in self.list_scroll.winfo_children():
            w.destroy()
        if not self.clip_paths:
            ctk.CTkLabel(
                self.list_scroll, text="Henüz klip eklenmedi.", text_color="#9CA3AF"
            ).pack(pady=30)
            return
        for i, p in enumerate(self.clip_paths, start=1):
            row = ctk.CTkFrame(self.list_scroll, corner_radius=6)
            row.pack(fill="x", pady=3, padx=4)
            ctk.CTkLabel(
                row, text=f"{i}. {os.path.basename(p)}", font=ctk.CTkFont(size=12)
            ).pack(side="left", padx=10, pady=6)

    def _start_merge(self):
        if self.is_merging:
            return
        if len(self.clip_paths) < 2:
            self.status_label.configure(text="Uyarı: Birleştirmek için en az 2 klip seçin!", text_color="#FBBF24")
            return
        self.is_merging = True
        self.merge_btn.configure(state="disabled")
        self.status_label.configure(text="Klipler birleştiriliyor, lütfen bekleyin...", text_color="#FBBF24")
        threading.Thread(target=self._merge_worker, daemon=True).start()

    def _merge_worker(self):
        try:
            out_name = self.output_name_entry.get().strip() or "montaj_klip"
            if not out_name.lower().endswith(".mp4"):
                out_name += ".mp4"
            out_dir = os.path.join(OUTPUT_DIR, "Montajlar")
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, out_name)

            use_fade = self.fade_var.get()
            n = len(self.clip_paths)

            cmd = ["ffmpeg", "-y"]
            for p in self.clip_paths:
                cmd.extend(["-i", p])

            filter_parts = []
            concat_inputs = []
            for i in range(n):
                if use_fade:
                    filter_parts.append(
                        f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                        f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,"
                        f"fade=t=in:st=0:d=0.5[v{i}];"
                    )
                else:
                    filter_parts.append(
                        f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                        f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1[v{i}];"
                    )
                concat_inputs.append(f"[v{i}][{i}:a]")

            filter_complex = "".join(filter_parts) + "".join(concat_inputs) + f"concat=n={n}:v=1:a=1[outv][outa]"
            cmd.extend([
                "-filter_complex", filter_complex,
                "-map", "[outv]", "-map", "[outa]",
                "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "21",
                "-c:a", "aac", "-b:a", "192k",
                out_path
            ])

            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                cmd[cmd.index("h264_nvenc")] = "libx264"
                res = subprocess.run(cmd, capture_output=True, text=True)

            if res.returncode == 0 and os.path.exists(out_path):
                self.after(0, lambda: self.status_label.configure(
                    text=f"✅ Birleştirildi: output_clips/Montajlar/{out_name}", text_color="#34D399"
                ))
                if self.on_merged:
                    self.after(0, lambda p=out_path: self.on_merged(p))
            else:
                self.after(0, lambda: self.status_label.configure(
                    text="Hata: Kliplerde ses kanalı olduğundan emin olun.", text_color="#EF4444"
                ))
        finally:
            self.is_merging = False
            self.after(0, lambda: self.merge_btn.configure(state="normal"))

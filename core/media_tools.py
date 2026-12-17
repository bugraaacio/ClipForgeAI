import os
import cv2
from PIL import Image, ImageDraw, ImageFont


def overlay_logo_on_pil(
    base_img: Image.Image,
    logo_path: str,
    opacity: float = 0.85,
    scale_ratio: float = 0.20,
    position: str = "Sağ Üst",
    margin: int = 16,
) -> Image.Image:
    """PIL görüntüsünün üzerine istenen şeffaflık, boyut ve konumda logo/resim ekler."""
    if not logo_path or not os.path.exists(logo_path):
        return base_img

    try:
        logo = Image.open(logo_path).convert("RGBA")
        target_w = max(24, int(base_img.width * scale_ratio))
        ratio = target_w / max(1, logo.width)
        target_h = max(24, int(logo.height * ratio))
        logo = logo.resize((target_w, target_h), Image.Resampling.LANCZOS)

        # Şeffaflık (opacity) uygula
        alpha = logo.split()[3]
        alpha = alpha.point(lambda p: int(p * max(0.0, min(1.0, opacity))))
        logo.putalpha(alpha)

        if position == "Sol Üst":
            x, y = margin, margin
        elif position == "Sağ Üst":
            x, y = base_img.width - target_w - margin, margin
        elif position == "Sol Alt":
            x, y = margin, base_img.height - target_h - margin
        elif position == "Sağ Alt":
            x, y = base_img.width - target_w - margin, base_img.height - target_h - margin
        else:  # Orta
            x, y = (base_img.width - target_w) // 2, (base_img.height - target_h) // 2

        base_rgba = base_img.convert("RGBA")
        base_rgba.alpha_composite(logo, (x, y))
        return base_rgba.convert("RGB")
    except Exception:
        return base_img


def generate_thumbnail_jpg(
    video_path: str,
    sec: float,
    title_text: str = "",
    logo_path: str = "",
    logo_opacity: float = 0.85,
    logo_scale: float = 0.22,
    logo_pos: str = "Sağ Üst",
    out_path: str = "",
) -> str:
    """Videonun belirtilen saniyesinden yüksek kaliteli kapak fotoğrafı (JPG) üretir."""
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(sec * fps))
    ret, frame = cap.read()
    cap.release()

    if not ret:
        raise RuntimeError("Kapak için kare okunamadı.")

    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

    # Logo ekle
    if logo_path and os.path.exists(logo_path):
        img = overlay_logo_on_pil(
            img,
            logo_path=logo_path,
            opacity=logo_opacity,
            scale_ratio=logo_scale,
            position=logo_pos,
            margin=32,
        )

    # Büyük kapak başlığı
    if title_text.strip():
        draw = ImageDraw.Draw(img)
        font_size = max(48, int(img.width * 0.08))
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()
        text = title_text.strip().upper()
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        tx = (img.width - tw) // 2
        ty = int(img.height * 0.14)
        draw.text((tx, ty), text, font=font, fill="yellow", stroke_width=6, stroke_fill="black")

    if not out_path:
        base, _ = os.path.splitext(video_path)
        out_path = f"{base}_kapak.jpg"

    img.save(out_path, "JPEG", quality=95)
    return out_path

import cv2
import numpy as np


class SmartFacecamDetector:
    """OpenCV Haar Cascade ile videodaki yüzün hangi köşede (facecam) olduğunu otomatik bulur."""

    @staticmethod
    def detect_corner(video_path: str, sample_frames: int = 12) -> str:
        # Modül eksikse uygulamanın çökmemesi için güvenli kontrol
        if not hasattr(cv2, "CascadeClassifier") or not hasattr(cv2, "data"):
            return "top_left"

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return "top_left"

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1080)

        if total_frames <= 0:
            cap.release()
            return "top_left"

        try:
            cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        except Exception:
            cap.release()
            return "top_left"

        counts = {"top_left": 0, "top_right": 0, "bottom_left": 0, "bottom_right": 0}
        step = max(1, total_frames // sample_frames)

        for i in range(0, total_frames, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, i)
            ret, frame = cap.read()
            if not ret:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(40, 40))
            for (x, y, fw, fh) in faces:
                cx, cy = x + fw / 2, y + fh / 2
                if cx < w * 0.35 and cy < h * 0.45:
                    counts["top_left"] += 1
                elif cx > w * 0.65 and cy < h * 0.45:
                    counts["top_right"] += 1
                elif cx < w * 0.35 and cy > h * 0.55:
                    counts["bottom_left"] += 1
                elif cx > w * 0.65 and cy > h * 0.55:
                    counts["bottom_right"] += 1

        cap.release()
        best = max(counts, key=counts.get)
        return best if counts[best] > 0 else "top_left"


class VisualMotionAnalyzer:
    """Kill-feed, skor değişimi veya ani aksiyon patlamalarını görsel olarak tarar."""

    @staticmethod
    def detect_visual_peaks(video_path: str, max_clips: int = 3, clip_len: int = 15) -> list[dict]:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return []

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = total_frames / fps if fps > 0 else 0
        if duration < clip_len:
            cap.release()
            return []

        scores = []
        prev_roi = None
        step = max(1, int(fps))

        for f_idx in range(0, total_frames, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
            ret, frame = cap.read()
            if not ret:
                continue
            h, w = frame.shape[:2]
            small = cv2.resize(frame[0:int(h * 0.35), int(w * 0.60):w], (160, 90))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            if prev_roi is not None:
                diff = float(np.mean(cv2.absdiff(gray, prev_roi)))
                scores.append((f_idx / fps, diff))
            prev_roi = gray

        cap.release()
        if not scores:
            return []

        scores.sort(key=lambda x: x[1], reverse=True)
        picked = []
        for sec, sc in scores:
            if all(abs(sec - p["peak_sec"]) >= clip_len for p in picked):
                st = max(0.0, round(sec - clip_len * 0.7, 1))
                en = min(round(duration, 1), round(st + clip_len, 1))
                picked.append({
                    "clip_id": len(picked) + 1,
                    "peak_sec": round(sec, 1),
                    "start_time": st,
                    "end_time": en,
                    "hype_score": round(min(99.9, max(60.0, sc * 2.5)), 1),
                })
            if len(picked) >= max_clips:
                break

        return sorted(picked, key=lambda x: x["start_time"])

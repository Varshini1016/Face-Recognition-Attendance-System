"""
Recognition Engine - Face Recognition Attendance System 2.0
Uses: Haar Cascade (detection) + LBPH Face Recognizer (recognition)
Both are fully built into OpenCV - zero downloads, zero external dependencies.
"""

import os
import cv2
import numpy as np
import pickle
import time
from datetime import datetime

import database

# ─── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
DATASET_DIR  = os.path.join(BASE_DIR, 'dataset')
MODEL_DIR    = os.path.join(BASE_DIR, 'trained_model')
MODEL_PATH   = os.path.join(MODEL_DIR, 'lbph_model.yml')
LABELS_PATH  = os.path.join(MODEL_DIR, 'labels.pickle')

os.makedirs(DATASET_DIR, exist_ok=True)
os.makedirs(MODEL_DIR,   exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, 'static', 'qr_codes'),      exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, 'static', 'unknown_faces'), exist_ok=True)

# ─── Haar Cascade (face detector) ─────────────────────────────────────────────
CASCADE_PATH  = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
face_cascade  = cv2.CascadeClassifier(CASCADE_PATH)

# ─── LBPH recognizer (face recognizer) ────────────────────────────────────────
lbph = cv2.face.LBPHFaceRecognizer_create(
    radius=1, neighbors=8, grid_x=8, grid_y=8, threshold=80.0
)
model_trained = False        # becomes True after train_model() or load on startup
label_map     = {}           # int label -> roll_number string

# ─── QR code detector ─────────────────────────────────────────────────────────
qr_detector = cv2.QRCodeDetector()

# ─── Log throttle timestamps ───────────────────────────────────────────────────
_last_spoof_log   = 0.0
_last_unknown_log = 0.0


# ══════════════════════════════════════════════════════════════════════════════
#  PUBLIC API
# ══════════════════════════════════════════════════════════════════════════════

def initialize_engine():
    """Load saved LBPH model + label map (if they exist)."""
    global model_trained, label_map

    if os.path.exists(MODEL_PATH) and os.path.exists(LABELS_PATH):
        try:
            lbph.read(MODEL_PATH)
            with open(LABELS_PATH, 'rb') as f:
                label_map = pickle.load(f)
            model_trained = True
            print(f"[Engine] LBPH model loaded — {len(label_map)} students.")
        except Exception as e:
            print(f"[Engine] Could not load saved model: {e}")
    else:
        print("[Engine] No trained model found yet. Register students first.")

    print("[Engine] Haar Cascade + LBPH engine ready.")
    return True


def train_model():
    """
    Walk dataset/, compute LBPH encodings for every student,
    save model.yml + labels.pickle.
    """
    global model_trained, label_map

    faces, labels = [], []
    new_label_map = {}
    label_counter = 0

    if not os.path.exists(DATASET_DIR) or not os.listdir(DATASET_DIR):
        print("[Train] Dataset directory is empty.")
        return False

    for roll_no in os.listdir(DATASET_DIR):
        student_dir = os.path.join(DATASET_DIR, roll_no)
        if not os.path.isdir(student_dir):
            continue

        int_label = label_counter
        new_label_map[int_label] = roll_no
        label_counter += 1

        for img_name in os.listdir(student_dir):
            img_path = os.path.join(student_dir, img_name)
            img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            img = cv2.resize(img, (200, 200))
            # Histogram equalisation → better under varying lighting
            img = cv2.equalizeHist(img)
            faces.append(img)
            labels.append(int_label)

    if len(faces) == 0:
        print("[Train] No usable face images found.")
        return False

    lbph.train(faces, np.array(labels))
    lbph.save(MODEL_PATH)

    label_map = new_label_map
    with open(LABELS_PATH, 'wb') as f:
        pickle.dump(label_map, f)

    model_trained = True
    print(f"[Train] Model trained with {len(faces)} images across {label_counter} students.")
    return True


# ─── Liveness: Laplacian variance ─────────────────────────────────────────────
def _is_live(face_bgr, threshold=60.0):
    if face_bgr is None or face_bgr.size == 0:
        return True, 0.0            # skip check on empty crop
    gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
    score = cv2.Laplacian(gray, cv2.CV_64F).var()
    return score >= threshold, score


# ─── Mask detection: lower-half edge-density ──────────────────────────────────
def _has_mask(face_bgr):
    if face_bgr is None or face_bgr.size == 0:
        return False
    h, w = face_bgr.shape[:2]
    if h < 30 or w < 30:
        return False
    try:
        gray  = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
        upper = gray[0:int(h * 0.45), :]
        lower = gray[int(h * 0.50):, :]
        if upper.size == 0 or lower.size == 0:
            return False
        up_density  = np.sum(cv2.Canny(upper, 50, 150) > 0) / (upper.size + 1e-6)
        lo_density  = np.sum(cv2.Canny(lower, 50, 150) > 0) / (lower.size + 1e-6)
        lo_std      = float(np.std(lower))
        return (lo_density < 0.015 and up_density > 0.03) or (lo_std < 18.0)
    except Exception:
        return False


# ─── Main per-frame pipeline ───────────────────────────────────────────────────
def process_frame(frame, liveness_check=True, mask_check=True, qr_check=True):
    """
    Detect faces, run liveness / mask / recognition checks,
    draw HUD overlay, auto-mark attendance.
    Returns annotated frame + list of result dicts.
    """
    global _last_spoof_log, _last_unknown_log

    h, w = frame.shape[:2]
    results = []

    # 1. QR scan ────────────────────────────────────────────────────────────────
    qr_roll = None
    if qr_check:
        try:
            ok, data, pts, _ = qr_detector.detectAndDecode(frame)
            if ok and data:
                qr_roll = data.strip()
                if pts is not None:
                    pts = np.int32(pts[0])
                    for i in range(len(pts)):
                        cv2.line(frame, tuple(pts[i]),
                                 tuple(pts[(i+1) % len(pts)]), (0, 255, 255), 2)
                    cv2.putText(frame, f"QR: {qr_roll}",
                                (pts[0][0], pts[0][1] - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        except Exception as e:
            print(f"[QR] {e}")

    # 2. Face detection (Haar Cascade) ─────────────────────────────────────────
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)

    detected = face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(60, 60),
        flags=cv2.CASCADE_SCALE_IMAGE
    )

    for (x, y, fw, fh) in (detected if len(detected) else []):
        # Clamp to frame
        x1, y1 = max(0, x), max(0, y)
        x2, y2 = min(w, x + fw), min(h, y + fh)
        face_bgr  = frame[y1:y2, x1:x2]
        face_gray = gray[y1:y2, x1:x2]

        # ── Liveness check ────────────────────────────────────────────────────
        live, lap_score = (True, 999.0)
        if liveness_check:
            live, lap_score = _is_live(face_bgr)

        # ── Mask check ────────────────────────────────────────────────────────
        masked = False
        if mask_check:
            masked = _has_mask(face_bgr)

        # ── Recognition (LBPH) ────────────────────────────────────────────────
        name        = "Unknown"
        roll_number = "Unknown"
        confidence  = 0.0

        if model_trained and face_gray.size > 0:
            try:
                face_resized = cv2.resize(face_gray, (200, 200))
                label, dist  = lbph.predict(face_resized)
                # LBPH distance: lower = better; threshold already set in constructor
                if dist < 80.0 and label in label_map:
                    roll_number = label_map[label]
                    confidence  = round((1 - dist / 100.0) * 100, 1)
                    student     = database.get_student(roll_number)
                    if student:
                        name = student['name']
            except Exception as e:
                print(f"[LBPH] predict error: {e}")

        results.append({
            "box":          (x1, y1, x2 - x1, y2 - y1),
            "name":         name,
            "roll_number":  roll_number,
            "confidence":   confidence,
            "is_live":      live,
            "lap_score":    lap_score,
            "has_mask":     masked,
        })

    # 3. HUD drawing ────────────────────────────────────────────────────────────
    for res in results:
        x, y, bw, bh = res["box"]
        name        = res["name"]
        roll_number = res["roll_number"]
        live        = res["is_live"]
        masked      = res["has_mask"]
        conf        = res["confidence"]

        # Choose bracket colour
        if not live:
            color       = (40,  40, 220)    # Red  — spoof
            status_text = "SPOOF DETECTED"
        elif masked:
            color       = (30, 200, 220)    # Yellow — mask
            status_text = "Remove Mask"
        elif name != "Unknown":
            color       = (40, 200,  80)    # Green — matched
            status_text = f"Verified ({conf}%)"
        else:
            color       = (160, 160, 160)   # Gray — unknown
            status_text = "Scanning..."

        # Corner-bracket HUD
        d, t = 18, 3
        for (px, py, sx, sy) in [
            (x,       y,       1,  1),
            (x + bw,  y,      -1,  1),
            (x,       y + bh,  1, -1),
            (x + bw,  y + bh, -1, -1),
        ]:
            cv2.line(frame, (px, py), (px + sx * d, py),       color, t)
            cv2.line(frame, (px, py), (px,       py + sy * d), color, t)

        # Name label
        label_y = y - 10 if y > 20 else y + bh + 18
        cv2.putText(frame,
                    f"{name}  {status_text}" + (f"  ID:{roll_number}" if name != "Unknown" else ""),
                    (x, label_y), cv2.FONT_HERSHEY_SIMPLEX, 0.52, color, 2)

        # Telemetry beneath box
        live_str = "LIVE" if live else "SPOOF"
        mask_str = "YES"  if masked else "NO"
        cv2.putText(frame, f"Liveness:{live_str}({int(res['lap_score'])}) Mask:{mask_str}",
                    (x, y + bh + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (180, 180, 180), 1)

        # 4. Auto-mark attendance ───────────────────────────────────────────────
        if name != "Unknown" and live and not masked:
            final_roll = roll_number
            method     = "Hybrid" if (qr_roll and qr_roll == roll_number) else "Face"
            ok, info   = database.mark_attendance(final_roll, "Present", method)
            if ok:
                print(f"[Attendance] {info['name']} marked via {method}")
                _sync_csv()
                _send_notification(info)

        elif qr_roll and name == "Unknown":
            cv2.putText(frame, "QR Detected — Face verification pending...",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)

        # 5. Security logging (throttled) ──────────────────────────────────────
        now = time.time()
        if not live and (now - _last_spoof_log > 5.0):
            _last_spoof_log = now
            _save_event(frame, "Spoof Attempt", "spoof")

        elif name == "Unknown" and not masked and (now - _last_unknown_log > 10.0):
            _last_unknown_log = now
            _save_event(frame, "Unknown Person", "unknown")

    return frame, results


# ══════════════════════════════════════════════════════════════════════════════
#  Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _save_event(frame, event_type, prefix):
    ts   = datetime.now().strftime('%Y%m%d_%H%M%S')
    name = f"{prefix}_{ts}.jpg"
    path = os.path.join(BASE_DIR, 'static', 'unknown_faces', name)
    cv2.imwrite(path, frame)
    database.log_security_event(event_type, f"/static/unknown_faces/{name}")


def _sync_csv():
    import pandas as pd
    dest = os.path.join(BASE_DIR, 'attendance')
    os.makedirs(dest, exist_ok=True)
    logs = database.get_attendance_logs()
    if not logs:
        return
    df = pd.DataFrame(logs)[['name', 'roll_number', 'department', 'date', 'time', 'status']]
    df.columns = ['Name', 'Roll No', 'Department', 'Date', 'Time', 'Status']
    df.to_csv(os.path.join(dest, 'attendance.csv'), index=False)


def _send_notification(info):
    dest = os.path.join(BASE_DIR, 'attendance')
    os.makedirs(dest, exist_ok=True)
    msg = (
        f"[EMAIL → {info.get('email','—')}]\n"
        f"Subject: Attendance Confirmed\n"
        f"Dear {info['name']},\n"
        f"Date: {info['date']}  Time: {info['time']}  Status: {info['status']}\n"
        f"System: FRAS 2.0  Timestamp: {datetime.now().isoformat()}\n"
        f"{'─'*60}\n"
    )
    with open(os.path.join(dest, 'email_logs.txt'), 'a') as f:
        f.write(msg)
    print("[Email] Notification logged.")

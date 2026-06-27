import os
import cv2
import numpy as np
import threading
import time
import qrcode
from datetime import datetime, timedelta
from flask import Flask, render_template, Response, request, jsonify, send_file

import database
import recognition_engine

app = Flask(__name__)

# Base directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(BASE_DIR, 'static')

# Thread-safe Camera Manager
class CameraManager:
    def __init__(self):
        self.video = None
        self.frame = None
        self.is_running = False
        self.thread = None
        self.lock = threading.Lock()
        self.clients_count = 0
        
    def start(self):
        with self.lock:
            self.clients_count += 1
            if not self.is_running:
                # Try camera indices 0, then 1 with DirectShow backend first (Windows optimized)
                for cam_idx in [0, 1]:
                    self.video = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW)
                    if not self.video.isOpened():
                        # Fallback to default backend if DirectShow fails
                        self.video = cv2.VideoCapture(cam_idx)
                    if self.video.isOpened():
                        break
                if not self.video or not self.video.isOpened():
                    print("Error: Could not open any webcam.")
                    self.clients_count -= 1
                    return False
                self.is_running = True
                self.thread = threading.Thread(target=self._keep_reading, daemon=True)
                self.thread.start()
                print("Webcam stream started successfully.")
        return True
        
    def stop(self):
        with self.lock:
            if self.clients_count > 0:
                self.clients_count -= 1
            if self.clients_count == 0 and self.is_running:
                self.is_running = False
                if self.thread:
                    self.thread.join(timeout=1.0)
                if self.video:
                    self.video.release()
                self.video = None
                self.frame = None
                print("Webcam stream stopped.")
                
    def _keep_reading(self):
        while self.is_running:
            success, frame = self.video.read()
            if success:
                self.frame = frame
            time.sleep(0.01) # Small delay to yield CPU
                
    def get_frame(self):
        return self.frame

camera = CameraManager()

# Background initialization
def initialize_app():
    database.init_db()
    recognition_engine.initialize_engine()

# Start background initialization thread so server boots instantly
threading.Thread(target=initialize_app, daemon=True).start()

# --- WEB ROUTES ---

@app.route('/')
def index():
    """Main Dashboard Route."""
    stats = database.get_dashboard_stats()
    logs = database.get_attendance_logs()
    # Limit dashboard logs to first 10 entries
    logs = logs[:10]
    return render_template('dashboard.html', stats=stats, logs=logs)

@app.route('/scanner')
def scanner():
    """Webcam scanning HUD interface."""
    return render_template('scanner.html')

@app.route('/register')
def register():
    """Student Registration page."""
    return render_template('register.html')

# --- STREAMING & IMAGE PROCESSING VIEWS ---

def generate_video_stream():
    """MJPEG stream generator function."""
    camera.start()
    try:
        while True:
            frame = camera.get_frame()
            if frame is None:
                # Return a dark placeholder while the webcam warms up
                placeholder = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(placeholder, "Initializing Camera...",
                            (140, 230), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 229, 255), 2)
                cv2.putText(placeholder, "Please wait...",
                            (230, 270), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (150, 150, 150), 1)
                _, jpeg = cv2.imencode('.jpg', placeholder)
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n\r\n')
                time.sleep(0.1)
                continue
                
            # Process frame with face/mask/spoof/QR detection
            processed_frame, _ = recognition_engine.process_frame(
                frame.copy(), 
                liveness_check=True, 
                mask_check=True, 
                qr_check=True
            )
            
            # Encode frame to JPG
            ret, jpeg = cv2.imencode('.jpg', processed_frame)
            if not ret:
                continue
                
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n\r\n')
            time.sleep(0.03) # Frame limit (~30 FPS)
    finally:
        camera.stop()

@app.route('/video_feed')
def video_feed():
    """Route that feeds the MJPEG webcam stream to index/scanner pages."""
    return Response(generate_video_stream(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/registration_feed')
def registration_feed():
    """Simple raw camera feed route for photo capture page."""
    camera.start()
    def gen():
        try:
            while True:
                frame = camera.get_frame()
                if frame is None:
                    time.sleep(0.1)
                    continue
                # Optional: draw basic face guide oval
                h, w, _ = frame.shape
                cv2.ellipse(frame, (w//2, h//2), (w//6, h//4), 0, 0, 360, (255, 255, 255), 2)
                ret, jpeg = cv2.imencode('.jpg', frame)
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n\r\n')
                time.sleep(0.03)
        finally:
            camera.stop()
    return Response(gen(), mimetype='multipart/x-mixed-replace; boundary=frame')

# --- API ENDPOINTS ---

@app.route('/api/register_student', methods=['POST'])
def register_student():
    """Registers student metadata and generates their QR code."""
    data = request.json
    name = data.get('name')
    roll_number = data.get('roll_number')
    department = data.get('department')
    email = data.get('email')
    
    if not (name and roll_number and department):
        return jsonify({"success": False, "message": "Missing fields"}), 400
        
    # Generate QR Code
    qr_filename = f"{roll_number}.png"
    qr_rel_path = f"/static/qr_codes/{qr_filename}"
    qr_abs_path = os.path.join(static_dir, 'qr_codes', qr_filename)
    
    try:
        qr = qrcode.QRCode(version=1, box_size=10, border=4)
        qr.add_data(roll_number)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white")
        qr_img.save(qr_abs_path)
    except Exception as e:
        print(f"Failed to generate QR: {e}")
        qr_rel_path = None
        
    # Add to DB
    success = database.add_student(roll_number, name, department, email, qr_rel_path)
    if success:
        return jsonify({"success": True, "message": "Student metadata registered. Next: Capture Faces."})
    else:
        return jsonify({"success": False, "message": "Failed to add student to database."}), 500

@app.route('/api/capture_photos/<roll_number>', methods=['POST'])
def capture_photos(roll_number):
    """
    Captures 15 face images using the webcam.
    Automatically detects a face, crops it, and saves it to the dataset folder.
    Then trains the face encodings.
    """
    # Verify student exists
    student = database.get_student(roll_number)
    if not student:
        return jsonify({"success": False, "message": "Student not found in database. Register details first."}), 400
        
    student_dataset_dir = os.path.join(recognition_engine.DATASET_DIR, roll_number)
    os.makedirs(student_dataset_dir, exist_ok=True)
    
    # Open camera briefly to capture face snapshots
    camera.start()
    time.sleep(1.0) # Warm up camera
    
    captured = 0
    attempts = 0
    max_attempts = 100
    
    # Standard Haar Cascade for fast face detection/cropping on registration
    cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    face_cascade = cv2.CascadeClassifier(cascade_path)
    
    try:
        while captured < 15 and attempts < max_attempts:
            attempts += 1
            frame = camera.get_frame()
            if frame is None:
                time.sleep(0.05)
                continue
                
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, 1.3, 5)
            
            for (x, y, w, h) in faces:
                # Crop and save face
                face_crop = frame[y:y+h, x:x+w]
                if face_crop.size == 0:
                    continue
                    
                captured += 1
                img_path = os.path.join(student_dataset_dir, f"{captured}.jpg")
                cv2.imwrite(img_path, face_crop)
                
                # Small delay to capture slightly different angles
                time.sleep(0.2)
                break
                
            time.sleep(0.05)
    finally:
        camera.stop()
        
    if captured < 5:
        return jsonify({
            "success": False, 
            "message": f"Failed to capture enough clear faces. Only captured {captured}. Please try again."
        }), 500
        
    # Re-build/train the models
    train_success = recognition_engine.train_model()
    
    if train_success:
        return jsonify({
            "success": True, 
            "message": f"Successfully captured {captured} faces and trained matching model!"
        })
    else:
        return jsonify({
            "success": True, 
            "message": f"Captured {captured} faces, but model training failed. Will use manual fallback."
        })

@app.route('/api/export_attendance')
def export_attendance():
    """Exports attendance records to CSV or Excel file."""
    export_format = request.args.get('format', 'csv')
    date_filter = request.args.get('date', None)
    
    logs = database.get_attendance_logs(date_filter)
    if not logs:
        return "No logs available to export.", 404
        
    import pandas as pd
    df = pd.DataFrame(logs)
    # Re-order and clean columns
    df_export = df[['name', 'roll_number', 'department', 'date', 'time', 'status', 'verification_method']]
    df_export.columns = ['Student Name', 'Roll Number', 'Department', 'Date', 'Time', 'Status', 'Verification Method']
    
    export_dir = os.path.join(BASE_DIR, 'attendance')
    os.makedirs(export_dir, exist_ok=True)
    
    if export_format == 'xlsx':
        file_path = os.path.join(export_dir, 'attendance_report.xlsx')
        df_export.to_excel(file_path, index=False)
        mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        attachment_filename = 'attendance_report.xlsx'
    else:
        file_path = os.path.join(export_dir, 'attendance_report.csv')
        df_export.to_csv(file_path, index=False)
        mimetype = 'text/csv'
        attachment_filename = 'attendance_report.csv'
        
    return send_file(file_path, as_attachment=True, download_name=attachment_filename, mimetype=mimetype)

@app.route('/api/get_analytics')
def get_analytics():
    """Returns analytics data (last 7 days attendance rates and department ratios)."""
    conn = database.get_db_connection()
    cursor = conn.cursor()
    
    # 1. Attendance rates for last 7 days
    today = datetime.now()
    dates = [(today - timedelta(days=i)).strftime('%Y-%m-%d') for i in range(6, -1, -1)]
    
    cursor.execute("SELECT COUNT(*) FROM students")
    total_students = cursor.fetchone()[0]
    
    rates = []
    for d in dates:
        cursor.execute("SELECT COUNT(DISTINCT roll_number) FROM attendance WHERE date = ?", (d,))
        count = cursor.fetchone()[0]
        rate = round((count / total_students * 100), 1) if total_students > 0 else 0
        rates.append(rate)
        
    # 2. Defaulters
    defaulters = database.get_defaulters(75.0)
    
    # 3. Department distribution
    cursor.execute("SELECT department, COUNT(*) FROM students GROUP BY department")
    dept_distribution = dict(cursor.fetchall())
    
    # 4. Verification Method Distribution
    cursor.execute("SELECT verification_method, COUNT(*) FROM attendance GROUP BY verification_method")
    ver_distribution = dict(cursor.fetchall())
    
    conn.close()
    
    return jsonify({
        "dates": dates,
        "rates": rates,
        "defaulters": defaulters,
        "dept_distribution": dept_distribution,
        "ver_distribution": ver_distribution
    })

@app.route('/api/security_logs')
def get_security_logs():
    """Returns logs of security/spoof violations."""
    logs = database.get_security_logs()
    return jsonify(logs)

@app.route('/api/send_warning_email', methods=['POST'])
def send_warning_email():
    """Mocks sending warning emails to students below 75% attendance."""
    data = request.json
    roll_number = data.get('roll_number')
    student = database.get_student(roll_number)
    
    if not student:
        return jsonify({"success": False, "message": "Student not found."}), 400
        
    email_logs_path = os.path.join(BASE_DIR, 'attendance', 'email_logs.txt')
    os.makedirs(os.path.join(BASE_DIR, 'attendance'), exist_ok=True)
    
    warning_content = f"""[WARNING EMAIL SENT TO: {student['email'] or 'No Email'}]
Subject: URGENT: Low Attendance Warning
Dear {student['name']},

Our records show that your attendance in classes is currently below the required 75% threshold.
Details:
- Roll Number: {student['roll_number']}
- Action Required: Please meet with your department coordinator as soon as possible.
Timestamp: {datetime.now().isoformat()}
------------------------------------------------------------
"""
    with open(email_logs_path, 'a') as f:
        f.write(warning_content)
        
    return jsonify({"success": True, "message": f"Warning logged and mock email sent to {student['email']}!"})

@app.route('/api/attendance_logs')
def get_attendance_logs_api():
    """Returns list of all attendance logs."""
    logs = database.get_attendance_logs()
    return jsonify(logs)

if __name__ == '__main__':
    # Run the server locally on port 5000
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)

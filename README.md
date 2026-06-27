# Face Recognition Attendance System 2.0 (FRAS 2.0) 🖥️✨

An advanced, AI-powered biometric attendance management system combining Computer Vision, Machine Learning, and web-based dashboard analytics. FRAS 2.0 automatically identifies registered students via webcam streams, detects mask presence, performs liveness testing (anti-spoofing) to prevent photo cheating, offers QR-Face hybrid verification, and outputs comprehensive analytics reports.

---

## 🌟 Core & Advanced Features

### 1. Student Registration
- Dynamic database registration for Student Name, Roll Number, Department, and Email.
- Guided biometric scanner capturing 15 face samples under various angles to construct a robust dataset.
- Automatic student backup QR Code generation.

### 2. Dual Biometric Face Recognition Engine
- **Primary Engine**: Uses dlib-based 128-dimensional face encoding vectors (`face_recognition` library).
- **Secondary Fallback Engine**: Uses OpenCV's Deep Learning Neural Network models (**YuNet** for fast CNN-based face detection and **SFace** for face recognition). Falls back automatically if compiling dlib/dlib models is not supported on the host OS.

### 3. Anti-Spoof (Liveness Detection)
- Prevents identity spoofing (scanning phone screens or paper photos of a student).
- Analyzes face texture frequencies using **Laplacian Variance** (blur/flat surface checking).
- Refuses to log attendance and saves a snapshot log under `static/unknown_faces/` labeled `SPOOF DETECTED`.

### 4. Mask Detection
- Evaluates occlusion and edge gradient densities between the upper half (eyes) and lower half (mouth/nose) of the face.
- Prompts students with "Remove Mask" and locks attendance logging if a mask is detected.

### 5. QR + Face Hybrid Mode
- Reads student-issued QR code IDs using OpenCV's `QRCodeDetector`.
- Cross-references the decrypted Roll Number with real-time face matching on the same camera frame for secure multi-factor authentication.

### 6. AI Analytics Dashboard
- Responsive dark-theme glassmorphic interface built using HTML, JS, and custom Vanilla CSS.
- Real-time key metrics tracking: Registered Count, Logged Today, Attendance Percentage, and Security Incident Alerts.
- Visual charts using **Chart.js**:
  - Line graph showing attendance trends over the last 7 days.
  - Doughnut chart detailing student department representations.
  - Bar graph plotting verification methods used (Face vs. QR vs. Hybrid).
- **Defaulters Identification**: Automatically highlights students with attendance under 75% and provides a quick trigger to send warnings.
- Reports export to **CSV** and **Excel** sheets.

### 7. Email Notifications
- Sends confirmation email logs when attendance is marked.
- Sends warning alerts to attendance defaulters.
- Logs emails locally to `attendance/email_logs.txt` if SMTP parameters are not set up.

---

## 🛠️ Recommended Tech Stack

- **Backend**: Python, Flask, SQLite3
- **Computer Vision**: OpenCV (with YuNet/SFace DNN support), Face Recognition (dlib)
- **Data Analytics**: Pandas, NumPy, OpenPyXL, Matplotlib
- **Frontend**: HTML5, Vanilla CSS3 (Glassmorphism design system), JS (Chart.js, DOM, Fetch API)

---

## 📂 Project Structure

```text
Face-Recognition-Attendance-System/
│
├── dataset/                     # Folder storing captured student face images
│   └── [roll_number]/           # Images per student (e.g. 1.jpg, 2.jpg)
│
├── trained_model/               # Precomputed models and encodings
│   └── encodings.pickle         # Pickled database of student face encodings
│
├── attendance/                  # Saved exports
│   ├── attendance.csv           # Master CSV file of marked attendance
│   └── email_logs.txt           # Logs of outgoing emails
│
├── static/                      # Web static assets
│   ├── css/
│   │   └── style.css            # Custom CSS styling (Premium Dark Glassmorphic Theme)
│   ├── js/
│   │   └── app.js               # Frontend JavaScript logic (charts, scanning hooks)
│   ├── qr_codes/                # Generated student QR codes for backup
│   └── unknown_faces/           # Captured images of unknown/spoof detections
│
├── templates/                   # HTML Templates (Flask)
│   ├── base.html                # Base layout template with common navigation
│   ├── dashboard.html           # Main analytics, student list, logs, charts
│   ├── register.html            # Registration form and face capture panel
│   └── scanner.html             # High-tech HUD scanning interface for webcam
│
├── app.py                       # Core Flask application and Web Server
├── database.py                  # SQLite database management helper
├── recognition_engine.py        # OpenCV, face_recognition, mask, spoof, QR processes
├── requirements.txt             # Project library dependencies
└── README.md                    # Setup and usage guide
```

---

## 🚀 Installation & Setup

1. **Clone the project** or copy it to your local directory.

2. **Open a terminal** in the project folder `Face-Recognition-Attendance-System`.

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
   *Note: If `face-recognition`/`dlib` fails to install due to missing C++ compilers on Windows, the application will automatically initialize the precompiled OpenCV DNN YuNet/SFace pipeline instead. No extra steps are required.*

4. **Run the application**:
   ```bash
   python app.py
   ```

5. **Open your browser** and navigate to:
   ```text
   http://127.0.0.1:5000
   ```

---

## 💡 How to Use the System

1. **Register a Student**:
   - Go to the **Register Student** page in the sidebar.
   - Enter Name, ID (Roll Number), Department, and Email.
   - Click "Next: Capture Facial Data". The system will trigger the webcam, detect your face, and capture 15 biometric frames automatically.
   - Download the generated **Backup QR Card** for hybrid mode testing.

2. **Webcam Attendance Scanner**:
   - Go to the **Webcam Scanner** page.
   - Stand in front of the camera. The system will detect your face, run liveness checks (liveness value > 75), ensure you aren't wearing a mask, and verify your face.
   - Once verified, attendance is logged automatically.
   - Test **Anti-Spoofing** by holding up a mobile screen photo of yourself to the camera. It will flash red and flag `SPOOF DETECTED`.
   - Test **Mask Detection** by wearing a face mask. The camera will flash yellow and display `Remove Mask`.
   - Test **QR Hybrid** by showing your downloaded QR card to the camera.

3. **Dashboard & Exports**:
   - Return to the **Dashboard** to see live stats update.
   - View attendance logs, check weekly rate charts, and view department splits.
   - Find any student with <75% attendance in the **Defaulters** table and click the `Warn` button.
   - Click `Export Excel` or `Export CSV` in the top right to download attendance reports.

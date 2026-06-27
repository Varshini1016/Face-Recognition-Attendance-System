import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'attendance.db')

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database and creates the necessary tables if they don't exist."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Students table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS students (
            roll_number TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            email TEXT,
            qr_code_path TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Attendance table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_number TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            status TEXT NOT NULL,
            verification_method TEXT NOT NULL,
            FOREIGN KEY (roll_number) REFERENCES students (roll_number)
        )
    ''')
    
    # Security logs table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS security_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            event_type TEXT NOT NULL,
            snapshot_path TEXT
        )
    ''')
    
    conn.commit()
    conn.close()
    print("Database initialized successfully.")

def add_student(roll_number, name, department, email, qr_code_path=None):
    """Registers a new student in the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO students (roll_number, name, department, email, qr_code_path) VALUES (?, ?, ?, ?, ?)",
            (roll_number, name, department, email, qr_code_path)
        )
        conn.commit()
        return True
    except sqlite3.Error as e:
        print(f"Database error: {e}")
        return False
    finally:
        conn.close()

def get_student(roll_number):
    """Retrieves student details by roll number."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM students WHERE roll_number = ?", (roll_number,))
    student = cursor.fetchone()
    conn.close()
    return student

def get_all_students():
    """Retrieves all registered students."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM students ORDER BY name ASC")
    students = cursor.fetchall()
    conn.close()
    return [dict(row) for row in students]

def mark_attendance(roll_number, status="Present", verification_method="Face"):
    """Marks student attendance for the current date if they haven't already been marked."""
    today = datetime.now().strftime('%Y-%m-%d')
    now_time = datetime.now().strftime('%I:%M %p') # Format as 09:05 AM
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if already marked today
    cursor.execute(
        "SELECT * FROM attendance WHERE roll_number = ? AND date = ?",
        (roll_number, today)
    )
    already_marked = cursor.fetchone()
    
    if already_marked:
        conn.close()
        return False, "Already marked"
    
    try:
        cursor.execute(
            "INSERT INTO attendance (roll_number, date, time, status, verification_method) VALUES (?, ?, ?, ?, ?)",
            (roll_number, today, now_time, status, verification_method)
        )
        conn.commit()
        # Fetch student email for notifications
        cursor.execute("SELECT name, email FROM students WHERE roll_number = ?", (roll_number,))
        student = cursor.fetchone()
        student_name = student['name'] if student else "Student"
        student_email = student['email'] if student else None
        return True, {
            "name": student_name,
            "roll_number": roll_number,
            "date": today,
            "time": now_time,
            "status": status,
            "email": student_email
        }
    except sqlite3.Error as e:
        print(f"Error marking attendance: {e}")
        return False, str(e)
    finally:
        conn.close()

def get_attendance_logs(date_str=None):
    """Gets attendance logs, optionally filtered by date."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT a.id, s.name, s.roll_number, s.department, a.date, a.time, a.status, a.verification_method
        FROM attendance a
        JOIN students s ON a.roll_number = s.roll_number
    """
    params = []
    if date_str:
        query += " WHERE a.date = ?"
        params.append(date_str)
    
    query += " ORDER BY a.date DESC, a.time DESC"
    
    cursor.execute(query, params)
    logs = cursor.fetchall()
    conn.close()
    return [dict(row) for row in logs]

def get_defaulters(threshold_pct=75.0):
    """Finds students with attendance rate below threshold percentage."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Fetch total attendance sessions (days where at least one person marked attendance)
    cursor.execute("SELECT COUNT(DISTINCT date) FROM attendance")
    total_days = cursor.fetchone()[0]
    
    if total_days == 0:
        conn.close()
        return []
    
    query = """
        SELECT s.roll_number, s.name, s.department, s.email,
               COUNT(a.id) as attended_days,
               (COUNT(a.id) * 100.0 / ?) as attendance_percentage
        FROM students s
        LEFT JOIN attendance a ON s.roll_number = a.roll_number
        GROUP BY s.roll_number
        HAVING attendance_percentage < ?
    """
    cursor.execute(query, (total_days, threshold_pct))
    defaulters = cursor.fetchall()
    conn.close()
    return [dict(row) for row in defaulters]

def log_security_event(event_type, snapshot_path=None):
    """Logs a security/anomaly event like unknown face, spoof attempt, or mask violation."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO security_logs (event_type, snapshot_path) VALUES (?, ?)",
            (event_type, snapshot_path)
        )
        conn.commit()
        return True
    except sqlite3.Error as e:
        print(f"Error logging security event: {e}")
        return False
    finally:
        conn.close()

def get_security_logs():
    """Retrieves security logs."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM security_logs ORDER BY timestamp DESC LIMIT 100")
    logs = cursor.fetchall()
    conn.close()
    return [dict(row) for row in logs]

def get_dashboard_stats():
    """Computes stats for the main dashboard."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Total students
    cursor.execute("SELECT COUNT(*) FROM students")
    total_students = cursor.fetchone()[0]
    
    # Today's attendance count
    today = datetime.now().strftime('%Y-%m-%d')
    cursor.execute("SELECT COUNT(*) FROM attendance WHERE date = ?", (today,))
    today_attendance = cursor.fetchone()[0]
    
    # Today's attendance percentage
    attendance_rate = 0.0
    if total_students > 0:
        attendance_rate = round((today_attendance / total_students) * 100, 1)
        
    # Department breakdown of total students
    cursor.execute("SELECT department, COUNT(*) FROM students GROUP BY department")
    dept_distribution = dict(cursor.fetchall())
    
    # Security alerts count
    cursor.execute("SELECT COUNT(*) FROM security_logs")
    total_alerts = cursor.fetchone()[0]
    
    conn.close()
    
    return {
        "total_students": total_students,
        "today_attendance": today_attendance,
        "attendance_rate": attendance_rate,
        "dept_distribution": dept_distribution,
        "total_alerts": total_alerts
    }

if __name__ == '__main__':
    init_db()

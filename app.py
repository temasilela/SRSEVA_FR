import base64
import json
import os
import re
import smtplib
import sqlite3  # RESTORED: needed for database connections
import threading  # RESTORED: needed for scheduler thread
import time
from dotenv import load_dotenv  # .env support (moved below standard imports)
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps

import cv2
import numpy as np

# Make face_recognition optional for deployment on limited platforms
try:
    import face_recognition
    FACE_RECOGNITION_AVAILABLE = True
except ImportError:
    FACE_RECOGNITION_AVAILABLE = False
    print("WARNING: face_recognition not available. Face recognition features will be disabled.")

from flask import Flask, render_template, request, jsonify, g, session, Response, url_for, redirect, flash
from werkzeug.security import generate_password_hash, check_password_hash

from analytics import get_analytics_data

# Load environment variables early
load_dotenv()  # Load .env before accessing SECRET_KEY or other env-based config

DATABASE_PATH = os.path.join(os.path.dirname(__file__), 'database.sqlite3')
SECRET_KEY = os.environ.get('FLASK_SECRET_KEY', 'dev_secret_change_me')

# Email configuration
EMAIL_REGEX = re.compile(r"[^@]+@[^@]+\.[^@]+")


def send_email(to_address, subject, body, html=None):
    """
    Send email using SMTP.
    Requires environment variables:
    - SMTP_SERVER: SMTP server address
    - SMTP_PORT: SMTP port (default 587)
    - SMTP_USERNAME: SMTP username
    - SMTP_PASSWORD: SMTP password
    - FROM_EMAIL: Sender email (defaults to SMTP_USERNAME)
    """
    print(f"[EMAIL DEBUG] Attempting to send email to: {to_address}", flush=True)
    print(f"[EMAIL DEBUG] Subject: {subject}", flush=True)
    
    smtp_server = os.environ.get("SMTP_SERVER")
    smtp_port = int(os.environ.get("SMTP_PORT", 465))  # Changed default to 465 for SMTP_SSL
    smtp_user = os.environ.get("SMTP_USERNAME")
    smtp_pass = os.environ.get("SMTP_PASSWORD")
    from_addr = os.environ.get("FROM_EMAIL", smtp_user)

    print(f"[EMAIL DEBUG] SMTP Server: {smtp_server}", flush=True)
    print(f"[EMAIL DEBUG] SMTP Port: {smtp_port}", flush=True)
    print(f"[EMAIL DEBUG] SMTP User: {smtp_user}", flush=True)
    print(f"[EMAIL DEBUG] From Address: {from_addr}", flush=True)

    if not smtp_server or not smtp_user or not smtp_pass:
        error_msg = "SMTP not configured. Please set environment variables: SMTP_SERVER, SMTP_USERNAME, SMTP_PASSWORD"
        print(f"[EMAIL ERROR] {error_msg}", flush=True)
        raise Exception(error_msg)

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_address
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")

    try:
        print(f"[EMAIL DEBUG] Connecting to SMTP server...", flush=True)
        # Use SMTP_SSL for port 465, SMTP with STARTTLS for port 587
        if smtp_port == 465:
            print(f"[EMAIL DEBUG] Using SMTP_SSL (port 465)...", flush=True)
            with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=10) as s:
                print(f"[EMAIL DEBUG] Logging in...", flush=True)
                s.login(smtp_user, smtp_pass)
                print(f"[EMAIL DEBUG] Sending message...", flush=True)
                s.send_message(msg)
        else:
            print(f"[EMAIL DEBUG] Using SMTP with STARTTLS (port {smtp_port})...", flush=True)
            with smtplib.SMTP(smtp_server, smtp_port, timeout=10) as s:
                print(f"[EMAIL DEBUG] Starting TLS...", flush=True)
                s.starttls()
                print(f"[EMAIL DEBUG] Logging in...", flush=True)
                s.login(smtp_user, smtp_pass)
                print(f"[EMAIL DEBUG] Sending message...", flush=True)
                s.send_message(msg)
        print(f"[EMAIL SUCCESS] Email sent successfully to {to_address}", flush=True)
        return True
    except Exception as e:
        print(f"[EMAIL ERROR] Email send failed to {to_address}: {e}", flush=True)
        import traceback
        traceback.print_exc()
        raise



def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = SECRET_KEY
    app.config['DATABASE'] = DATABASE_PATH
    
    # Session configuration for HTTPS
    app.config['SESSION_COOKIE_SECURE'] = False  # Set to False to work with both HTTP and HTTPS during development
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    
    # Add hasattr to Jinja environment
    app.jinja_env.globals['hasattr'] = hasattr

    # Ensure data directory exists
    os.makedirs(os.path.dirname(DATABASE_PATH) or '.', exist_ok=True)

    register_db_commands(app)
    init_db(app)
    register_routes(app)
    return app


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            DATABASE_PATH,
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def register_db_commands(app: Flask) -> None:
    @app.teardown_appcontext
    def _close_db(exception):  # noqa: ARG001
        close_db()


def cleanup_duplicate_students(db):
    """Remove duplicate student records keeping only the most recent one for each student ID"""
    try:
        # Find all duplicate student IDs
        duplicates = db.execute("""
            SELECT student_id, COUNT(*) as count
            FROM students
            GROUP BY student_id
            HAVING count > 1
        """).fetchall()
        
        for dup in duplicates:
            student_id = dup['student_id']
            # Keep only the most recent record for each student ID
            db.execute("""
                DELETE FROM students 
                WHERE student_id = ? 
                AND id NOT IN (
                    SELECT id FROM students 
                    WHERE student_id = ? 
                    ORDER BY registered_on DESC, id DESC 
                    LIMIT 1
                )
            """, (student_id, student_id))
        
        if duplicates:
            db.commit()
            print(f"Cleaned up {len(duplicates)} duplicate student records")
    except sqlite3.Error as e:
        print(f"Error cleaning up duplicates: {e}")

def init_db(app: Flask) -> None:
    with app.app_context():
        db = get_db()
        
        # Users table for authentication
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CHECK(role IN ('admin', 'student'))
            );
            """
        )
        
        # Create default admin user if it doesn't exist
        existing_admin = db.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
        if not existing_admin:
            default_password = generate_password_hash('admin123')
            db.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
                ('admin', default_password)
            )
            print("Default admin user created: username='admin', password='admin123'")
        
        # Exam Sessions table
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS classes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                class_name TEXT NOT NULL,  -- Exam Session name
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                date TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(class_name, date, start_time)
            );
            """
        )
        
        # Recreate students table with stricter constraints
        db.execute("DROP TABLE IF EXISTS students_temp")
        
        # Create new table with strict constraints including email
        db.execute("""
            CREATE TABLE students_temp (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                name TEXT NOT NULL,
                email TEXT,
                class_name TEXT NOT NULL DEFAULT 'Default',
                time_slot TEXT NOT NULL DEFAULT 'N/A',
                predicate_mark INTEGER,
                encoding TEXT NOT NULL,
                registered_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                name_normalized TEXT GENERATED ALWAYS AS (
                    LOWER(TRIM(REPLACE(REPLACE(name, ' ', ''), '.', '')))
                ) STORED,
                UNIQUE(student_id, class_name)
            )
        """)
        
        # Transfer existing data
        try:
            db.execute("""
                INSERT INTO students_temp (
                    student_id, name, email, class_name, time_slot, 
                    predicate_mark, encoding, registered_on
                )
                SELECT DISTINCT 
                    student_id, name, 
                    COALESCE(email, NULL),
                    COALESCE(class_name, 'Default'), 
                    COALESCE(time_slot, 'N/A'),
                    COALESCE(predicate_mark, NULL),
                    encoding,
                    COALESCE(registered_on, CURRENT_TIMESTAMP)
                FROM students
                GROUP BY student_id  -- Keep only one record per student_id
                ORDER BY registered_on DESC  -- Keep the most recent
            """)
            db.execute("DROP TABLE students")
            db.execute("ALTER TABLE students_temp RENAME TO students")
            
            # Create index for better performance
            db.execute("CREATE INDEX IF NOT EXISTS idx_student_id ON students(student_id)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_class_name ON students(class_name)")
            
            db.commit()
        except sqlite3.Error as e:
            print(f"Error migrating students data: {e}")
            db.execute("DROP TABLE IF EXISTS students_temp")
            
            # Fallback to simple table creation if migration fails
            db.execute("""
                CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    email TEXT,
                    class_name TEXT NOT NULL DEFAULT 'Default',
                    time_slot TEXT NOT NULL DEFAULT 'N/A',
                    predicate_mark INTEGER,
                    encoding TEXT NOT NULL,
                    registered_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    name_normalized TEXT GENERATED ALWAYS AS (
                        LOWER(TRIM(REPLACE(REPLACE(name, ' ', ''), '.', '')))
                    ) STORED,
                    UNIQUE(student_id),
                    UNIQUE(name_normalized, class_name)
                )
            """)
            db.commit()
        
        
        # Migrate students table: add new columns if they don't exist
        try:
            db.execute("ALTER TABLE students ADD COLUMN class_name TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            db.execute("ALTER TABLE students ADD COLUMN time_slot TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            db.execute("ALTER TABLE students ADD COLUMN predicate_mark INTEGER")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            db.execute("ALTER TABLE students ADD COLUMN registered_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            db.commit()  # Commit after adding column
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        # Ensure registered_on is set for existing records
        try:
            db.execute("""
                UPDATE students 
                SET registered_on = datetime('now')
                WHERE registered_on IS NULL
            """)
        except sqlite3.OperationalError:
            pass  # Column might not exist yet
        
        # Update existing students without class_name to have a default
        db.execute("UPDATE students SET class_name = 'Default' WHERE class_name IS NULL")
        db.execute("UPDATE students SET time_slot = 'N/A' WHERE time_slot IS NULL")
        
        # Attendance table - create with comprehensive schema
        db.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                class_name TEXT NOT NULL,
                check_in TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                check_out TIMESTAMP,
                duration INTEGER,  -- Duration in minutes
                status TEXT NOT NULL DEFAULT 'not-checked-in',
                date TEXT NOT NULL DEFAULT (date('now')),
                FOREIGN KEY (student_id) REFERENCES students(student_id),
                UNIQUE(student_id, class_name, date)
            )
        """)
        
        # Migrate attendance table: add new columns if they don't exist
        try:
            db.execute("ALTER TABLE attendance ADD COLUMN class_name TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            db.execute("ALTER TABLE attendance ADD COLUMN date TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            db.execute("ALTER TABLE attendance ADD COLUMN time_in TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            db.execute("ALTER TABLE attendance ADD COLUMN time_out TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            db.execute("ALTER TABLE attendance ADD COLUMN status TEXT DEFAULT 'Not Checked In'")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            db.execute("ALTER TABLE attendance ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            db.commit()  # Commit after adding column
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        # Ensure created_at is set for existing records
        try:
            db.execute("""
                UPDATE attendance 
                SET created_at = datetime('now')
                WHERE created_at IS NULL
            """)
        except sqlite3.OperationalError:
            pass  # Column might not exist yet
        
        # Migrate old attendance data: convert timestamp to date/time_in (only if timestamp column exists)
        try:
            db.execute("""
                UPDATE attendance 
                SET date = DATE(timestamp),
                    time_in = TIME(timestamp),
                    status = 'Checked In'
                WHERE date IS NULL AND timestamp IS NOT NULL
            """)
        except sqlite3.OperationalError:
            pass  # timestamp column doesn't exist (fresh database)
        
        # Update attendance records without class_name (only if needed)
        try:
            db.execute("""
                UPDATE attendance 
                SET class_name = (
                    SELECT class_name FROM students 
                    WHERE students.student_id = attendance.student_id 
                    LIMIT 1
                )
                WHERE class_name IS NULL
            """)
        except sqlite3.OperationalError:
            pass  # May fail on fresh database
        
        # Create indexes for performance (with IF NOT EXISTS check)
        try:
            db.execute("CREATE INDEX IF NOT EXISTS idx_students_class ON students(class_name)")
        except sqlite3.OperationalError:
            pass
        
        try:
            db.execute("CREATE INDEX IF NOT EXISTS idx_attendance_class_date ON attendance(class_name, date)")
        except sqlite3.OperationalError:
            pass
        
        try:
            db.execute("CREATE INDEX IF NOT EXISTS idx_attendance_student ON attendance(student_id)")
        except sqlite3.OperationalError:
            pass
        
        # Exam Scores table - Track student performance
        db.execute("""
            CREATE TABLE IF NOT EXISTS exam_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                class_name TEXT NOT NULL,
                date TEXT NOT NULL,
                score REAL CHECK(score >= 0 AND score <= 100),
                total_marks REAL DEFAULT 100,
                grade TEXT CHECK(grade IN ('A', 'B', 'C', 'D', 'F', 'N/A')),
                duration_minutes INTEGER,  -- Exam duration in minutes
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES students(student_id),
                UNIQUE(student_id, class_name, date)
            )
        """)
        
        # Absence Appeals table - Handle non-detection cases
        db.execute("""
            CREATE TABLE IF NOT EXISTS absence_appeals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                class_name TEXT NOT NULL,
                date TEXT NOT NULL,
                reason TEXT NOT NULL,
                supporting_document BLOB,
                document_filename TEXT,
                status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'rejected')),
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                reviewed_by TEXT,
                reviewed_at TIMESTAMP,
                review_notes TEXT,
                FOREIGN KEY (student_id) REFERENCES students(student_id),
                FOREIGN KEY (reviewed_by) REFERENCES users(username)
            )
        """)
        
        # Create indexes for performance
        try:
            db.execute("CREATE INDEX IF NOT EXISTS idx_exam_scores_student ON exam_scores(student_id)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_exam_scores_class ON exam_scores(class_name, date)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_appeals_status ON absence_appeals(status)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_appeals_student ON absence_appeals(student_id)")
        except sqlite3.OperationalError:
            pass
        
        db.commit()


def login_required(f):
    """Decorator to require login"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            # Check if this is an API request
            if request.path.startswith('/api/'):
                return jsonify({'ok': False, 'error': 'Authentication required'}), 401
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    """Decorator to require admin role"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        with open('debug.log', 'a') as log:
            log.write(f"[AUTH CHECK] Path: {request.path}, User: {'user_id' in session}, Role: {session.get('role', 'none')}\n")
        print(f"[AUTH CHECK] Path: {request.path}, User in session: {'user_id' in session}, Role: {session.get('role', 'none')}", flush=True)
        if 'user_id' not in session:
            # Check if this is an API request
            if request.path.startswith('/api/'):
                with open('debug.log', 'a') as log:
                    log.write("[AUTH ERROR] Not authenticated - returning 401\n")
                print("[AUTH ERROR] Not authenticated - returning 401", flush=True)
                return jsonify({'ok': False, 'error': 'Authentication required'}), 401
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            # Check if this is an API request
            if request.path.startswith('/api/'):
                with open('debug.log', 'a') as log:
                    log.write("[AUTH ERROR] Not admin - returning 403\n")
                print("[AUTH ERROR] Not admin - returning 403", flush=True)
                return jsonify({'ok': False, 'error': 'Admin access required'}), 403
            flash('Admin access required', 'danger')
            return redirect(url_for('index'))
        with open('debug.log', 'a') as log:
            log.write("[AUTH CHECK] Passed\n")
        print("[AUTH CHECK] Passed - proceeding to endpoint", flush=True)
        return f(*args, **kwargs)
    return decorated_function
    return decorated_function


def auto_checkout_ended_sessions(app):
    """
    Automatically check out students from sessions that have ended.
    This runs periodically to find sessions past their end time and checks out
    students who are still checked in.
    """
    with app.app_context():
        try:
            db = get_db()
            current_date = datetime.now().strftime('%Y-%m-%d')
            current_time = datetime.now().strftime('%H:%M')
            
            # Find sessions that have ended (end_time < current_time on today's date)
            ended_sessions = db.execute("""
                SELECT class_name, date, end_time
                FROM classes
                WHERE date = ? AND end_time < ?
            """, (current_date, current_time)).fetchall()
            
            checkout_count = 0
            for session_row in ended_sessions:
                class_name = session_row['class_name']
                session_date = session_row['date']
                end_time = session_row['end_time']
                
                # Find students who are checked in but not checked out
                students_to_checkout = db.execute("""
                    SELECT student_id, time_in
                    FROM attendance
                    WHERE class_name = ?
                    AND date = ?
                    AND time_in IS NOT NULL
                    AND (time_out IS NULL OR time_out = '')
                """, (class_name, session_date)).fetchall()
                
                # Check out each student
                for student in students_to_checkout:
                    db.execute("""
                        UPDATE attendance
                        SET time_out = ?, status = 'Checked Out'
                        WHERE student_id = ? AND class_name = ? AND date = ?
                    """, (end_time, student['student_id'], class_name, session_date))
                    checkout_count += 1
                
                if len(students_to_checkout) > 0:
                    print(f"[AUTO-CHECKOUT] Checked out {len(students_to_checkout)} students from {class_name} at {end_time}")
            
            if checkout_count > 0:
                db.commit()
                print(f"[AUTO-CHECKOUT] Total: {checkout_count} students auto-checked out")
        
        except Exception as e:
            print(f"[AUTO-CHECKOUT ERROR] {e}")


def start_auto_checkout_scheduler(app):
    """
    Start a background thread that periodically checks for ended sessions
    and auto-checks out students.
    """
    def scheduler():
        while True:
            try:
                auto_checkout_ended_sessions(app)
                notify_undetected_students(app)
            except Exception as e:
                print(f"[SCHEDULER ERROR] {e}")
            # Check every 60 seconds
            time.sleep(60)
    
    thread = threading.Thread(target=scheduler, daemon=True)
    thread.start()
    print("[SCHEDULER] Auto-checkout scheduler started (checking every 60 seconds)")


def notify_undetected_students(app):
    """
    Find students who were registered for an ended session but never checked in.
    Send them an email notification about missed attendance.
    """
    with app.app_context():
        try:
            db = get_db()
            current_date = datetime.now().strftime('%Y-%m-%d')
            current_time = datetime.now().strftime('%H:%M:%S')
            
            # Find sessions that ended today
            ended_sessions = db.execute("""
                SELECT class_name, date, end_time, start_time
                FROM classes
                WHERE date = ? AND end_time < ? AND end_time >= ?
            """, (current_date, current_time, (datetime.now() - timedelta(hours=2)).strftime('%H:%M:%S'))).fetchall()
            
            for session in ended_sessions:
                class_name = session['class_name']
                session_date = session['date']
                
                # Find registered students who didn't check in
                undetected = db.execute("""
                    SELECT s.student_id, s.name, s.email
                    FROM students s
                    WHERE s.class_name = ?
                    AND NOT EXISTS (
                        SELECT 1 FROM attendance a
                        WHERE a.student_id = s.student_id
                        AND a.class_name = s.class_name
                        AND a.date = ?
                        AND a.time_in IS NOT NULL
                    )
                    AND s.email IS NOT NULL
                """, (class_name, session_date)).fetchall()
                
                for student in undetected:
                    # Check if we've already notified this student
                    already_notified = db.execute("""
                        SELECT id FROM absence_appeals
                        WHERE student_id = ? AND class_name = ? AND date = ?
                    """, (student['student_id'], class_name, session_date)).fetchone()
                    
                    if already_notified:
                        continue  # Already has an appeal or was notified
                    
                    # Send notification email
                    subject = f"Missed Attendance - {class_name}"
                    body = f"""Hello {student['name']},

Our records show that you were registered for {class_name} on {session_date} but your attendance was not detected during the exam session.

If you were present but not detected by the face recognition system, or if you were absent for a valid reason, please submit an appeal:

Appeal Link: https://localhost:5000/submit-appeal

You will need to:
1. Explain the reason for non-detection or absence
2. Upload supporting documents (if applicable)
3. Submit the appeal for admin review

If approved, you may be eligible for a supplementary exam opportunity.

Best regards,
Exam Administration Office
"""
                    
                    try:
                        send_email(student['email'], subject, body)
                        print(f"[NON-DETECTION] Notified {student['name']} ({student['student_id']}) about missed attendance in {class_name}")
                    except Exception as e:
                        print(f"[NON-DETECTION] Failed to notify {student['name']}: {e}")
        
        except Exception as e:
            print(f"[NON-DETECTION ERROR] {e}")


def register_routes(app: Flask) -> None:
    @app.route('/public-dashboard')
    def public_dashboard():
        """Public dashboard showing attendance statistics"""
        db = get_db()
        date_filter = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
        
        # Get statistics for all classes
        class_stats = db.execute("""
            WITH class_attendance AS (
                SELECT 
                    c.class_name,
                    COUNT(DISTINCT s.student_id) as total_students,
                    COUNT(DISTINCT CASE WHEN a.status = 'Present' THEN a.student_id END) as present_students
                FROM classes c
                LEFT JOIN students s ON s.class_name = c.class_name
                LEFT JOIN attendance a ON a.student_id = s.student_id 
                    AND a.class_name = c.class_name 
                    AND a.date = ?
                WHERE c.date = ?
                GROUP BY c.class_name
            )
            SELECT 
                class_name,
                total_students,
                present_students as present,
                (total_students - present_students) as absent
            FROM class_attendance
            ORDER BY class_name
        """, (date_filter, date_filter)).fetchall()

        return render_template('public_dashboard.html', 
                             class_stats=class_stats,
                             today=date_filter)

    @app.get('/api/public/student-attendance/<student_id>')
    def api_public_student_attendance(student_id):
        """Get attendance records for a specific student"""
        db = get_db()
        
        # Get student details
        student = db.execute("""
            SELECT student_id, name, class_name 
            FROM students 
            WHERE student_id = ?
        """, (student_id,)).fetchone()
        
        if not student:
            return jsonify({'ok': False, 'error': 'Student not found'})
        
        # Get attendance records
        attendance = db.execute("""
            SELECT date, time_in, time_out, status, class_name
            FROM attendance
            WHERE student_id = ?
            ORDER BY date DESC, time_in DESC
            LIMIT 30
        """, (student_id,)).fetchall()
        
        return jsonify({
            'ok': True,
            'student': dict(student),
            'attendance': [dict(row) for row in attendance]
        })

    @app.get('/api/public/student-registrations/<student_id>')
    def api_public_student_registrations(student_id):
        """Get all registered sessions for a specific student with predicate marks and dates"""
        db = get_db()
        
        # Get student name
        student = db.execute("""
            SELECT name 
            FROM students 
            WHERE student_id = ?
            LIMIT 1
        """, (student_id,)).fetchone()
        
        if not student:
            return jsonify({'ok': False, 'error': 'Student not found'})
        
        # Get all registered sessions with predicate marks and dates
        registrations = db.execute("""
            SELECT 
                s.class_name,
                s.predicate_mark,
                c.date,
                c.start_time,
                c.end_time
            FROM students s
            JOIN classes c ON s.class_name = c.class_name
            WHERE s.student_id = ?
            ORDER BY c.date, c.start_time
        """, (student_id,)).fetchall()
        
        return jsonify({
            'ok': True,
            'student_name': student['name'],
            'student_id': student_id,
            'registrations': [dict(row) for row in registrations]
        })

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        """Login page"""
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            
            if not username or not password:
                flash('Please enter both username and password', 'danger')
                return render_template('login.html')
            
            db = get_db()
            user = db.execute(
                "SELECT id, username, password_hash, role FROM users WHERE username = ?",
                (username,)
            ).fetchone()
            
            if user and check_password_hash(user['password_hash'], password):
                session['user_id'] = user['id']
                session['username'] = user['username']
                session['role'] = user['role']
                flash(f'Welcome, {user["username"]}!', 'success')
                return redirect(url_for('index'))
            else:
                flash('Invalid username or password', 'danger')
        
        return render_template('login.html')
    
    @app.route('/logout')
    def logout():
        """Logout and clear session"""
        session.clear()
        flash('You have been logged out', 'info')
        return redirect(url_for('login'))

    @app.post('/api/test-email')
    def api_test_email():
        """Send a test email to verify SMTP configuration.
        JSON body (all optional): {"to": "recipient@example.com", "subject": "...", "body": "..."}
        Falls back to SMTP_USERNAME as recipient if 'to' not provided.
        Returns current loaded config (excluding password) and status.
        """
        data = request.get_json(silent=True) or {}
        to_addr = data.get('to') or os.environ.get('SMTP_USERNAME')
        subject = data.get('subject') or 'Test Email'
        body = data.get('body') or 'This is a test email from the attendance system.'

        config_snapshot = {
            'SMTP_SERVER': os.environ.get('SMTP_SERVER'),
            'SMTP_PORT': os.environ.get('SMTP_PORT'),
            'SMTP_USERNAME': os.environ.get('SMTP_USERNAME'),
            'FROM_EMAIL': os.environ.get('FROM_EMAIL') or os.environ.get('SMTP_USERNAME'),
        }
        missing = [k for k in ['SMTP_SERVER', 'SMTP_USERNAME', 'SMTP_PASSWORD'] if not os.environ.get(k)]
        if missing:
            return jsonify({'ok': False, 'error': f'Missing SMTP config variables: {", ".join(missing)}', 'config': config_snapshot}), 503
        if not to_addr:
            return jsonify({'ok': False, 'error': 'No recipient email provided and SMTP_USERNAME not set.', 'config': config_snapshot}), 400
        try:
            send_email(to_addr, subject, body)
            return jsonify({'ok': True, 'message': f'Test email sent to {to_addr}', 'config': config_snapshot})
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e), 'config': config_snapshot}), 500
    
    @app.route('/')
    @login_required
    def index():
        """Dashboard with live webcam and recent attendance"""
        db = get_db()
        # Get recent attendance (last 10)
        # Check if created_at column exists, fallback to date/time_in
        try:
            recent_attendance = db.execute(
                """
                SELECT attendance.*, students.name
                FROM attendance
                LEFT JOIN students ON students.student_id = attendance.student_id
                ORDER BY attendance.created_at DESC, attendance.date DESC, attendance.time_in DESC
                LIMIT 10
                """
            ).fetchall()
        except sqlite3.OperationalError:
            # Fallback if created_at doesn't exist
            recent_attendance = db.execute(
                """
                SELECT attendance.*, students.name
                FROM attendance
                LEFT JOIN students ON students.student_id = attendance.student_id
                ORDER BY attendance.date DESC, attendance.time_in DESC
                LIMIT 10
                """
            ).fetchall()
        
        user_role = session.get('role', 'student')
        
        if user_role == 'admin':
            # Admin dashboard
            # Get today's stats
            today = datetime.now().date().isoformat()
            today_stats = db.execute(
                """
                SELECT 
                    COUNT(*) as total,
                    SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) as present,
                    SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END) as absent
                FROM attendance
                WHERE date = ?
                """,
                (today,)
            ).fetchone()
            
            # Get class statistics
            class_stats = db.execute(
                """
                SELECT 
                    students.class_name,
                    COUNT(DISTINCT students.id) as student_count,
                    COUNT(CASE WHEN attendance.status = 'Present' AND attendance.date = ? THEN 1 END) as present_today,
                    COUNT(CASE WHEN attendance.status = 'Absent' AND attendance.date = ? THEN 1 END) as absent_today
                FROM students
                LEFT JOIN attendance ON students.student_id = attendance.student_id AND attendance.date = ?
                GROUP BY students.class_name
                ORDER BY students.class_name
                """,
                (today, today, today)
            ).fetchall()
            
            return render_template('index.html', 
                                 recent_attendance=recent_attendance,
                                 today_stats=today_stats,
                                 class_stats=class_stats,
                                 user_role=user_role)
        else:
            # Student dashboard - show only their attendance
            student_id = session.get('student_id')  # Will be set from users table or username
            username = session.get('username', '')
            
            # Try to find student_id from username
            student = db.execute(
                "SELECT student_id FROM students WHERE student_id = ? OR name = ? LIMIT 1",
                (username, username)
            ).fetchone()
            
            if student:
                student_id = student['student_id']
                my_attendance = db.execute(
                    """
                    SELECT attendance.*, students.name, students.time_slot
                    FROM attendance
                    LEFT JOIN students ON students.student_id = attendance.student_id
                    WHERE attendance.student_id = ?
                    ORDER BY attendance.date DESC, attendance.time_in DESC
                    LIMIT 20
                    """,
                    (student_id,)
                ).fetchall()
                
                return render_template('my_attendance.html', 
                                     attendance=my_attendance,
                                     student_id=student_id,
                                     username=username)
            else:
                # Student not linked to a student record
                return render_template('my_attendance.html', 
                                     attendance=[],
                                     student_id=None,
                                     username=username)

    @app.route('/register')
    @admin_required
    def register_page():
        """Student registration page"""
        db = get_db()
        # Get classes from classes table with date and times
        classes = db.execute("SELECT class_name, date, start_time, end_time FROM classes ORDER BY class_name").fetchall()
        return render_template('register.html', classes=classes)

    @app.route('/attendance')
    @admin_required
    def attendance_page():
        """Attendance recording page - show all classes (active sessions will be auto-selected by JS)"""
        db = get_db()
        classes = db.execute("SELECT class_name, date, start_time, end_time FROM classes ORDER BY class_name").fetchall()
        return render_template('attendance.html', classes=classes)

    @app.route('/classes')
    @admin_required
    def classes_page():
        """Class management page"""
        db = get_db()
        classes_list = db.execute(
            "SELECT * FROM classes ORDER BY date DESC, start_time DESC"
        ).fetchall()
        return render_template('classes.html', classes=classes_list)

    @app.route('/students')
    @admin_required
    def students_page():
        """Student management page"""
        db = get_db()
        class_filter = request.args.get('class', '')
        
        # Get all student records
        query = "SELECT * FROM students WHERE 1=1"
        params = []
        
        if class_filter:
            query += " AND class_name = ?"
            params.append(class_filter)
        
        # Check if registered_on exists, use fallback if not
        try:
            # Test if column exists
            db.execute("SELECT registered_on FROM students LIMIT 1").fetchone()
            query += " ORDER BY student_id, registered_on DESC"
        except sqlite3.OperationalError:
            query += " ORDER BY student_id, class_name"
        
        all_records = db.execute(query, params).fetchall()
        
        # Group students by student_id to show all their sessions
        students_dict = {}
        for record in all_records:
            student_id = record['student_id']
            if student_id not in students_dict:
                students_dict[student_id] = {
                    'student_id': student_id,
                    'name': record['name'],
                    'email': record['email'],
                    'registered_on': record['registered_on'],
                    'sessions': []
                }
            # Add this session to the student's sessions list
            students_dict[student_id]['sessions'].append({
                'class_name': record['class_name'],
                'time_slot': record['time_slot'],
                'predicate_mark': record['predicate_mark']
            })
        
        # Convert dict to list for template
        students = list(students_dict.values())
        
        # Get distinct classes for filter
        classes = db.execute("SELECT DISTINCT class_name FROM students ORDER BY class_name").fetchall()
        
        return render_template('students.html', students=students, classes=classes, selected_class=class_filter)

    @app.route('/records')
    @admin_required
    def records_page():
        """Attendance records page"""
        db = get_db()
        class_filter = request.args.get('class', '')
        date_filter = request.args.get('date', '')
        
        query = """
            SELECT attendance.*, students.name, students.time_slot
            FROM attendance
            LEFT JOIN students ON students.student_id = attendance.student_id 
                AND students.class_name = attendance.class_name
            WHERE 1=1
        """
        params = []
        
        if class_filter:
            query += " AND attendance.class_name = ?"
            params.append(class_filter)
        
        if date_filter:
            query += " AND attendance.date = ?"
            params.append(date_filter)
        
        query += " ORDER BY attendance.date DESC, attendance.time_in DESC"
        
        rows = db.execute(query, params).fetchall()
        
        # Get distinct classes and dates for filters
        classes = db.execute("SELECT DISTINCT class_name FROM classes ORDER BY class_name").fetchall()
        dates = db.execute("SELECT DISTINCT date FROM attendance ORDER BY date DESC LIMIT 30").fetchall()
        
        return render_template('records.html', rows=rows, classes=classes, dates=dates,
                             selected_class=class_filter, selected_date=date_filter)

    @app.route('/stream')
    def stream_page():
        return render_template('stream.html')

    @app.route('/video_feed')
    def video_feed():
        def generate():
            # Try different camera indices
            cap = None
            for i in range(2):  # Try camera 0 and 1
                try:
                    cap = cv2.VideoCapture(i)
                    if cap.isOpened():
                        break
                except Exception:
                    cap = None
                    continue

            if cap is None or not cap.isOpened():
                # Create error message frame
                img = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(img, 'Camera not available', (30, 200), cv2.FONT_HERSHEY_SIMPLEX, 1, (0,0,255), 2)
                cv2.putText(img, 'Please check your camera connection', (30, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,0,255), 2)
                cv2.putText(img, 'and permissions', (30, 280), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,0,255), 2)
                ret, buffer = cv2.imencode('.jpg', img)
                frame = buffer.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
                return

            try:
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    # Optional: draw face boxes for MVP visibility
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    boxes = face_recognition.face_locations(rgb)
                    for top, right, bottom, left in boxes:
                        cv2.rectangle(frame, (left, top), (right, bottom), (0, 255, 0), 2)
                    ret, buffer = cv2.imencode('.jpg', frame)
                    if not ret:
                        continue
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
        return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')

    @app.route('/api/camera-status')
    def api_camera_status():
        """Return which camera indices are available on the server (useful for debugging)."""
        available = []
        details = []
        # Try a small range of indices
        for i in range(4):
            cap = None
            try:
                cap = cv2.VideoCapture(i)
                if cap is not None and cap.isOpened():
                    # Get camera details
                    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    fps = int(cap.get(cv2.CAP_PROP_FPS))
                    
                    # Try to read a frame to verify camera works
                    ret, frame = cap.read()
                    working = ret and frame is not None
                    
                    available.append(i)
                    details.append({
                        'index': i,
                        'width': width,
                        'height': height,
                        'fps': fps,
                        'working': working
                    })
                    cap.release()
            except Exception as e:
                details.append({
                    'index': i,
                    'error': str(e)
                })
                try:
                    if cap is not None:
                        cap.release()
                except Exception:
                    pass
        
        return jsonify({ 
            'ok': True, 
            'available': available,
            'details': details,
            'debug': {
                'os': os.name,
                'opencv_version': cv2.__version__
            }
        })

    @app.post('/api/validate-face')
    @admin_required
    def api_validate_face():
        """Validate that an image contains exactly one detectable face"""
        try:
            with open('debug.log', 'a') as log:
                log.write("[VALIDATE-FACE] 1. Function entered\n")
        except:
            pass
        
        try:
            with open('debug.log', 'a') as log:
                log.write("[VALIDATE-FACE] 2. About to get JSON\n")
            data = request.get_json(silent=True) or {}
            image_data_url = data.get('image', '')

            with open('debug.log', 'a') as log:
                log.write(f"[VALIDATE-FACE] 3. Got image data, length={len(image_data_url)}\n")

            if not image_data_url:
                with open('debug.log', 'a') as log:
                    log.write("[VALIDATE-FACE] ERROR: Missing image\n")
                return jsonify({ 'ok': False, 'error': 'Missing image' }), 400

            with open('debug.log', 'a') as log:
                log.write("[VALIDATE-FACE] 4. About to decode image\n")
            image_np = decode_image_from_data_url(image_data_url)
            
            with open('debug.log', 'a') as log:
                log.write(f"[VALIDATE-FACE] 5. Image decoded, result={'None' if image_np is None else 'OK'}\n")
            
            if image_np is None:
                with open('debug.log', 'a') as log:
                    log.write("[VALIDATE-FACE] ERROR: Invalid image data\n")
                return jsonify({ 'ok': False, 'error': 'Invalid image data' }), 400

            with open('debug.log', 'a') as log:
                log.write("[VALIDATE-FACE] 6. About to convert to RGB\n")
            rgb = cv2.cvtColor(image_np, cv2.COLOR_BGR2RGB)
            
            with open('debug.log', 'a') as log:
                log.write("[VALIDATE-FACE] 7. About to detect faces\n")
            boxes = face_recognition.face_locations(rgb)
            
            with open('debug.log', 'a') as log:
                log.write(f"[VALIDATE-FACE] 8. Detected {len(boxes)} faces\n")
            
            if not boxes:
                return jsonify({ 'ok': False, 'error': 'No face detected', 'faces_detected': 0 }), 400
            
            if len(boxes) > 1:
                return jsonify({ 'ok': False, 'error': 'Multiple faces detected', 'faces_detected': len(boxes) }), 400
            
            with open('debug.log', 'a') as log:
                log.write("[VALIDATE-FACE] 9. About to get encodings\n")
            encodings = face_recognition.face_encodings(rgb, boxes)
            
            with open('debug.log', 'a') as log:
                log.write(f"[VALIDATE-FACE] 10. Got {len(encodings)} encodings\n")
            
            if not encodings:
                return jsonify({ 'ok': False, 'error': 'Face detected but could not be encoded. Please try again.' }), 400
            
            with open('debug.log', 'a') as log:
                log.write("[VALIDATE-FACE] SUCCESS\n")
            return jsonify({ 'ok': True, 'faces_detected': 1 })
        except Exception as e:
            try:
                with open('debug.log', 'a') as log:
                    log.write(f"[VALIDATE-FACE EXCEPTION] {type(e).__name__}: {e}\n")
                    import traceback
                    log.write(traceback.format_exc())
            except:
                pass
            return jsonify({ 'ok': False, 'error': str(e) }), 500

    @app.post('/api/register')
    @admin_required
    def api_register():
        """Register a new student with multiple face images for multiple sessions"""
        import sys
        import traceback
        
        # ULTIMATE ERROR CATCHER - WRAP EVERYTHING
        try:
            print("\n" + "="*80, file=sys.stderr)
            print("[REGISTER] ENDPOINT HIT - Starting registration", file=sys.stderr)
            print("="*80 + "\n", file=sys.stderr)
            sys.stderr.flush()
            
            with open('register_log.txt', 'a') as log:
                log.write("\n" + "="*80 + "\n")
                log.write("[REGISTER] 1. Function entered\n")
                log.flush()
        except Exception as log_err:
            print(f"Logging error: {log_err}", file=sys.stderr)
            sys.stderr.flush()
            
        try:
            with open('debug.log', 'a') as log:
                log.write("[REGISTER] 2. About to get JSON\n")
            # Expected JSON: { name: str, student_id: str, email: str, sessions_with_marks: [{session, mark}], time_slot: str, images: [dataURL] }
            data = request.get_json(silent=True) or {}
            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 3. Got data keys: {list(data.keys())}\n")
            print(f"[REGISTER DEBUG] Received data keys: {list(data.keys())}", flush=True)
            
            with open('debug.log', 'a') as log:
                log.write("[REGISTER] 4. Extracting fields\n")
            name = data.get('name', '').strip()
            student_id = data.get('student_id', '').strip()
            email = data.get('email', '').strip()
            sessions_with_marks = data.get('sessions_with_marks', [])  # Array of {session, mark}
            time_slot = data.get('time_slot', '').strip()
            images = data.get('images', [])
            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 5. Extracted: name={len(name)}, id={len(student_id)}, sessions={len(sessions_with_marks)}, images={len(images)}\n")
            print(f"[REGISTER DEBUG] name={name}, student_id={student_id}, email={email}, sessions={len(sessions_with_marks)}, images={len(images)}", flush=True)

            with open('debug.log', 'a') as log:
                log.write("[REGISTER] 6. Checking legacy formats\n")
            # Support legacy formats
            if not sessions_with_marks:
                sessions = data.get('sessions', [])
                if sessions:
                    sessions_with_marks = [{'session': s, 'mark': None} for s in sessions]
                elif data.get('class_name'):
                    sessions_with_marks = [{'session': data.get('class_name').strip(), 'mark': None}]

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 7. About to validate required fields\n")
            if not all([name, student_id, sessions_with_marks]):
                error_msg = 'Missing required fields: name, student number, or sessions'
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER ERROR] {error_msg}\n")
                print(f"[REGISTER ERROR] {error_msg}", flush=True)
                return jsonify({ 'ok': False, 'error': error_msg }), 400

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 8. About to validate session list\n")
            if not isinstance(sessions_with_marks, list) or len(sessions_with_marks) == 0:
                error_msg = 'Please select at least one session'
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER ERROR] {error_msg}\n")
                print(f"[REGISTER ERROR] {error_msg}", flush=True)
                return jsonify({ 'ok': False, 'error': error_msg }), 400

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 9. About to validate predicate marks\n")
            # Validate predicate marks
            invalid_sessions = []
            try:
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 9a. sessions_with_marks type: {type(sessions_with_marks)}, content: {sessions_with_marks}\n")
                for idx, item in enumerate(sessions_with_marks):
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER] 9b. Checking item {idx}: {item}\n")
                    mark = item.get('mark')
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER] 9c. Mark for item {idx}: {mark}\n")
                    if mark is not None and mark < 40:
                        invalid_sessions.append(f"{item['session']} (mark: {mark})")
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 9d. Validation complete, invalid_sessions: {invalid_sessions}\n")
            except Exception as e:
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 9e. EXCEPTION during validation: {type(e).__name__}: {e}\n")
                raise
            
            if invalid_sessions:
                error_msg = f'You do not qualify for the following session(s) with marks below 40: {", ".join(invalid_sessions)}'
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER ERROR] {error_msg}\n")
                print(f"[REGISTER ERROR] {error_msg}", flush=True)
                return jsonify({ 
                    'ok': False, 
                    'error': error_msg
                }), 400

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 10. About to validate email: '{email}'\n")
            # Validate email format if provided
            if email:
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 10a. Email provided, checking regex\n")
                if not EMAIL_REGEX.match(email):
                    error_msg = 'Invalid student email format. Expected format: studentnumber@tut4life.ac.za'
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER ERROR] {error_msg}\n")
                    print(f"[REGISTER ERROR] {error_msg}", flush=True)
                    return jsonify({ 'ok': False, 'error': error_msg }), 400
                
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 10b. Regex passed, splitting email\n")
                # Additional validation: email must be 9 digits + @tut4life.ac.za, not starting with 0
                email_parts = email.split('@')
                if len(email_parts) == 2:
                    student_num = email_parts[0]
                    domain = email_parts[1]
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER] 10c. student_num='{student_num}', domain='{domain}'\n")
                    if domain != 'tut4life.ac.za' or not student_num.isdigit() or len(student_num) != 9 or student_num[0] == '0':
                        error_msg = 'Student email must be exactly 9 digits (not starting with 0) followed by @tut4life.ac.za'
                        with open('debug.log', 'a') as log:
                            log.write(f"[REGISTER ERROR] {error_msg} - domain={domain}, isdigit={student_num.isdigit()}, len={len(student_num)}, first={student_num[0] if student_num else 'N/A'}\n")
                        print(f"[REGISTER ERROR] {error_msg}", flush=True)
                        return jsonify({ 'ok': False, 'error': error_msg }), 400
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 10d. Email validation passed\n")

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 11. Checking image count: {len(images)}\n")
            if len(images) < 5:
                error_msg = 'Please provide at least 5 face images'
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER ERROR] {error_msg} - received {len(images)} images\n")
                print(f"[REGISTER ERROR] {error_msg} - received {len(images)} images", flush=True)
                return jsonify({ 'ok': False, 'error': error_msg }), 400

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 12. Images count OK, starting processing\n")
            print(f"Registration attempt: {name}, {student_id}, {email}, sessions: {sessions_with_marks}, {time_slot}", flush=True)
            print(f"Number of images received: {len(images)}", flush=True)

            # Process all images and collect their encodings
            all_encodings = []
            for idx, image_data_url in enumerate(images):
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 13. Processing image {idx+1}/{len(images)}\n")
                try:
                    image_np = decode_image_from_data_url(image_data_url)
                    if image_np is None:
                        print(f"Image {idx}: Failed to decode")
                        continue

                    rgb = cv2.cvtColor(image_np, cv2.COLOR_BGR2RGB)
                    boxes = face_recognition.face_locations(rgb)
                    if not boxes or len(boxes) != 1:
                        with open('debug.log', 'a') as log:
                            log.write(f"[REGISTER] 13a. Image {idx+1} - found {len(boxes) if boxes else 0} faces, skipping\n")
                        print(f"Image {idx}: Found {len(boxes) if boxes else 0} faces (need exactly 1)", flush=True)
                        continue

                    encodings = face_recognition.face_encodings(rgb, boxes)
                    if encodings:
                        all_encodings.append(encodings[0])
                        with open('debug.log', 'a') as log:
                            log.write(f"[REGISTER] 13b. Image {idx+1} - encoding extracted successfully\n")
                        print(f"Image {idx}: Successfully extracted face encoding", flush=True)
                except Exception as e:
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER] 13c. Image {idx+1} - EXCEPTION: {e}\n")
                    print(f"Image {idx}: Exception - {e}", flush=True)
                    continue

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 14. Finished processing images, got {len(all_encodings)} encodings\n")
            print(f"Total valid encodings: {len(all_encodings)} out of {len(images)}", flush=True)
            
            if len(all_encodings) < 3:  # Require at least 3 good quality images
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER ERROR] Not enough encodings: {len(all_encodings)}/3 required\n")
                return jsonify({ 'ok': False, 'error': f'Could not get enough good quality face images. Got {len(all_encodings)} out of {len(images)} images. Please ensure your face is clearly visible and try again.' }), 400

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 15. Calculating average encoding\n")
            # Calculate the centroid encoding (average of all encodings)
            try:
                average_encoding = np.mean(all_encodings, axis=0)
                
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 16. Finding best encoding\n")
                # Find the encoding closest to the average (this will be our reference encoding)
                distances = [face_recognition.face_distance([average_encoding], enc)[0] for enc in all_encodings]
                best_encoding = all_encodings[np.argmin(distances)]  # Use the encoding closest to the average

                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 17. Converting encoding to JSON\n")
                # Convert the best encoding to JSON for storage
                encoding_list = best_encoding.tolist()
                encoding_json = json.dumps(encoding_list)
            except Exception as encoding_error:
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER ERROR] Encoding processing failed: {type(encoding_error).__name__}: {encoding_error}\n")
                    import traceback
                    log.write(traceback.format_exc())
                return jsonify({ 'ok': False, 'error': f'Failed to process face encodings: {str(encoding_error)}' }), 500

            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 18. Getting database connection\n")
            db = get_db()
            
            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 19. Checking for duplicates\n")
                log.write(f"[REGISTER] 19a. name='{name}', type={type(name)}\n")
                log.flush()
            # Normalize student name to check for similar names
            try:
                normalized_name = name.lower().strip().replace(' ', '').replace('.', '')
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 19b. normalized_name='{normalized_name}'\n")
                    log.flush()
            except Exception as norm_err:
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] ERROR normalizing name: {norm_err}\n")
                    log.flush()
                return jsonify({'ok': False, 'error': f'Name processing error: {norm_err}'}), 500
            
            print("Starting duplicate checks...", flush=True)
            
            # Check for duplicate student ID (across all sessions)
            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] 20. Checking student_id duplicates: {student_id}\n")
                log.flush()
            
            try:
                existing = db.execute("SELECT student_id, name FROM students WHERE student_id = ?", (student_id,)).fetchone()
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 20a. Query executed, result: {existing}\n")
                    log.flush()
            except Exception as dup_err:
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] ERROR checking duplicates: {dup_err}\n")
                    import traceback
                    log.write(traceback.format_exc())
                    log.flush()
                return jsonify({'ok': False, 'error': f'Database error: {dup_err}'}), 500
                
            if existing:
                print(f"Duplicate student ID found: {student_id}", flush=True)
                return jsonify({ 'ok': False, 'error': f'Student number {student_id} already exists (registered as {existing["name"]}). Please use a different number.' }), 400
            
            print("Student ID check passed")
            
            # Check for duplicate email (only if email is provided)
            if email:
                existing_email = db.execute("SELECT student_id, name FROM students WHERE email = ?", (email,)).fetchone()
                if existing_email:
                    print(f"Duplicate email found: {email}")
                    return jsonify({ 'ok': False, 'error': f'Email {email} is already registered for student {existing_email["name"]} (ID: {existing_email["student_id"]}).' }), 400
            
            print("Email check passed")
            
            # Note: Name similarity check disabled (name_normalized column not in schema)
            print("Skipping name similarity check")
            
            # Note: Face duplicate check disabled - using student ID only for duplicate detection
            # Students may look similar, so we only check student number for uniqueness
            print("Skipping face duplicate check (using student ID for duplicate detection)")
            
            with open('debug.log', 'a') as log:
                log.write(f"[REGISTER] Face duplicate check skipped - using student ID only\n")
                log.flush()
            
            print("Duplicate checks completed (student ID verified)")
            
            # Register student for each selected session
            registered_sessions = []
            try:
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 21. Starting database insertion\n")
                    log.write(f"[REGISTER] 21a. sessions_with_marks={sessions_with_marks}\n")
                    log.flush()
                
                for item in sessions_with_marks:
                    session = item['session']
                    mark = item.get('mark')
                    
                    # Get time slot from classes table based on session name
                    session_info = db.execute(
                        "SELECT start_time, end_time FROM classes WHERE class_name = ?",
                        (session,)
                    ).fetchone()
                    
                    if session_info:
                        session_time_slot = f"{session_info['start_time']}-{session_info['end_time']}"
                    else:
                        session_time_slot = 'N/A'
                    
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER] 21b. Inserting: session={session}, mark={mark}, time_slot={session_time_slot}\n")
                        log.flush()
                    
                    db.execute(
                        """
                        INSERT INTO students (student_id, name, email, class_name, time_slot, predicate_mark, encoding)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (student_id, name, email, session, session_time_slot, mark, encoding_json)
                    )
                    
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER] 21c. Inserted successfully for {session}\n")
                        log.flush()
                    
                    registered_sessions.append(f"{session} (mark: {mark})" if mark else session)
                    print(f"Registered for session: {session} with predicate mark: {mark}")
                
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 22. Committing to database\n")
                    log.flush()
                    
                db.commit()
                
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER] 23. Commit successful\n")
                    log.flush()
                
                # Send confirmation email if email is provided
                if email:
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER] 24. Sending email to {email}\n")
                        log.flush()
                    
                    subject = "Exam Registration Confirmation"
                    # Build sessions list with time slots from classes table
                    sessions_details = []
                    for item in sessions_with_marks:
                        session_name = item['session']
                        mark = item.get('mark', 'N/A')
                        # Get time from classes table
                        session_info = db.execute(
                            "SELECT start_time, end_time FROM classes WHERE class_name = ?",
                            (session_name,)
                        ).fetchone()
                        time = f"{session_info['start_time']}-{session_info['end_time']}" if session_info else 'N/A'
                        sessions_details.append(f"  - {session_name} (Mark: {mark}, Time: {time})")
                    sessions_list = '\n'.join(sessions_details)
                    
                    body = f"""Hello {name},

You have been successfully registered for the following exam session(s):

{sessions_list}

Student Number: {student_id}

Please arrive on time for your exam(s). The facial recognition system will be used for check-in.

Best regards,
Exam Administration Office
"""
                    try:
                        send_email(email, subject, body)
                        with open('debug.log', 'a') as log:
                            log.write(f"[REGISTER] 25. SUCCESS - Returning response with email\n")
                            log.flush()
                        
                        return jsonify({ 'ok': True, 'message': f'✅ Student {name} registered successfully for {len(registered_sessions)} session(s)! Confirmation email sent to {email}.' })
                    except Exception as email_error:
                        with open('debug.log', 'a') as log:
                            log.write(f"[REGISTER] 25. Email failed: {email_error}\n")
                            log.flush()
                        
                        return jsonify({ 'ok': True, 'message': f'✅ Student {name} registered successfully for {len(registered_sessions)} session(s)! (Note: Email notification could not be sent - SMTP not configured)' })
                else:
                    with open('debug.log', 'a') as log:
                        log.write(f"[REGISTER] 25. SUCCESS - Returning response without email\n")
                        log.flush()
                    
                    return jsonify({ 'ok': True, 'message': f'✅ Student {name} registered successfully for {len(registered_sessions)} session(s)!' })
            except sqlite3.IntegrityError as e:
                error_msg = str(e).lower()
                if 'unique' in error_msg:
                    if 'student_id' in error_msg:
                        return jsonify({ 'ok': False, 'error': f'Student number {student_id} already exists. Please use a different number.' }), 400
                    elif 'name_normalized' in error_msg:
                        return jsonify({ 'ok': False, 'error': f'A student with a similar name already exists in one of the selected sessions.' }), 400
                return jsonify({ 'ok': False, 'error': 'Registration failed due to duplicate information.' }), 400
            except sqlite3.DatabaseError as e:
                print(f"Database error in registration: {e}")
                return jsonify({ 'ok': False, 'error': f'Database error: {str(e)}' }), 500
        except Exception as outer_e:
            try:
                with open('debug.log', 'a') as log:
                    log.write(f"[REGISTER EXCEPTION] {type(outer_e).__name__}: {outer_e}\n")
                    import traceback
                    log.write(traceback.format_exc() + "\n")
            except:
                pass
            print(f"OUTER Exception in api_register: {type(outer_e).__name__}: {outer_e}", flush=True)
            import traceback
            traceback.print_exc()
            return jsonify({ 'ok': False, 'error': f'An unexpected error occurred: {str(outer_e)}' }), 500

    @app.post('/api/recognize')
    @admin_required
    def api_recognize():
        data = request.get_json(silent=True) or {}
        image_data_url = data.get('image', '')
        class_name = data.get('class_name', '').strip()
        mode = data.get('mode', 'check_in')  # 'check_in' or 'check_out'

        if not image_data_url:
            return jsonify({ 'ok': False, 'error': 'Missing image' }), 400
        
        if not class_name:
            return jsonify({ 'ok': False, 'error': 'Missing class_name. Please select a class first.' }), 400
        
        # Check if the session is currently active (only for check-in)
        if mode == 'check_in':
            db = get_db()
            now = datetime.now()
            current_date = now.strftime('%Y-%m-%d')
            current_time = now.strftime('%H:%M')
            
            active_session = db.execute(
                """
                SELECT class_name FROM classes 
                WHERE class_name = ? 
                AND date = ? 
                AND start_time <= ? 
                AND end_time >= ?
                """,
                (class_name, current_date, current_time, current_time)
            ).fetchone()
            
            if not active_session:
                return jsonify({ 
                    'ok': False, 
                    'error': f'Cannot check in: {class_name} is not currently active. Students can only check in during active sessions.' 
                }), 400

        image_np = decode_image_from_data_url(image_data_url)
        if image_np is None:
            return jsonify({ 'ok': False, 'error': 'Invalid image data' }), 400

        rgb = cv2.cvtColor(image_np, cv2.COLOR_BGR2RGB)
        boxes = face_recognition.face_locations(rgb)
        encodings = face_recognition.face_encodings(rgb, boxes)
        print(f"[RECOGNIZE] Class: {class_name}, Faces detected: {len(boxes)}, Mode: {mode}")
        if not encodings:
            return jsonify({ 'ok': True, 'recognized': [], 'faces_detected': 0 })

        # Load all known encodings for this class
        db = get_db()
        students = db.execute(
            "SELECT student_id, name, encoding FROM students WHERE class_name = ?",
            (class_name,)
        ).fetchall()
        
        print(f"[RECOGNIZE] Students in class '{class_name}': {len(students)}")
        
        if not students:
            return jsonify({ 'ok': True, 'recognized': [], 'faces_detected': len(boxes), 'message': 'No students registered for this class' })

        known_ids = [row['student_id'] for row in students]
        known_names = [row['name'] for row in students]
        known_encodings = [np.array(json.loads(row['encoding'])) for row in students]

        recognized = []
        faces_info = []
        # boxes and encodings are aligned; build per-face info
        for (box, enc) in zip(boxes, encodings):
            distances = face_recognition.face_distance(known_encodings, enc)
            best_index = int(np.argmin(distances))
            best_distance = float(distances[best_index])
            TOLERANCE = 0.6
            matched = None
            if best_distance <= TOLERANCE:
                matched = {
                    'student_id': known_ids[best_index],
                    'name': known_names[best_index],
                    'distance': best_distance,
                    'confidence': round((1 - best_distance) * 100, 2)
                }
                recognized.append(matched)
            # face_recognition box format is (top, right, bottom, left)
            top, right, bottom, left = box
            faces_info.append({
                'box': [int(left), int(top), int(right), int(bottom)],
                'matched': matched
            })

        # Session-based attendance tracking
        current_date = datetime.now().date().isoformat()
        current_time = datetime.now().time().isoformat()[:8]  # HH:MM:SS format
        mode = data.get('mode', 'check_in')  # 'check_in' or 'check_out'
        
        newly_logged = []
        updated_records = []
        
        for r in recognized:
            student_id = r['student_id']
            
            # Check if attendance record exists for this student, class, and date
            existing = db.execute(
                """
                SELECT id, time_in, time_out, status FROM attendance
                WHERE student_id = ? AND class_name = ? AND date = ?
                """,
                (student_id, class_name, current_date)
            ).fetchone()
            
            if mode == 'check_in':
                if existing:
                    # Check if student is already marked present
                    if existing['time_in']:
                        # Student already checked in - remove from recognized list
                        r['already_checked_in'] = True
                        r['check_in_time'] = existing['time_in']
                        continue
                    
                    # Update existing record with check-in time
                    db.execute(
                        """
                        UPDATE attendance SET time_in = ?, status = 'Checked In'
                        WHERE id = ?
                        """,
                        (current_time, existing['id'])
                    )
                    updated_records.append({'student_id': student_id, 'type': 'check_in'})
                else:
                    # Create new attendance record with check-in time
                    db.execute(
                        """
                        INSERT INTO attendance (student_id, class_name, date, time_in, status, timestamp)
                        VALUES (?, ?, ?, ?, 'Checked In', CURRENT_TIMESTAMP)
                        """,
                        (student_id, class_name, current_date, current_time)
                    )
                    newly_logged.append(student_id)
            
            elif mode == 'check_out':
                if existing and existing['time_in'] and not existing['time_out']:
                    # Update existing record with check-out time
                    db.execute(
                        """
                        UPDATE attendance SET time_out = ?
                        WHERE id = ?
                        """,
                        (current_time, existing['id'])
                    )
                    updated_records.append({'student_id': student_id, 'type': 'check_out'})

        if newly_logged or updated_records:
            db.commit()

        return jsonify({ 
            'ok': True, 
            'recognized': recognized, 
            'faces': faces_info,
            'logged': newly_logged,
            'updated': updated_records,
            'date': current_date
        })
    
    @app.post('/api/manual-attendance')
    @admin_required
    def api_manual_attendance():
        """Manual check-in/out using student number"""
        data = request.get_json(silent=True) or {}
        student_id = data.get('student_id', '').strip()
        class_name = data.get('class_name', '').strip()
        mode = data.get('mode', 'check_in')  # 'check_in' or 'check_out'
        
        if not student_id:
            return jsonify({ 'ok': False, 'error': 'Student number is required' }), 400
        
        if not class_name:
            return jsonify({ 'ok': False, 'error': 'Please select a session first' }), 400
        
        db = get_db()
        
        # Check if the session is currently active (only for check-in)
        if mode == 'check_in':
            now = datetime.now()
            current_date_check = now.strftime('%Y-%m-%d')
            current_time_check = now.strftime('%H:%M')
            
            active_session = db.execute(
                """
                SELECT class_name FROM classes 
                WHERE class_name = ? 
                AND date = ? 
                AND start_time <= ? 
                AND end_time >= ?
                """,
                (class_name, current_date_check, current_time_check, current_time_check)
            ).fetchone()
            
            if not active_session:
                return jsonify({ 
                    'ok': False, 
                    'error': f'Cannot check in: {class_name} is not currently active. Students can only check in during active sessions.' 
                }), 400
        
        # Verify student is registered for this session
        student = db.execute(
            "SELECT name FROM students WHERE student_id = ? AND class_name = ?",
            (student_id, class_name)
        ).fetchone()
        
        if not student:
            return jsonify({ 
                'ok': False, 
                'error': f'Student {student_id} is not registered for session "{class_name}"' 
            }), 404
        
        student_name = student['name']
        current_date = datetime.now().date().isoformat()
        current_time = datetime.now().time().isoformat()[:8]  # HH:MM:SS format
        
        # Check if attendance record exists
        existing = db.execute(
            """
            SELECT id, time_in, time_out, status FROM attendance
            WHERE student_id = ? AND class_name = ? AND date = ?
            """,
            (student_id, class_name, current_date)
        ).fetchone()
        
        if mode == 'check_in':
            if existing and existing['time_in']:
                return jsonify({ 
                    'ok': False, 
                    'error': f'{student_name} is already checked in at {existing["time_in"]}' 
                }), 400
            
            if existing:
                # Update existing record
                db.execute(
                    """
                    UPDATE attendance SET time_in = ?, status = 'Checked In'
                    WHERE id = ?
                    """,
                    (current_time, existing['id'])
                )
            else:
                # Create new attendance record
                db.execute(
                    """
                    INSERT INTO attendance (student_id, class_name, date, time_in, status, timestamp)
                    VALUES (?, ?, ?, ?, 'Checked In', CURRENT_TIMESTAMP)
                    """,
                    (student_id, class_name, current_date, current_time)
                )
            
            db.commit()
            return jsonify({ 
                'ok': True, 
                'message': f'{student_name} checked in successfully at {current_time}',
                'student_name': student_name
            })
        
        elif mode == 'check_out':
            if not existing or not existing['time_in']:
                return jsonify({ 
                    'ok': False, 
                    'error': f'{student_name} has not checked in yet' 
                }), 400
            
            if existing['time_out']:
                return jsonify({ 
                    'ok': False, 
                    'error': f'{student_name} already completed exam at {existing["time_out"]}' 
                }), 400
            
            # Update with check-out time
            db.execute(
                """
                UPDATE attendance SET time_out = ?
                WHERE id = ?
                """,
                (current_time, existing['id'])
            )
            db.commit()
            
            return jsonify({ 
                'ok': True, 
                'message': f'{student_name} marked exam complete at {current_time}',
                'student_name': student_name
            })
        
        return jsonify({ 'ok': False, 'error': 'Invalid mode' }), 400
    
    @app.get('/api/active-sessions')
    @admin_required
    def api_get_active_sessions():
        """Get currently active exam sessions based on current date and time"""
        from datetime import datetime
        db = get_db()
        
        now = datetime.now()
        current_date = now.strftime('%Y-%m-%d')
        current_time = now.strftime('%H:%M')
        
        # Get sessions that are active right now
        active_sessions = db.execute(
            """
            SELECT class_name, start_time, end_time, date 
            FROM classes 
            WHERE date = ? 
            AND start_time <= ? 
            AND end_time >= ?
            ORDER BY start_time
            """,
            (current_date, current_time, current_time)
        ).fetchall()
        
        sessions_list = [dict(row) for row in active_sessions]
        
        return jsonify({ 
            'ok': True, 
            'active_sessions': sessions_list,
            'current_date': current_date,
            'current_time': current_time
        })
    
    @app.get('/get_classes')
    def get_classes():
        """Get list of all class names for dropdowns"""
        try:
            db = get_db()
            classes = db.execute("SELECT DISTINCT class_name FROM classes ORDER BY class_name").fetchall()
            class_list = [row['class_name'] for row in classes]
            return jsonify({'ok': True, 'classes': class_list})
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e)}), 500
    
    @app.post('/api/auto-checkout')
    @admin_required
    def api_manual_auto_checkout():
        """Manually trigger auto-checkout for ended sessions"""
        try:
            db = get_db()
            current_date = datetime.now().strftime('%Y-%m-%d')
            current_time = datetime.now().strftime('%H:%M')
            
            # Find sessions that have ended
            ended_sessions = db.execute("""
                SELECT class_name, date, end_time
                FROM classes
                WHERE date = ? AND end_time < ?
            """, (current_date, current_time)).fetchall()
            
            checkout_summary = []
            total_checkout_count = 0
            
            for session_row in ended_sessions:
                class_name = session_row['class_name']
                session_date = session_row['date']
                end_time = session_row['end_time']
                
                # Find students who are checked in but not checked out
                students_to_checkout = db.execute("""
                    SELECT student_id, time_in
                    FROM attendance
                    WHERE class_name = ?
                    AND date = ?
                    AND time_in IS NOT NULL
                    AND (time_out IS NULL OR time_out = '')
                """, (class_name, session_date)).fetchall()
                
                # Check out each student
                for student in students_to_checkout:
                    db.execute("""
                        UPDATE attendance
                        SET time_out = ?, status = 'Checked Out'
                        WHERE student_id = ? AND class_name = ? AND date = ?
                    """, (end_time, student['student_id'], class_name, session_date))
                
                if len(students_to_checkout) > 0:
                    checkout_summary.append({
                        'class_name': class_name,
                        'students_checked_out': len(students_to_checkout),
                        'end_time': end_time
                    })
                    total_checkout_count += len(students_to_checkout)
            
            db.commit()
            
            return jsonify({
                'ok': True,
                'message': f'Auto-checkout completed: {total_checkout_count} students checked out',
                'sessions': checkout_summary,
                'total_students': total_checkout_count
            })
        
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e)}), 500
    
    @app.post('/api/class')
    @admin_required
    def api_create_class():
        """Create a new class session"""
        data = request.get_json(silent=True) or {}
        class_name = data.get('class_name', '').strip()
        start_time = data.get('start_time', '').strip()
        end_time = data.get('end_time', '').strip()
        date = data.get('date', '').strip()

        if not all([class_name, start_time, end_time, date]):
            return jsonify({ 'ok': False, 'error': 'Missing required fields: class_name, start_time, end_time, date' }), 400

        db = get_db()
        try:
            db.execute(
                """
                INSERT INTO classes (class_name, start_time, end_time, date)
                VALUES (?, ?, ?, ?)
                """,
                (class_name, start_time, end_time, date)
            )
            db.commit()
            return jsonify({ 'ok': True, 'message': 'Class created successfully' })
        except sqlite3.IntegrityError:
            return jsonify({ 'ok': False, 'error': 'Class session already exists for this date and time' }), 400
        except sqlite3.DatabaseError as e:
            return jsonify({ 'ok': False, 'error': str(e) }), 500
    
    @app.post('/api/attendance/end_session')
    @admin_required
    def api_end_session():
        """Mark all remaining students as absent for a class session"""
        data = request.get_json(silent=True) or {}
        class_name = data.get('class_name', '').strip()
        date = data.get('date', '').strip()

        if not class_name or not date:
            return jsonify({ 'ok': False, 'error': 'Missing class_name or date' }), 400

        db = get_db()
        
        # Get all students registered for this class
        students = db.execute(
            "SELECT student_id FROM students WHERE class_name = ?",
            (class_name,)
        ).fetchall()
        
        absent_count = 0
        for student in students:
            student_id = student['student_id']
            
            # Check if attendance record exists
            existing = db.execute(
                """
                SELECT id, status FROM attendance
                WHERE student_id = ? AND class_name = ? AND date = ?
                """,
                (student_id, class_name, date)
            ).fetchone()
            
            if not existing:
                # Create absent record
                db.execute(
                    """
                    INSERT INTO attendance (student_id, class_name, date, status)
                    VALUES (?, ?, ?, 'Not Checked In')
                    """,
                    (student_id, class_name, date)
                )
                absent_count += 1
            elif existing['status'] == 'Present':
                # Update time_out for present students (final update)
                current_time = datetime.now().time().isoformat()[:8]
                db.execute(
                    """
                    UPDATE attendance SET time_out = ?
                    WHERE id = ?
                    """,
                    (current_time, existing['id'])
                )
        
        db.commit()
        return jsonify({ 
            'ok': True, 
            'message': f'Session ended. {absent_count} students marked as absent.',
            'absent_count': absent_count
        })
    
    @app.get('/api/export')
    @admin_required
    def api_export():
        """Export attendance records as CSV"""
        db = get_db()
        class_filter = request.args.get('class', '')
        date_filter = request.args.get('date', '')
        
        query = """
            SELECT attendance.*, students.name, students.time_slot
            FROM attendance
            LEFT JOIN students ON students.student_id = attendance.student_id
            WHERE 1=1
        """
        params = []
        
        if class_filter:
            query += " AND attendance.class_name = ?"
            params.append(class_filter)
        
        if date_filter:
            query += " AND attendance.date = ?"
            params.append(date_filter)
        
        query += " ORDER BY attendance.date DESC, attendance.time_in DESC"
        
        rows = db.execute(query, params).fetchall()
        
        # Generate CSV
        import csv
        from io import StringIO
        output = StringIO()
        writer = csv.writer(output)
        
        writer.writerow(['Date', 'Class', 'Student ID', 'Name', 'Time Slot', 'Time In', 'Time Out', 'Status'])
        
        for row in rows:
            writer.writerow([
                row['date'],
                row['class_name'],
                row['student_id'],
                row['name'] or '',
                row['time_slot'] or '',
                row['time_in'] or '',
                row['time_out'] or '',
                row['status']
            ])
        
        from flask import make_response
        response = make_response(output.getvalue())
        response.headers['Content-Type'] = 'text/csv'
        response.headers['Content-Disposition'] = f'attachment; filename=attendance_{date_filter or "all"}.csv'
        return response
    
    @app.route('/analytics')
    @admin_required
    def analytics_page():
        """Analytics dashboard page"""
        db = get_db()
        classes = db.execute("SELECT DISTINCT class_name FROM classes ORDER BY class_name").fetchall()
        return render_template('analytics.html', classes=classes)
    
    @app.get('/api/analytics')
    @admin_required
    def api_analytics():
        """Get analytics data for dashboard"""
        try:
            class_name = request.args.get('class', '')
            period = request.args.get('period', 'month')
            date_str = request.args.get('date', '')
            
            print(f"[ANALYTICS] class={class_name}, period={period}, date={date_str}", flush=True)
            
            db = get_db()
            data = get_analytics_data(
                db=db,
                class_name=class_name if class_name else None,
                period=period,
                date_str=date_str if date_str else None
            )
            print(f"[ANALYTICS] Success, returning data", flush=True)
            return jsonify(data)
        except Exception as e:
            print(f"[ANALYTICS ERROR] {str(e)}", flush=True)
            import traceback
            traceback.print_exc()
            return jsonify({'ok': False, 'error': str(e)}), 500

    @app.route('/performance')
    @admin_required
    def performance_page():
        """Performance analytics dashboard"""
        db = get_db()
        classes = db.execute("SELECT DISTINCT class_name FROM classes ORDER BY class_name").fetchall()
        return render_template('performance.html', classes=classes)
    
    @app.route('/scores')
    @admin_required
    def scores_page():
        """Exam scores entry page"""
        db = get_db()
        classes = db.execute("SELECT DISTINCT class_name FROM classes ORDER BY class_name").fetchall()
        return render_template('scores.html', classes=classes)
    
    @app.get('/api/records')
    @admin_required
    def api_get_records():
        """Get attendance records for a specific class and date"""
        try:
            class_name = request.args.get('class', '')
            date = request.args.get('date', '')
            
            if not class_name or not date:
                return jsonify({'ok': False, 'error': 'Class name and date are required'}), 400
            
            db = get_db()
            records = db.execute("""
                SELECT 
                    a.student_id,
                    s.name as student_name,
                    a.time_in,
                    a.time_out,
                    a.status,
                    a.class_name
                FROM attendance a
                JOIN students s ON a.student_id = s.student_id
                WHERE a.class_name = ? AND a.date = ?
                ORDER BY s.name
            """, (class_name, date)).fetchall()
            
            records_list = [{
                'student_id': r['student_id'],
                'student_name': r['student_name'],
                'time_in': r['time_in'],
                'time_out': r['time_out'],
                'status': r['status'],
                'class_name': r['class_name']
            } for r in records]
            
            return jsonify({'ok': True, 'records': records_list})
        except Exception as e:
            print(f"[API RECORDS ERROR] {str(e)}", flush=True)
            import traceback
            traceback.print_exc()
            return jsonify({'ok': False, 'error': str(e)}), 500
    
    @app.route('/appeals')
    @admin_required
    def appeals_page():
        """Appeals management dashboard (admin)"""
        return render_template('appeals.html')
    
    @app.route('/submit-appeal')
    def submit_appeal_page():
        """Student-facing appeal submission form"""
        db = get_db()
        classes = db.execute("SELECT DISTINCT class_name FROM classes ORDER BY class_name").fetchall()
        return render_template('submit_appeal.html', classes=classes)
    
    @app.route('/maintenance')
    @admin_required
    def maintenance_page():
        """System maintenance guide and checklist (admin only)"""
        return render_template('maintenance.html')
    
    @app.route('/notify')
    @admin_required
    def notify_page():
        """Notification page for sending emails to students"""
        db = get_db()
        classes = db.execute("SELECT DISTINCT class_name FROM classes ORDER BY class_name").fetchall()
        return render_template('notify_session.html', classes=classes)
    
    @app.post('/api/notify-session')
    @admin_required
    def api_notify_session():
        """Send email notification to all students in a session"""
        data = request.get_json(silent=True) or {}
        session_name = data.get('session_name', '').strip()
        subject = data.get('subject', 'Exam Notification').strip()
        message = data.get('message', '').strip()
        
        if not session_name or not message:
            return jsonify({'ok': False, 'error': 'Session name and message are required'}), 400
        
        db = get_db()
        students = db.execute(
            "SELECT name, student_id, email FROM students WHERE class_name = ? AND email IS NOT NULL",
            (session_name,)
        ).fetchall()
        
        if not students:
            return jsonify({'ok': False, 'error': f'No students with email found for session: {session_name}'}), 404
        
        # Check SMTP configuration first
        smtp_server = os.environ.get("SMTP_SERVER")
        smtp_user = os.environ.get("SMTP_USERNAME")
        smtp_pass = os.environ.get("SMTP_PASSWORD")
        
        # Debug: Log what we got
        print(f"DEBUG - SMTP_SERVER: {smtp_server}")
        print(f"DEBUG - SMTP_USERNAME: {smtp_user}")
        print(f"DEBUG - SMTP_PASSWORD: {'*' * len(smtp_pass) if smtp_pass else 'None'}")
        
        if not smtp_server or not smtp_user or not smtp_pass:
            return jsonify({
                'ok': False,
                'error': 'Email system not configured',
                'details': f'SMTP configuration is missing. Please configure the following environment variables: SMTP_SERVER, SMTP_USERNAME, SMTP_PASSWORD. Current values: SERVER={smtp_server}, USER={smtp_user}',
                'students_found': len(students)
            }), 503
        
        sent = 0
        failed = []
        
        for student in students:
            name = student['name']
            email = student['email']
            student_id = student['student_id']
            
            # Personalize the message
            personalized_body = f"""Hello {name},

{message}

Session: {session_name}
Student ID: {student_id}

Best regards,
Exam Administration Office
"""
            
            try:
                if send_email(email, subject, personalized_body):
                    sent += 1
            except Exception as e:
                failed.append({'name': name, 'email': email, 'error': str(e)})
        
        return jsonify({
            'ok': True,
            'sent': sent,
            'failed': failed,
            'total': len(students),
            'message': f'Successfully sent {sent} out of {len(students)} emails'
        })

    @app.delete('/api/student/<student_id>')
    @app.post('/api/student/<student_id>/delete')
    @admin_required
    def api_delete_student(student_id):
        """Delete a student and their attendance records"""
        db = get_db()
        
        # Check if student exists
        student = db.execute("SELECT name FROM students WHERE student_id = ?", (student_id,)).fetchone()
        if not student:
            return jsonify({ 'ok': False, 'error': 'Student not found' }), 404
        
        try:
            # Delete attendance records first (cascade)
            attendance_count = db.execute(
                "DELETE FROM attendance WHERE student_id = ?", 
                (student_id,)
            ).rowcount
            
            # Delete student
            db.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
            db.commit()
            
            return jsonify({ 
                'ok': True, 
                'message': f'Student {student["name"]} deleted successfully. {attendance_count} attendance record(s) also deleted.' 
            })
        except sqlite3.DatabaseError as e:
            db.rollback()
            return jsonify({ 'ok': False, 'error': str(e) }), 500

    # ========== EXAM SCORES & PERFORMANCE APIs ==========
    
    @app.post('/api/scores/submit')
    @admin_required
    def api_submit_scores():
        """Submit or update exam scores for students"""
        data = request.get_json(silent=True) or {}
        scores = data.get('scores', [])  # List of {student_id, class_name, date, score, total_marks}
        
        if not scores or not isinstance(scores, list):
            return jsonify({'ok': False, 'error': 'Scores array is required'}), 400
        
        db = get_db()
        successful = 0
        failed = []
        
        for score_data in scores:
            student_id = score_data.get('student_id')
            class_name = score_data.get('class_name')
            date = score_data.get('date')
            score = score_data.get('score')
            total_marks = score_data.get('total_marks', 100)
            
            if not all([student_id, class_name, date, score is not None]):
                failed.append({'student_id': student_id, 'error': 'Missing required fields'})
                continue
            
            try:
                # Calculate grade
                percentage = (float(score) / float(total_marks)) * 100
                if percentage >= 80:
                    grade = 'A'
                elif percentage >= 70:
                    grade = 'B'
                elif percentage >= 60:
                    grade = 'C'
                elif percentage >= 50:
                    grade = 'D'
                else:
                    grade = 'F'
                
                # Get exam duration from attendance
                attendance = db.execute("""
                    SELECT time_in, time_out FROM attendance
                    WHERE student_id = ? AND class_name = ? AND date = ?
                """, (student_id, class_name, date)).fetchone()
                
                duration_minutes = None
                if attendance and attendance['time_in'] and attendance['time_out']:
                    try:
                        time_in = datetime.strptime(attendance['time_in'], '%H:%M:%S')
                        time_out = datetime.strptime(attendance['time_out'], '%H:%M:%S')
                        duration_minutes = int((time_out - time_in).total_seconds() / 60)
                    except:
                        pass
                
                # Insert or update score
                db.execute("""
                    INSERT INTO exam_scores (student_id, class_name, date, score, total_marks, grade, duration_minutes, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(student_id, class_name, date) 
                    DO UPDATE SET 
                        score = excluded.score,
                        total_marks = excluded.total_marks,
                        grade = excluded.grade,
                        duration_minutes = excluded.duration_minutes,
                        updated_at = CURRENT_TIMESTAMP
                """, (student_id, class_name, date, score, total_marks, grade, duration_minutes))
                
                successful += 1
            except Exception as e:
                failed.append({'student_id': student_id, 'error': str(e)})
        
        db.commit()
        
        return jsonify({
            'ok': True,
            'successful': successful,
            'failed': failed,
            'message': f'Successfully submitted {successful} score(s)'
        })
    
    @app.get('/api/performance/analytics')
    @admin_required
    def api_performance_analytics():
        """Get performance analytics with time-to-score correlation"""
        try:
            class_name = request.args.get('class_name')
            date = request.args.get('date')
            
            print(f"[PERFORMANCE] class_name={class_name}, date={date}", flush=True)
            
            db = get_db()
            
            # Build query
            conditions = []
            params = []
            
            if class_name:
                conditions.append("es.class_name = ?")
                params.append(class_name)
            if date:
                conditions.append("es.date = ?")
                params.append(date)
            
            where_clause = " AND ".join(conditions) if conditions else "1=1"
            
            # Get all scores with student info
            scores = db.execute(f"""
                SELECT es.*, s.name, s.email
                FROM exam_scores es
                JOIN students s ON es.student_id = s.student_id
                WHERE {where_clause}
                ORDER BY es.date DESC, es.score DESC
            """, params).fetchall()
            
            print(f"[PERFORMANCE] Found {len(scores)} scores", flush=True)
            
            if not scores:
                return jsonify({
                    'ok': True,
                    'summary': {},
                    'top_performers': [],
                    'efficiency_leaders': [],
                    'students_needing_support': []
                })
            
            # Calculate statistics
            total_students = len(scores)
            avg_score = sum(s['score'] for s in scores) / total_students
            avg_duration = sum(s['duration_minutes'] for s in scores if s['duration_minutes']) / sum(1 for s in scores if s['duration_minutes']) if any(s['duration_minutes'] for s in scores) else 0
            
            # Top performers (high score regardless of time) - only passing students (>=50)
            passing_scores = [s for s in scores if s['score'] >= 50]
            top_performers = [{
                'student_id': s['student_id'],
                'name': s['name'],
                'score': s['score'],
                'grade': s['grade'],
                'duration_minutes': s['duration_minutes']
            } for s in sorted(passing_scores, key=lambda x: x['score'], reverse=True)[:10]]
            
            # Efficiency leaders (high score per minute) - only passing students (>=50)
            efficiency_scores = []
            for s in passing_scores:
                if s['duration_minutes'] and s['duration_minutes'] > 0:
                    efficiency = s['score'] / s['duration_minutes']
                    efficiency_scores.append({
                        'student_id': s['student_id'],
                        'name': s['name'],
                        'score': s['score'],
                        'duration_minutes': s['duration_minutes'],
                        'efficiency': round(efficiency, 2),
                        'grade': s['grade']
                    })
            
            efficiency_leaders = sorted(efficiency_scores, key=lambda x: x['efficiency'], reverse=True)[:10]
            
            # Students needing support (low score OR long duration)
            students_needing_support = []
            for s in scores:
                issue = None
                # Low score (failing or near-failing)
                if s['score'] < 50:
                    if s['score'] < 40:
                        issue = 'Failing score (< 40)'
                    else:
                        issue = 'Low score (< 50)'
                # Excessive duration (took much longer than average)
                elif avg_duration > 0 and s['duration_minutes'] and s['duration_minutes'] > avg_duration * 1.5:
                    issue = f'Excessive time (>{round(avg_duration * 1.5, 1)} min)'
                
                if issue:
                    students_needing_support.append({
                        'student_id': s['student_id'],
                        'name': s['name'],
                        'score': s['score'],
                        'duration_minutes': s['duration_minutes'],
                        'grade': s['grade'],
                        'issue': issue
                    })
            
            # Sort by score (lowest first) and limit to 10
            students_needing_support = sorted(students_needing_support, key=lambda x: x['score'])[:10]
            
            print(f"[PERFORMANCE] Returning data successfully", flush=True)
            return jsonify({
                'ok': True,
                'summary': {
                    'total_students': total_students,
                    'avg_score': round(avg_score, 2),
                    'avg_duration': round(avg_duration, 2),
                    'pass_rate': round(sum(1 for s in scores if s['score'] >= 50) / total_students * 100, 1)
                },
                'top_performers': top_performers,
                'efficiency_leaders': efficiency_leaders,
                'students_needing_support': students_needing_support
            })
        except Exception as e:
            print(f"[PERFORMANCE ERROR] {str(e)}", flush=True)
            import traceback
            traceback.print_exc()
            return jsonify({'ok': False, 'error': str(e)}), 500
    
    # ========== ABSENCE APPEALS APIs ==========
    
    @app.post('/api/appeals/submit')
    def api_submit_appeal():
        """Submit an absence appeal (student-facing)"""
        # Accept both JSON and FormData
        if request.is_json:
            data = request.get_json()
            student_id = data.get('student_id', '').strip()
            class_name = data.get('class_name', '').strip()
            date = data.get('date', '').strip()
            reason = data.get('reason', '').strip()
            supporting_doc = None
        else:
            # FormData (multipart/form-data)
            student_id = request.form.get('student_id', '').strip()
            class_name = request.form.get('class_name', '').strip()
            date = request.form.get('date', '').strip()
            reason = request.form.get('reason', '').strip()
            supporting_doc = request.files.get('supporting_document')
        
        if not all([student_id, class_name, date, reason]):
            return jsonify({'ok': False, 'error': 'All fields are required'}), 400
        
        db = get_db()
        
        # Verify student exists
        student = db.execute("SELECT name, email FROM students WHERE student_id = ?", (student_id,)).fetchone()
        if not student:
            return jsonify({'ok': False, 'error': 'Student not found'}), 404
        
        try:
            # Handle file upload if present
            document_data = None
            document_filename = None
            if supporting_doc and supporting_doc.filename:
                document_data = supporting_doc.read()
                document_filename = supporting_doc.filename
            
            db.execute("""
                INSERT INTO absence_appeals (student_id, class_name, date, reason, supporting_document, document_filename)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (student_id, class_name, date, reason, document_data, document_filename))
            db.commit()
            
            # Send confirmation email to student
            if student['email']:
                subject = f"Appeal Received - {class_name}"
                body = f"""Hello {student['name']},

We have received your absence appeal for {class_name} on {date}.

Reason: {reason}

Your appeal will be reviewed by the administration. You will receive an email notification with the decision.

Best regards,
Exam Administration Office
"""
                try:
                    send_email(student['email'], subject, body)
                except:
                    pass  # Don't fail if email fails
            
            return jsonify({
                'ok': True,
                'message': 'Appeal submitted successfully. You will be notified of the decision via email.'
            })
        except sqlite3.IntegrityError:
            return jsonify({'ok': False, 'error': 'You have already submitted an appeal for this session'}), 400
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e)}), 500
    
    @app.get('/api/appeals/list')
    @admin_required
    def api_list_appeals():
        """List all appeals (admin)"""
        try:
            status = request.args.get('status', 'all')
            
            db = get_db()
            
            # Get appeals with student info - using DISTINCT to avoid duplicates from multiple class registrations
            query = """
                SELECT DISTINCT
                    a.id,
                    a.student_id,
                    a.class_name,
                    a.date,
                    a.reason,
                    a.document_filename,
                    a.status,
                    a.submitted_at,
                    a.reviewed_by,
                    a.reviewed_at,
                    a.review_notes,
                    (SELECT name FROM students WHERE student_id = a.student_id LIMIT 1) as name,
                    (SELECT email FROM students WHERE student_id = a.student_id LIMIT 1) as email
                FROM absence_appeals a
            """
            
            if status != 'all':
                query += " WHERE a.status = ?"
                appeals = db.execute(query + " ORDER BY a.submitted_at DESC", (status,)).fetchall()
            else:
                appeals = db.execute(query + " ORDER BY a.submitted_at DESC").fetchall()
            
            return jsonify({
                'ok': True,
                'appeals': [{
                    'id': a['id'],
                    'student_id': a['student_id'],
                    'student_name': a['name'] if a['name'] else 'Unknown',
                    'email': a['email'] if a['email'] else 'N/A',
                    'class_name': a['class_name'],
                    'date': a['date'],
                    'reason': a['reason'],
                    'status': a['status'],
                    'submitted_at': a['submitted_at'],
                    'reviewed_by': a['reviewed_by'] if a['reviewed_by'] else None,
                    'reviewed_at': a['reviewed_at'] if a['reviewed_at'] else None,
                    'review_notes': a['review_notes'] if a['review_notes'] else None,
                    'document_filename': a['document_filename'] if a['document_filename'] else None
                } for a in appeals]
            })
        except Exception as e:
            print(f"[APPEALS ERROR] {str(e)}", flush=True)
            import traceback
            traceback.print_exc()
            return jsonify({'ok': False, 'error': f'Failed to load appeals: {str(e)}'}), 500
    
    @app.post('/api/appeals/<int:appeal_id>/review')
    @admin_required
    def api_review_appeal(appeal_id):
        """Review an appeal (approve/reject)"""
        print(f"[APPEAL DEBUG] Review endpoint called for appeal_id: {appeal_id}", flush=True)
        try:
            data = request.get_json(silent=True) or {}
            print(f"[APPEAL DEBUG] Request data: {data}", flush=True)
            
            decision = data.get('decision')  # 'approved' or 'rejected'
            review_notes = data.get('review_notes', '').strip()
            
            print(f"[APPEAL DEBUG] Decision: {decision}, Notes: {review_notes}", flush=True)
            
            if decision not in ['approved', 'rejected']:
                return jsonify({'ok': False, 'error': 'Invalid decision'}), 400
            
            db = get_db()
            reviewer = session.get('username', 'admin')
            
            # Update appeal
            db.execute("""
                UPDATE absence_appeals
                SET status = ?, reviewed_by = ?, reviewed_at = CURRENT_TIMESTAMP, review_notes = ?
                WHERE id = ?
            """, (decision, reviewer, review_notes, appeal_id))
            
            # Get appeal details for email (using subquery to avoid duplicate issues)
            appeal = db.execute("""
                SELECT 
                    a.*,
                    (SELECT name FROM students WHERE student_id = a.student_id LIMIT 1) as name,
                    (SELECT email FROM students WHERE student_id = a.student_id LIMIT 1) as email
                FROM absence_appeals a
                WHERE a.id = ?
            """, (appeal_id,)).fetchone()
            
            db.commit()
            
            # Log to file for debugging
            with open('email_debug.log', 'a') as f:
                f.write(f"\n[{datetime.now()}] Appeal {appeal_id} reviewed\n")
                f.write(f"Decision: {decision}\n")
                f.write(f"Appeal data retrieved: {appeal is not None}\n")
                if appeal:
                    email_val = appeal['email']
                    f.write(f"Email value: '{email_val}' (type: {type(email_val)}, bool: {bool(email_val)})\n")
                    f.write(f"Name value: '{appeal['name']}'\n")
                f.write(f"About to check if appeal exists for email sending...\n")
                f.flush()
            
            print(f"[APPEAL DEBUG] Appeal committed. Decision: {decision}", flush=True)
            print(f"[APPEAL DEBUG] Appeal data: {dict(appeal) if appeal else 'None'}", flush=True)
            
            # Send email notification
            with open('email_debug.log', 'a') as f:
                f.write(f"Starting email notification process...\n")
                f.flush()
            
            if appeal:
                with open('email_debug.log', 'a') as f:
                    f.write(f"Appeal found, checking email...\n")
                    f.flush()
                print(f"[APPEAL DEBUG] Appeal found, checking email...", flush=True)
                if appeal['email']:
                    with open('email_debug.log', 'a') as f:
                        f.write(f"Email found: {appeal['email']}\n")
                        f.flush()
                    print(f"[APPEAL DEBUG] Email found: {appeal['email']}", flush=True)
                    decision_text = "APPROVED" if decision == "approved" else "REJECTED"
                    subject = f"Appeal Decision: {decision_text} - {appeal['class_name']}"
                    body = f"""Dear {appeal['name']},

Your absence appeal for the {appeal['class_name']} exam on {appeal['date']} has been reviewed.

DECISION: {decision_text}

Original Reason: {appeal['reason']}

Reviewer Notes: {review_notes or 'No additional notes provided.'}

{'Your attendance will be marked as excused for this exam.' if decision == 'approved' else 'Please contact the exam office if you have any questions about this decision.'}

Best regards,
Exam Administration Office
"""
                    try:
                        with open('email_debug.log', 'a') as f:
                            f.write(f"Calling send_email function...\n")
                            f.flush()
                        print(f"[APPEAL DEBUG] Calling send_email...", flush=True)
                        send_email(appeal['email'], subject, body)
                        with open('email_debug.log', 'a') as f:
                            f.write(f"Email sent successfully!\n")
                            f.flush()
                        print(f"[EMAIL] Appeal decision notification sent to {appeal['email']}", flush=True)
                    except Exception as email_error:
                        with open('email_debug.log', 'a') as f:
                            f.write(f"EMAIL ERROR: {email_error}\n")
                            import traceback as tb
                            f.write(tb.format_exc())
                            f.flush()
                        print(f"[EMAIL ERROR] Failed to send appeal decision: {email_error}", flush=True)
                        import traceback
                        traceback.print_exc()
                else:
                    with open('email_debug.log', 'a') as f:
                        f.write(f"No email address found for student\n")
                        f.flush()
                    print(f"[APPEAL DEBUG] No email address found for student", flush=True)
            else:
                with open('email_debug.log', 'a') as f:
                    f.write(f"No appeal found after query\n")
                    f.flush()
                print(f"[APPEAL DEBUG] No appeal found after query", flush=True)
            
            return jsonify({
                'ok': True,
                'message': f'Appeal {decision} successfully. Email notification sent to student.'
            })
        except Exception as e:
            print(f"[APPEAL REVIEW ERROR] {str(e)}", flush=True)
            import traceback
            traceback.print_exc()
            db.rollback()
            return jsonify({'ok': False, 'error': str(e)}), 500


def decode_image_from_data_url(data_url: str):
    """Decode a data URL (base64) image into a numpy BGR image for OpenCV."""
    if not data_url.startswith('data:image'):
        return None
    try:
        head, b64 = data_url.split(',', 1)
        binary = base64.b64decode(b64)
        image_array = np.frombuffer(binary, dtype=np.uint8)
        img = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
        return img
    except Exception:  # noqa: BLE001
        return None


app = create_app()

# Start the auto-checkout scheduler
start_auto_checkout_scheduler(app)

if __name__ == '__main__':
    import socket
    import ssl
    
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)
    
    cert_file = 'cert.pem'
    key_file = 'key.pem'
    
    # Check if certificates exist
    use_https = os.path.exists(cert_file) and os.path.exists(key_file)
    
    print("Face Recognition Attendance System Starting...")
    print(f"Local Access: http://127.0.0.1:5000")
    if use_https:
        print(f"Network HTTPS: https://{local_ip}:5000")
        print(f"HTTPS enabled (using self-signed certificate)")
        print(f"   Note: Browser will show security warning. Click 'Advanced' -> 'Proceed'")
    else:
        print(f"Network HTTP: http://{local_ip}:5000")
        print(f"WARNING: Camera will NOT work on network IP without HTTPS")
        print(f"   Run: python generate_cert.py to enable HTTPS")
    
    print("\nAvailable Routes:")
    print("   /              - Home page")
    print("   /register      - Student registration")
    print("   /attendance    - Take attendance")
    print("   /records       - View attendance records")
    print("   /video_feed    - Live camera feed (server-side)")
    print("\nPress Ctrl+C to stop the server")
    
    # Use environment variable to determine debug mode (False for production)
    debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    
    if use_https:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert_file, key_file)
        app.run(host='0.0.0.0', port=5000, debug=debug_mode, ssl_context=context)
    else:
        app.run(host='0.0.0.0', port=5000, debug=debug_mode)

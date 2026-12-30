
from flask import Flask, request, jsonify, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_cors import CORS
from dotenv import load_dotenv
import requests
import time
import os
import re

load_dotenv()

app = Flask(__name__)

# Serve CodeSphere frontend from the project root
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

@app.route("/")
def homepage():
    return send_from_directory(BASE_DIR, "index.html")
@app.route("/sitemap.xml")
def sitemap():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url>
        <loc>https://codesphere-8fcy.onrender.com/</loc>
    </url>
</urlset>
"""
    return app.response_class(xml, mimetype="application/xml")

@app.route("/robots.txt")
def robots():
    content = """User-agent: *
Allow: /

Sitemap: https://codesphere-8fcy.onrender.com/sitemap.xml
"""
    return app.response_class(content, mimetype="text/plain")


@app.route("/google155669e7f54059d7.html")
def google_verification():
    return send_from_directory(
        os.path.dirname(os.path.abspath(__file__)),
        "google155669e7f54059d7.html"
    )


@app.route("/pages/<path:filename>")
def frontend_pages(filename):
    return send_from_directory(os.path.join(BASE_DIR, "pages"), filename)

@app.route("/css/<path:filename>")
def frontend_css(filename):
    return send_from_directory(os.path.join(BASE_DIR, "css"), filename)

@app.route("/js/<path:filename>")
def frontend_js(filename):
    return send_from_directory(os.path.join(BASE_DIR, "js"), filename)

@app.route("/assets/<path:filename>")
def frontend_assets(filename):
    return send_from_directory(os.path.join(BASE_DIR, "assets"), filename)


# --------------------------------
# SECURITY AND SESSION SETTINGS
# --------------------------------

app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is not configured")

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
SESSION_COOKIE_SAMESITE="None",
SESSION_COOKIE_SECURE=True,
    PERMANENT_SESSION_LIFETIME=3600
)

# --------------------------------
# DATABASE
# --------------------------------

from backend.database import init_db, get_db_connection

init_db()

# --------------------------------
# RATE LIMITER
# --------------------------------

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[]
)

# --------------------------------
# CORS
# --------------------------------

CORS(
    app,
    origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "https://codesphere-frontend-wjzl.onrender.com"
    ],
    supports_credentials=True
)

# --------------------------------
# COMPILER CONFIGURATION
# --------------------------------

JUDGE0_URL = os.getenv(
    "JUDGE0_API_URL",
    "https://api.onlinecompiler.io/api/judge0"
)

JUDGE0_API_KEY = os.getenv("JUDGE0_API_KEY")

JUDGE0_HEADERS = {
    "Authorization": JUDGE0_API_KEY
} if JUDGE0_API_KEY else {}

LANGUAGES = {
    "c": 103,
    "cpp": 105,
    "java": 91,
    "python": 113
}

# --------------------------------
# HEALTH CHECK
# --------------------------------

@app.route("/api/health", methods=["GET"])
def health():

    return jsonify({
        "message": "CodeSphere backend is running!"
    })


# --------------------------------
# STUDENT REGISTRATION
# --------------------------------

@app.route("/api/register", methods=["POST"])
@limiter.limit("5 per hour")
def register():

    data = request.get_json(silent=True) or {}

    name = data.get("name", "")
    email = data.get("email", "")
    password = data.get("password", "")

    if not all(isinstance(value, str) for value in (name, email, password)):
        return jsonify({"error": "Invalid input"}), 400

    name = name.strip()
    email = email.strip().lower()

    if not name or not email or not password:
        return jsonify({
            "error": "All fields are required"
        }), 400

    if len(name) > 100:
        return jsonify({
            "error": "Name is too long"
        }), 400

    if len(email) > 255 or not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+", email
    ):
        return jsonify({
            "error": "Enter a valid email address"
        }), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must contain at least 8 characters"
        }), 400

    if (
        not re.search(r"[A-Z]", password)
        or not re.search(r"[a-z]", password)
        or not re.search(r"[0-9]", password)
    ):
        return jsonify({
            "error": "Password must include uppercase, lowercase and a number"
        }), 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            "SELECT id FROM users WHERE email = %s",
            (email,)
        )

        if cursor.fetchone():
            return jsonify({
                "error": "An account with this email already exists"
            }), 409

        password_hash = generate_password_hash(password)

        cursor.execute(
            """
            INSERT INTO users (name, email, password_hash)
            VALUES (%s, %s, %s)
            """,
            (name, email, password_hash)
        )

        connection.commit()

        return jsonify({
            "message": "Student account created successfully!"
        }), 201

    except Exception:
        if connection:
            connection.rollback()

        app.logger.exception("Registration failed")

        return jsonify({
            "error": "Registration failed. Please try again."
        }), 500

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()


# --------------------------------
# STUDENT LOGIN
# --------------------------------

@app.route("/api/login", methods=["POST"])
@limiter.limit("5 per minute")
def login():

    data = request.get_json(silent=True) or {}

    email = data.get("email", "")
    password = data.get("password", "")

    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"error": "Invalid input"}), 400

    email = email.strip().lower()

    if not email or not password:
        return jsonify({
            "error": "Email and password are required"
        }), 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT id, name, email, password_hash
            FROM users
            WHERE email = %s
            """,
            (email,)
        )

        user = cursor.fetchone()

        if not user or not check_password_hash(user[3], password):
            return jsonify({
                "error": "Invalid email or password"
            }), 401

        session.clear()
        session.permanent = True
        session["user_id"] = user[0]

        return jsonify({
            "message": "Login successful!",
            "user": {
                "id": user[0],
                "name": user[1],
                "email": user[2]
            }
        }), 200

    except Exception:
        app.logger.exception("Login failed")

        return jsonify({
            "error": "Login failed. Please try again."
        }), 500

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()


# --------------------------------
# VERIFY STUDENT SESSION
# --------------------------------

@app.route("/api/me", methods=["GET"])
def get_current_user():

    user_id = session.get("user_id")

    if not user_id:
        return jsonify({
            "error": "Not logged in"
        }), 401

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT id, name, email
            FROM users
            WHERE id = %s
            """,
            (user_id,)
        )

        user = cursor.fetchone()

        if not user:
            session.clear()

            return jsonify({
                "error": "User account not found"
            }), 401

        return jsonify({
            "authenticated": True,
            "user": {
                "id": user[0],
                "name": user[1],
                "email": user[2]
            }
        }), 200

    except Exception:
        app.logger.exception("Session verification failed")

        return jsonify({
            "error": "Unable to verify session"
        }), 500

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()


# --------------------------------
# STUDENT LOGOUT
# --------------------------------

@app.route("/api/logout", methods=["POST"])
def logout():

    session.clear()

    return jsonify({
        "message": "Logout successful!"
    }), 200


# --------------------------------
# CODE PLAYGROUND
# --------------------------------

@app.route("/api/run", methods=["POST"])
def run_code():

    data = request.get_json(silent=True) or {}

    language = data.get("language")
    source_code = data.get("code", "")
    stdin = data.get("stdin", "")

    if language not in LANGUAGES:
        return jsonify({
            "error": "Unsupported language"
        }), 400

    if not isinstance(source_code, str) or not source_code.strip():
        return jsonify({
            "error": "Please enter some code"
        }), 400

    if len(source_code) > 20000:
        return jsonify({
            "error": "Code is too long"
        }), 400

    if not isinstance(stdin, str) or len(stdin) > 5000:
        return jsonify({
            "error": "Invalid program input"
        }), 400

    if not JUDGE0_API_KEY:
        return jsonify({
            "error": "Compiler API key is not configured."
        }), 500

    try:
        response = requests.post(
            f"{JUDGE0_URL}/submissions",
            headers=JUDGE0_HEADERS,
            params={
                "base64_encoded": "false",
                "wait": "false"
            },
            json={
                "source_code": source_code,
                "language_id": LANGUAGES[language],
                "stdin": stdin
            },
            timeout=15
        )

        response.raise_for_status()

        token = response.json().get("token")

        if not token:
            return jsonify({
                "error": "Submission token missing"
            }), 502

        for _ in range(15):

            result = requests.get(
                f"{JUDGE0_URL}/submissions/{token}",
                headers=JUDGE0_HEADERS,
                params={
                    "base64_encoded": "false",
                    "fields": "stdout,stderr,compile_output,message,status,time,memory"
                },
                timeout=10
            )

            result.raise_for_status()

            output = result.json()
            status = output.get("status", {})

            if status.get("id") not in (1, 2):

                return jsonify({
                    "status": status.get("description", "Unknown"),
                    "output": output.get("stdout") or "",
                    "error": (
                        output.get("compile_output")
                        or output.get("stderr")
                        or output.get("message")
                        or ""
                    ),
                    "time": output.get("time"),
                    "memory": output.get("memory")
                })

            time.sleep(1)

        return jsonify({
            "status": "Processing timeout",
            "error": "Execution is taking longer than expected."
        }), 504

    except requests.RequestException:

        app.logger.exception("Online compiler request failed")

        return jsonify({
            "error": "Unable to connect to the compiler service."
        }), 502


# --------------------------------
# RUN APPLICATION
# --------------------------------

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )

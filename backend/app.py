
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
import requests
import time
import os

load_dotenv()

app = Flask(__name__)

CORS(app, origins=[
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "https://codesphere-frontend-wjzl.onrender.com"
])

JUDGE0_URL = os.getenv(
    "JUDGE0_API_URL",
    "https://api.onlinecompiler.io/api/judge0"
)

JUDGE0_API_KEY = os.getenv("JUDGE0_API_KEY")

JUDGE0_HEADERS = {
     "Authorization": JUDGE0_API_KEY
} if JUDGE0_API_KEY else {}

LANGUAGES = {
    "c": 50,
    "cpp": 54,
    "java": 62,
    "python": 71
}


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "message": "CodeSphere backend is running!"
    })


@app.route("/api/run", methods=["POST"])
def run_code():
    data = request.get_json(silent=True) or {}

    language = data.get("language")
    source_code = data.get("code", "")
    stdin = data.get("stdin", "")

    if language not in LANGUAGES:
        return jsonify({"error": "Unsupported language"}), 400

    if not isinstance(source_code, str) or not source_code.strip():
        return jsonify({"error": "Please enter some code"}), 400

    if len(source_code) > 20000:
        return jsonify({"error": "Code is too long"}), 400

    if not isinstance(stdin, str) or len(stdin) > 5000:
        return jsonify({"error": "Invalid program input"}), 400

    if not JUDGE0_API_KEY:
        return jsonify({"error": "Compiler API key is not configured."}), 500

    try:
        response = requests.post(
            f"{JUDGE0_URL}/submissions",
            headers=JUDGE0_HEADERS,
            params={"base64_encoded": "false", "wait": "false"},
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
            return jsonify({"error": "Submission token missing"}), 502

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

    except requests.RequestException as e:
        print("ONLINECOMPILER ERROR:", repr(e))

        return jsonify({
            "error": "Unable to connect to the compiler service."
        }), 502


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )

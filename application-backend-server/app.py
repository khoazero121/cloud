from flask import Flask, jsonify, request
import time, requests, os, json
from jose import jwt

ISSUER   = os.getenv("OIDC_ISSUER",   "http://authentication-identity-server:8080/realms/master")
AUDIENCE = os.getenv("OIDC_AUDIENCE", "myapp")
JWKS_URL = f"{ISSUER}/protocol/openid-connect/certs"
DB_HOST  = os.getenv("DB_HOST", "relational-database-server")
DB_USER  = os.getenv("DB_USER", "root")
DB_PASS  = os.getenv("DB_PASS", "root")

_JWKS = None
_TS   = 0

def get_jwks():
    global _JWKS, _TS
    now = time.time()
    if not _JWKS or now - _TS > 600:
        try:
            _JWKS = requests.get(JWKS_URL, timeout=5).json()
            _TS   = now
        except Exception:
            pass
    return _JWKS

app = Flask(__name__)

# Core endpoints

@app.get("/hello")
def hello():
    return jsonify(message="Hello from App Server!", status="ok")

@app.get("/health")
def health():
    return jsonify(status="ok", service="application-backend-server",
                   timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

# Extension 2: /student — read from JSON file

@app.get("/student")
def student():
    """Mo rong 2: Danh sach sinh vien tu students.json"""
    try:
        with open("students.json") as f:
            data = json.load(f)
        return jsonify(data)
    except Exception as e:
        return jsonify(error=str(e)), 500

# Extension 3: /students-db — read from MariaDB 

@app.get("/students-db")
def students_db():
    """Mo rong 3: Doc sinh vien tu bang studentdb.students"""
    try:
        import pymysql
        conn = pymysql.connect(
            host=DB_HOST, user=DB_USER, password=DB_PASS,
            database="studentdb", charset="utf8mb4", connect_timeout=5
        )
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SELECT id, student_id, fullname, DATE_FORMAT(dob,'%Y-%m-%d') AS dob, major FROM students ORDER BY id")
            rows = cur.fetchall()
        conn.close()
        return jsonify(rows)
    except Exception as e:
        return jsonify(error=str(e), hint="Ensure studentdb and students table exist"), 500

# Secure endpoint (OIDC token required)

@app.get("/secure")
def secure():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return jsonify(error="Missing Bearer token"), 401
    token = auth.split(" ", 1)[1]
    try:
        jwks = get_jwks()
        if not jwks:
            return jsonify(error="JWKS not available"), 503
        payload = jwt.decode(token, jwks, algorithms=["RS256"],
                             audience=AUDIENCE, issuer=ISSUER)
        return jsonify(message="Secure resource OK",
                       preferred_username=payload.get("preferred_username"))
    except Exception as e:
        return jsonify(error=str(e)), 401

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8081, debug=False)

import os, re, socket, time
import uvicorn
from fastapi import FastAPI
from urllib.parse import urlparse

START = time.time()
app = FastAPI()

@app.get("/")
def root():
    return {"probe": "dsncheck", "uptime_s": round(time.time() - START, 1)}

@app.get("/healthz")
def healthz():
    return {"status": "ok", "uptime_s": round(time.time() - START, 1)}

@app.get("/dsncheck")
def dsncheck():
    """Report the SHAPE of DAMAR_DATABASE_URL and whether it opens a session.
    Never returns the value, the password, or any part of the credential."""
    raw = os.environ.get("DAMAR_DATABASE_URL", "")
    out = {"present": bool(raw), "length": len(raw)}
    if not raw:
        out["verdict"] = "absent"
        return out
    try:
        u = urlparse(raw)
        out["scheme"] = u.scheme
        out["host"] = u.hostname
        out["port"] = u.port
        out["dbname"] = (u.path or "").lstrip("/")
        out["user_present"] = bool(u.username)
        out["password_present"] = bool(u.password)
        out["query_keys"] = sorted([k for k, _ in [p.split("=", 1) for p in (u.query or "").split("&") if p]])
    except Exception as e:
        out["parse_error"] = type(e).__name__
        return out
    t0 = time.time()
    try:
        import psycopg2
        conn = psycopg2.connect(raw, connect_timeout=12)
        cur = conn.cursor()
        cur.execute("select 1")
        cur.fetchone()
        cur.close()
        conn.close()
        out["verdict"] = "connected"
        out["seconds"] = round(time.time() - t0, 2)
    except Exception as e:
        msg = str(e)
        msg = re.sub(r"(?i)(password|pwd)\s*=\s*\S+", r"\1=<redacted>", msg)
        out["verdict"] = "failed"
        out["error_type"] = type(e).__name__
        out["error"] = msg[:400]
        out["seconds"] = round(time.time() - t0, 2)
    return out

@app.get("/egress")
def egress():
    out = {}
    for host, port in (("1.1.1.1", 443),):
        try:
            s = socket.create_connection((host, port), 6); s.close(); out["%s:%d" % (host, port)] = "open"
        except Exception as e:
            out["%s:%d" % (host, port)] = "err %r" % (e,)
    return out

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 3000)))

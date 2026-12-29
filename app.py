import os, socket, time
import uvicorn
from fastapi import FastAPI

START = time.time()
BLOB = bytearray(200 * 1024 * 1024)
for i in range(0, len(BLOB), 4096):
    BLOB[i] = 1

app = FastAPI()

@app.get("/healthz")
def healthz():
    return {"status": "ok", "uptime_s": round(time.time() - START, 1), "alloc_mb": 200}

@app.get("/egress")
def egress():
    out = {}
    for host, port in (("1.1.1.1", 443), ("1.1.1.1", 5432), ("8.8.8.8", 53)):
        t0 = time.time()
        try:
            s = socket.create_connection((host, port), 6)
            s.close()
            out["%s:%d" % (host, port)] = "open %.2fs" % (time.time() - t0)
        except Exception as e:
            out["%s:%d" % (host, port)] = "err %s" % (repr(e)[:100])
    return out

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 3000)))

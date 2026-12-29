import os, socket, shutil, time
import uvicorn
from fastapi import FastAPI

START = time.time()
BLOB = bytearray(200 * 1024 * 1024)
for i in range(0, len(BLOB), 4096):
    BLOB[i] = 1

app = FastAPI()

def read(p):
    try:
        return open(p).read().strip()
    except Exception as e:
        return "unavailable: %r" % (e,)

@app.get("/healthz")
def healthz():
    return {"status": "ok", "uptime_s": round(time.time() - START, 1), "alloc_mb": 200}

@app.get("/sysinfo")
def sysinfo():
    du = shutil.disk_usage("/")
    return {
        "disk_total_gb": round(du.total / 1e9, 2),
        "disk_free_gb": round(du.free / 1e9, 2),
        "cgroup_memory_max": read("/sys/fs/cgroup/memory.max"),
        "cgroup_memory_current": read("/sys/fs/cgroup/memory.current"),
        "cgroup_cpu_max": read("/sys/fs/cgroup/cpu.max"),
        "cgroup_pids_max": read("/sys/fs/cgroup/pids.max"),
        "meminfo_total_kb": [l for l in read("/proc/meminfo").splitlines() if l.startswith("MemTotal")],
        "cpu_count": os.cpu_count(),
        "uid": os.getuid(),
    }

@app.get("/egress")
def egress():
    out = {}
    for host, port in (("1.1.1.1", 443), ("1.1.1.1", 5432), ("1.1.1.1", 6543), ("8.8.8.8", 53), ("aws-0-eu-central-1.pooler.supabase.com", 6543), ("aws-0-eu-central-1.pooler.supabase.com", 5432)):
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

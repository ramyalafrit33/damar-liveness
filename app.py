import collections, os, shutil, socket, subprocess, threading, time
import uvicorn
from fastapi import FastAPI

# The probe's own payload. Set PROBE_ALLOC_MB=0 to measure an app without it.
ALLOC_MB = int(os.environ.get("PROBE_ALLOC_MB", "200"))
INTERVAL = int(os.environ.get("MEMWATCH_INTERVAL_S", "60"))
START = time.time()
BLOB = bytearray(ALLOC_MB * 1024 * 1024)
for i in range(0, len(BLOB), 4096):
    BLOB[i] = 1

SERIES = collections.deque(maxlen=4000)
app = FastAPI()

def read(p, d=None):
    try:
        return open(p).read().strip()
    except Exception:
        return d

def rss_kb():
    for line in (read("/proc/self/status", "") or "").splitlines():
        if line.startswith("VmRSS:"):
            try:
                return int(line.split()[1])
            except Exception:
                return None
    return None

def mb(v):
    try:
        return round(int(v) / 1048576.0, 1)
    except Exception:
        return None

def sample():
    return {
        "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "uptime_s": round(time.time() - START, 1),
        "cgroup_current_mb": mb(read("/sys/fs/cgroup/memory.current", "0")),
        "cgroup_peak_mb": mb(read("/sys/fs/cgroup/memory.peak", "0")),
        "rss_mb": round((rss_kb() or 0) / 1024.0, 1) if rss_kb() else None,
        "rss_excluding_probe_mb": round((rss_kb() or 0) / 1024.0 - ALLOC_MB, 1) if rss_kb() else None,
        "pids_current": read("/sys/fs/cgroup/pids.current"),
        "proc_count": sum(1 for p in os.listdir("/proc") if p.isdigit()),
        "probe_alloc_mb": ALLOC_MB,
    }

def loop():
    while True:
        try:
            SERIES.append(sample())
        except Exception as e:
            SERIES.append({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "error": repr(e)[:200]})
        time.sleep(INTERVAL)

threading.Thread(target=loop, daemon=True).start()

@app.get("/healthz")
def healthz():
    return {"status": "ok", "uptime_s": round(time.time() - START, 1), "alloc_mb": ALLOC_MB}

@app.get("/memwatch")
def memwatch():
    return {
        "interval_s": INTERVAL,
        "samples": len(SERIES),
        "cgroup_memory_max_mb": mb(read("/sys/fs/cgroup/memory.max", "0")),
        "series": list(SERIES),
        "now": sample(),
    }

@app.get("/memwatch.csv")
def memwatch_csv():
    rows = ["t,uptime_s,cgroup_current_mb,cgroup_peak_mb,rss_mb,rss_excl_probe_mb,pids,procs"]
    for s in SERIES:
        rows.append(",".join(str(s.get(k, "")) for k in
                             ("t", "uptime_s", "cgroup_current_mb", "cgroup_peak_mb",
                              "rss_mb", "rss_excluding_probe_mb", "pids_current", "proc_count")))
    return "\n".join(rows) + "\n"

@app.get("/sysinfo")
def sysinfo():
    du = shutil.disk_usage("/")
    return {
        "disk_total_gb": round(du.total / 1e9, 2),
        "disk_free_gb": round(du.free / 1e9, 2),
        "cgroup_memory_max": read("/sys/fs/cgroup/memory.max"),
        "cgroup_memory_current": read("/sys/fs/cgroup/memory.current"),
        "cgroup_memory_peak": read("/sys/fs/cgroup/memory.peak"),
        "cgroup_cpu_max": read("/sys/fs/cgroup/cpu.max"),
        "cgroup_pids_max": read("/sys/fs/cgroup/pids.max"),
        "cpu_count": os.cpu_count(),
        "uid": os.getuid(),
    }

@app.get("/isolation")
def isolation():
    out = {"uid": os.getuid(), "which_bwrap": shutil.which("bwrap"), "which_unshare": shutil.which("unshare")}
    out["unpriv_userns_clone"] = read("/proc/sys/kernel/unprivileged_userns_clone")
    st = read("/proc/self/status", "") or ""
    out["capeff"] = next((l.split()[-1] for l in st.splitlines() if l.startswith("CapEff")), None)
    if out["which_bwrap"]:
        p = subprocess.run("bwrap --unshare-all --die-with-parent --dev-bind / / /bin/echo bwrap-ok",
                           shell=True, capture_output=True, text=True, timeout=20)
        out["bwrap_rc"] = p.returncode
        out["bwrap_out"] = (p.stdout or "").strip()[:200]
        out["bwrap_err"] = (p.stderr or "").strip()[:300]
    return out

@app.get("/egress")
def egress():
    out = {}
    for host, port in (("1.1.1.1", 443), ("aws-0-eu-central-1.pooler.supabase.com", 6543),
                       ("aws-0-eu-central-1.pooler.supabase.com", 5432)):
        try:
            s = socket.create_connection((host, port), 6)
            s.close()
            out["%s:%d" % (host, port)] = "open"
        except Exception as e:
            out["%s:%d" % (host, port)] = "err %r" % (e,)
    return out

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 3000)))

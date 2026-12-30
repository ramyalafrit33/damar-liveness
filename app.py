import os, socket, shutil, subprocess, time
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

def run(cmd, t=15):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)
        return {"rc": p.returncode, "out": (p.stdout or "").strip()[:400], "err": (p.stderr or "").strip()[:400]}
    except Exception as e:
        return {"exc": repr(e)[:200]}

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
        "cpu_count": os.cpu_count(),
        "uid": os.getuid(),
    }

@app.get("/isolation")
def isolation():
    """Can this container give a bot a real filesystem+process boundary?"""
    out = {"uid": os.getuid(), "which_bwrap": shutil.which("bwrap"), "which_unshare": shutil.which("unshare")}
    out["unpriv_userns_clone"] = read("/proc/sys/kernel/unprivileged_userns_clone")
    out["max_user_namespaces"] = read("/proc/sys/user/max_user_namespaces")
    out["capabilities"] = read("/proc/self/status").split("CapEff")[-1][:60] if "CapEff" in read("/proc/self/status") else "?"
    # direct syscall test: unshare in a forked child so the server survives
    code = (
        "import os,sys\n"
        "pid=os.fork()\n"
        "if pid==0:\n"
        "    try:\n"
        "        os.unshare(os.CLONE_NEWUSER|os.CLONE_NEWNS|os.CLONE_NEWPID)\n"
        "        print('unshare-ok'); sys.exit(0)\n"
        "    except Exception as e:\n"
        "        print('unshare-err %r' % (e,)); sys.exit(3)\n"
        "_,st=os.waitpid(pid,0)\n"
        "print('child-exit', st>>8)\n"
    )
    out["os_unshare"] = run("python3 -c " + repr(code).replace("'", '"'))
    if out["which_bwrap"]:
        out["bwrap_true"] = run("bwrap --unshare-all --die-with-parent --dev-bind / / /bin/true; echo rc=$?")
        out["bwrap_echo"] = run("bwrap --unshare-all --die-with-parent --dev-bind / / /bin/echo bwrap-ok")
    return out

@app.get("/egress")
def egress():
    out = {}
    for host, port in (("1.1.1.1", 443), ("aws-0-eu-central-1.pooler.supabase.com", 6543)):
        try:
            s = socket.create_connection((host, port), 6); s.close()
            out["%s:%d" % (host, port)] = "open"
        except Exception as e:
            out["%s:%d" % (host, port)] = "err %r" % (e,)
    return out

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 3000)))

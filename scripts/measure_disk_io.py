import subprocess, time, json, psutil, sys

ADB = r"J:\MuMuPlayer\nx_main\adb.exe"
SERIAL = "127.0.0.1:16480"

def adb_shell(cmd):
    return subprocess.run([ADB, "-s", SERIAL, "shell", cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30).stdout.decode("utf-8", "replace")

def guest_snapshot():
    vmstat = {}
    for line in adb_shell("cat /proc/vmstat").splitlines():
        p = line.split()
        if len(p) == 2:
            vmstat[p[0]] = int(p[1])
    mem = {}
    for line in adb_shell("cat /proc/meminfo").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            nums = [x for x in v.split() if x.isdigit()]
            if nums:
                mem[k] = int(nums[0])
    disk = {}
    for line in adb_shell("cat /proc/diskstats").splitlines():
        p = line.split()
        if len(p) >= 14 and p[2] in ("sdb", "sdb2", "sdc", "sdc3"):
            # fields: major minor name reads_completed reads_merged sectors_read ms_reading writes_completed writes_merged sectors_written ms_writing
            disk[p[2]] = {
                "reads": int(p[3]), "sectors_read": int(p[5]),
                "writes": int(p[7]), "sectors_written": int(p[9]),
                "io_ms": int(p[12]),
            }
    return {"vmstat": vmstat, "mem": mem, "disk": disk}

def host_proc():
    out = {}
    for p in psutil.process_iter(["name", "pid"]):
        try:
            if p.info["name"] == "MuMuNxDevice.exe":
                io = p.io_counters()
                mi = p.memory_info()
                out = {"pid": p.info["pid"], "read_bytes": io.read_bytes, "write_bytes": io.write_bytes,
                       "other_bytes": getattr(io, "other_bytes", 0), "wset": mi.wset, "private": getattr(mi, "private", 0),
                       "cpu_s": sum(p.cpu_times()[:2])}
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return out

def host_disk():
    d = psutil.disk_io_counters(perdisk=True)
    return {k: {"read_bytes": v.read_bytes, "write_bytes": v.write_bytes, "read_count": v.read_count, "write_count": v.write_count, "read_time": v.read_time, "write_time": v.write_time} for k, v in d.items()}

dur = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
g0 = guest_snapshot(); h0 = host_proc(); d0 = host_disk()
t0 = time.time()
time.sleep(dur)
g1 = guest_snapshot(); h1 = host_proc(); d1 = host_disk()
dt = time.time() - t0

def delta(d, k):
    return d.get(k, 0)
vm0, vm1 = g0["vmstat"], g1["vmstat"]
swapin = vm1.get("pswpin", 0) - vm0.get("pswpin", 0)
swapout = vm1.get("pswpout", 0) - vm0.get("pswpout", 0)
pgpgin = vm1.get("pgpgin", 0) - vm0.get("pgpgin", 0)
pgpgout = vm1.get("pgpgout", 0) - vm0.get("pgpgout", 0)
result = {
    "duration_s": round(dt, 1),
    "host_mumu_device": {
        "read_bytes_per_s": round((h1.get("read_bytes", 0) - h0.get("read_bytes", 0)) / dt, 1),
        "write_bytes_per_s": round((h1.get("write_bytes", 0) - h0.get("write_bytes", 0)) / dt, 1),
        "cpu_percent": round((h1.get("cpu_s", 0) - h0.get("cpu_s", 0)) / dt * 100, 1),
        "wset_mb": round(h1.get("wset", 0) / 1024 / 1024, 1),
        "private_mb": round(h1.get("private", 0) / 1024 / 1024, 1),
    },
    "guest_swap": {
        "swapin_pages": swapin, "swapout_pages": swapout,
        "swapin_kb_per_s": round(swapin * 4 / dt, 1), "swapout_kb_per_s": round(swapout * 4 / dt, 1),
        "swap_used_kb": g1["mem"].get("SwapTotal", 0) - g1["mem"].get("SwapFree", 0),
        "swap_free_kb": g1["mem"].get("SwapFree", 0),
        "MemTotal_kb": g1["mem"].get("MemTotal", 0), "MemAvailable_kb": g1["mem"].get("MemAvailable", 0),
    },
    "guest_io_pages": {"pgpgin": pgpgin, "pgpgout": pgpgout, "pgpgin_kb_per_s": round(pgpgin * 4 / dt, 1), "pgpgout_kb_per_s": round(pgpgout * 4 / dt, 1)},
    "guest_disk": {},
    "host_disks": {},
}
for name in ("sdb", "sdb2", "sdc", "sdc3"):
    a = g0["disk"].get(name, {}); b = g1["disk"].get(name, {})
    result["guest_disk"][name] = {
        "read_kb_per_s": round((b.get("sectors_read", 0) - a.get("sectors_read", 0)) * 512 / dt / 1024, 1),
        "write_kb_per_s": round((b.get("sectors_written", 0) - a.get("sectors_written", 0)) * 512 / dt / 1024, 1),
        "io_util_percent": round((b.get("io_ms", 0) - a.get("io_ms", 0)) / (dt * 1000) * 100, 1),
    }
for k in d1:
    if k in ("PhysicalDrive0", "PhysicalDrive1", "PhysicalDrive2", "PhysicalDrive3", "C:", "G:", "J:") or "PhysicalDrive" in k:
        a = d0.get(k, {}); b = d1.get(k, {})
        result["host_disks"][k] = {
            "read_kb_per_s": round((b.get("read_bytes", 0) - a.get("read_bytes", 0)) / dt / 1024, 1),
            "write_kb_per_s": round((b.get("write_bytes", 0) - a.get("write_bytes", 0)) / dt / 1024, 1),
        }
print(json.dumps(result, ensure_ascii=False, indent=2))

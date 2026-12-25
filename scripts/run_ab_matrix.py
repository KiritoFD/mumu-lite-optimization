#!/usr/bin/env python
"""MAA-driven MuMu Lite A/B test runner.

Collects host/guest metrics, executes MaaCore scenarios via the official
MaaCore DLL harness, validates the expected game page from MAA callbacks,
and archives logs/screenshots per run ID.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime

import psutil
from PIL import Image

ADB = r"J:\MuMuPlayer\nx_main\adb.exe"
HARNESS = r"G:\MuMuLite\scripts\maa_core_harness.py"
RUNS_ROOT = r"G:\MuMuLite\work\runs"
ASST_LOG = r"G:\MuMuLite\maa\data\debug\asst.log"
MUMU_PROC_RE = re.compile(r"MuMuNx|CefViewWing|aria2|crashpad_handler", re.I)
GAME_PKG = "com.hypergryph.arknights"


def run(cmd, timeout=300, binary=False):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if binary:
        return p.returncode, p.stdout, p.stderr
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def adb(serial, *args, timeout=60, binary=False):
    return run([ADB, "-s", serial, *args], timeout=timeout, binary=binary)


def adb_shell(serial, cmd, timeout=60):
    rc, out, err = adb(serial, "shell", cmd, timeout=timeout)
    return out.strip()


def guest_metrics(serial):
    m = {}
    mem = adb_shell(serial, "cat /proc/meminfo")
    for line in mem.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            nums = re.findall(r"\d+", v)
            if nums:
                m[k.strip()] = int(nums[0])
    m["MemTotal_KB"] = m.get("MemTotal", 0)
    m["MemFree_KB"] = m.get("MemFree", 0)
    m["MemAvailable_KB"] = m.get("MemAvailable", 0)
    m["SwapTotal_KB"] = m.get("SwapTotal", 0)
    pids = adb_shell(serial, f"pidof {GAME_PKG}").split()
    m["game_pids"] = pids
    procs = []
    for pid in pids:
        info = adb_shell(serial, f"dumpsys meminfo {pid}", timeout=30)
        pss = re.search(r"TOTAL PSS:\s+(\d+)", info)
        rss = re.search(r"TOTAL RSS:\s+(\d+)", info)
        native = re.search(r"Native Heap\s+(\d+)", info)
        so = re.search(r"\.so mmap\s+(\d+)", info)
        procs.append({
            "pid": pid,
            "total_pss_kb": int(pss.group(1)) if pss else None,
            "total_rss_kb": int(rss.group(1)) if rss else None,
            "native_heap_kb": int(native.group(1)) if native else None,
            "so_mmap_kb": int(so.group(1)) if so else None,
        })
    m["game_procs"] = procs
    push = adb_shell(serial, f"pidof {GAME_PKG}:pushcore").split()
    m["pushcore_pids"] = push
    total = adb_shell(serial, "dumpsys meminfo")
    for key, pat in [("total_ram", r"Total RAM:\s+([\d,]+)K"), ("free_ram", r"Free RAM:\s+([\d,]+)K"),
                     ("used_ram", r"Used RAM:\s+([\d,]+)K"), ("lost_ram", r"Lost RAM:\s+([\d,]+)K")]:
        mm = re.search(pat, total)
        m[key] = int(mm.group(1).replace(",", "")) if mm else None
    df = adb_shell(serial, "df -k /data")
    lines = df.splitlines()
    if len(lines) >= 2:
        parts = lines[-1].split()
        if len(parts) >= 5:
            m["data_size_kb"] = int(parts[1])
            m["data_used_kb"] = int(parts[2])
            m["data_avail_kb"] = int(parts[3])
    m["wm_size"] = adb_shell(serial, "wm size")
    m["wm_density"] = adb_shell(serial, "wm density")
    m["uptime_s"] = adb_shell(serial, "cat /proc/uptime").split()[0] if adb_shell(serial, "cat /proc/uptime") else None
    return m


def host_metrics():
    procs = []
    for p in psutil.process_iter(["pid", "ppid", "name", "create_time"]):
        try:
            info = p.info
            name = info["name"] or ""
            if not MUMU_PROC_RE.search(name):
                continue
            mi = p.memory_info()
            procs.append({
                "name": name, "pid": info["pid"], "ppid": info["ppid"],
                "working_set_mb": round(mi.wset / 1024 / 1024, 1),
                "private_mb": round(getattr(mi, "private", 0) / 1024 / 1024, 1),
                "cpu_s": round(sum(p.cpu_times()[:2]), 1),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    group = [p for p in procs if p["name"].lower() in ("mumunxdevice.exe", "mumunxmain.exe", "mumunxservice.exe",
                                                        "mumunxsvc.exe", "cefviewwing.exe", "aria2.exe")]
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()
    return {
        "procs": procs,
        "mumu_group_count": len(group),
        "mumu_group_ws_mb": round(sum(p["working_set_mb"] for p in group), 1),
        "mumu_group_private_mb": round(sum(p["private_mb"] for p in group), 1),
        "device_ws_mb": round(sum(p["working_set_mb"] for p in group if p["name"].lower() == "mumunxdevice.exe"), 1),
        "device_private_mb": round(sum(p["private_mb"] for p in group if p["name"].lower() == "mumunxdevice.exe"), 1),
        "host_available_mb": round(vm.available / 1024 / 1024, 1),
        "host_used_mb": round((vm.total - vm.available) / 1024 / 1024, 1),
        "swap_used_mb": round(sm.used / 1024 / 1024, 1),
    }


def save_png(serial, path):
    rc, out, err = adb(serial, "exec-out", "screencap", "-p", timeout=30, binary=True)
    if rc == 0 and out:
        with open(path, "wb") as f:
            f.write(out)
        try:
            im = Image.open(path)
            return {"ok": True, "width": im.width, "height": im.height, "bytes": len(out)}
        except Exception as e:
            return {"ok": False, "error": str(e), "bytes": len(out)}
    return {"ok": False, "error": err.decode("utf-8", "replace")}


def parse_events(path):
    ev = {"events": 0, "main_screen_matches": 0, "main_screen_scores": [], "taskchain_completed": [],
          "screencap_cost": None, "fastest_screencap": None, "mumu_input_ready": None, "errors": []}
    if not os.path.exists(path):
        return ev
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                o = json.loads(line)
            except Exception:
                continue
            ev["events"] += 1
            msg, d = o.get("msg"), o.get("details", {})
            if msg == "ConnectionInfo":
                what = d.get("what")
                if what == "ScreencapCost":
                    ev["screencap_cost"] = d.get("details")
                elif what == "FastestWayToScreencap":
                    ev["fastest_screencap"] = d.get("details")
                elif what == "MuMuExtrasInputStatus":
                    ev["mumu_input_ready"] = d.get("details")
            elif msg == "SubTaskCompleted":
                dd = d.get("details", {})
                res = dd.get("result", {}) or {}
                tmpl = res.get("template", "")
                if tmpl.startswith("SwitchTheme@ToggleSettingsMenu"):
                    ev["main_screen_matches"] += 1
                    ev["main_screen_scores"].append(res.get("score"))
            elif msg == "TaskChainCompleted":
                ev["taskchain_completed"].append(d.get("taskchain"))
            elif msg in ("TaskChainError", "InternalError", "InitFailed"):
                ev["errors"].append(d)
    return ev


def crash_check(serial):
    rc, out, err = adb(serial, "logcat", "-d", "-b", "crash", "-t", "300", timeout=30)
    hits = [l for l in out.splitlines() if "arknights" in l.lower() or "FATAL" in l]
    return {"crash_lines": len(hits), "tail": hits[-10:]}


def copy_log(run_dir):
    if os.path.exists(ASST_LOG):
        try:
            shutil.copy2(ASST_LOG, os.path.join(run_dir, "asst.log"))
        except Exception:
            pass


def harness_cmd(args, address, mumu_index, extras, touch_mode, event_log, screenshot_out=None,
                screencap_count=1, task=None, start_game=False, timeout=240):
    cmd = [sys.executable, HARNESS, "--address", address, "--mumu-index", str(mumu_index),
           "--extras", extras, "--event-log", event_log, "--timeout", str(timeout)]
    if touch_mode:
        cmd += ["--touch-mode", touch_mode]
    if screenshot_out:
        cmd += ["--screenshot-out", screenshot_out, "--screencap-count", str(screencap_count)]
    if task:
        cmd += ["--task", task]
    if start_game:
        cmd += ["--start-game"]
    return cmd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--address", required=True)
    ap.add_argument("--mumu-index", type=int, required=True)
    ap.add_argument("--extras", choices=["none", "screenshot", "screenshot_touch"], default="none")
    ap.add_argument("--touch-mode", default=None)
    ap.add_argument("--scenario", choices=["screenshot_test", "cold_start", "recognize", "closedown", "soak"], required=True)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--soak-minutes", type=float, default=30.0)
    ap.add_argument("--soak-interval", type=int, default=60)
    args = ap.parse_args()

    os.makedirs(RUNS_ROOT, exist_ok=True)
    base_id = args.run_id or f"{args.variant}_{args.scenario}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    run_dir = os.path.join(RUNS_ROOT, base_id)
    os.makedirs(run_dir, exist_ok=True)
    serial = args.address

    # ensure adb connection
    adb_connect = run([ADB, "connect", serial], timeout=20)
    results = []
    for rep in range(args.repeat):
        rid = f"{base_id}_r{rep + 1}" if args.repeat > 1 else base_id
        rdir = os.path.join(RUNS_ROOT, rid) if args.repeat > 1 else run_dir
        os.makedirs(rdir, exist_ok=True)
        rec = {"run_id": rid, "variant": args.variant, "scenario": args.scenario, "address": serial,
               "mumu_index": args.mumu_index, "extras": args.extras, "touch_mode": args.touch_mode,
               "started_at": datetime.now().isoformat(timespec="seconds")}
        t0 = time.time()
        if args.scenario == "cold_start":
            adb_shell(serial, f"am force-stop {GAME_PKG}")
            adb_shell(serial, f"am force-stop {GAME_PKG}:pushcore")
            time.sleep(3)
            rec["pre_host"] = host_metrics()
            rec["pre_guest"] = guest_metrics(serial)
            save_png(serial, os.path.join(rdir, "pre.png"))
            evlog = os.path.join(rdir, "events.jsonl")
            cmd = harness_cmd(args, serial, args.mumu_index, args.extras, args.touch_mode, evlog,
                              task="StartUp", start_game=True, timeout=300)
            rc, out, err = run(cmd, timeout=330)
            rec["harness_rc"] = rc
            with open(os.path.join(rdir, "harness_stdout.txt"), "w", encoding="utf-8") as f:
                f.write(out + "\n---STDERR---\n" + err)
            mm = re.search(r"task=StartUp done=(\w+) elapsed=([\d.]+)s", out)
            rec["startup_completed"] = bool(mm and mm.group(1) == "True")
            rec["cold_start_seconds"] = float(mm.group(2)) if mm else None
            time.sleep(8)
            rec["post_host"] = host_metrics()
            rec["post_guest"] = guest_metrics(serial)
            rec["post_screenshot"] = save_png(serial, os.path.join(rdir, "post.png"))
            rec["events_summary"] = parse_events(evlog)
            rec["crash"] = crash_check(serial)
            rec["passed"] = bool(rec["startup_completed"] and rec["events_summary"]["main_screen_matches"] >= 3
                                 and rec["post_guest"].get("game_pids"))
            copy_log(rdir)
        elif args.scenario in ("screenshot_test", "recognize"):
            rec["pre_host"] = host_metrics()
            rec["pre_guest"] = guest_metrics(serial)
            evlog = os.path.join(rdir, "events.jsonl")
            cmd = harness_cmd(args, serial, args.mumu_index, args.extras, args.touch_mode, evlog,
                              screenshot_out=os.path.join(rdir, "maa_preview.png"), screencap_count=3)
            rc, out, err = run(cmd, timeout=120)
            rec["harness_rc"] = rc
            with open(os.path.join(rdir, "harness_stdout.txt"), "w", encoding="utf-8") as f:
                f.write(out + "\n---STDERR---\n" + err)
            ms = re.findall(r"screencap id=\d+ idx=\d+ size=(\d+) elapsed=(\d+)ms", out)
            rec["screencap_samples_ms"] = [int(x[1]) for x in ms]
            rec["screencap_sizes"] = [int(x[0]) for x in ms]
            if args.scenario == "recognize":
                cmd2 = harness_cmd(args, serial, args.mumu_index, args.extras, args.touch_mode,
                                   os.path.join(rdir, "events_task.jsonl"), task="StartUp", start_game=False, timeout=120)
                rc2, out2, err2 = run(cmd2, timeout=150)
                rec["recognize_rc"] = rc2
                with open(os.path.join(rdir, "harness_task_stdout.txt"), "w", encoding="utf-8") as f:
                    f.write(out2 + "\n---STDERR---\n" + err2)
                ev2 = parse_events(os.path.join(rdir, "events_task.jsonl"))
                rec["task_events_summary"] = ev2
                rec["recognize_ok"] = bool(ev2["main_screen_matches"] >= 1 and "StartUp" in ev2["taskchain_completed"])
            rec["adb_screenshot"] = save_png(serial, os.path.join(rdir, "adb_post.png"))
            rec["post_host"] = host_metrics()
            rec["post_guest"] = guest_metrics(serial)
            rec["events_summary"] = parse_events(evlog)
            rec["passed"] = bool(rc == 0 and all(s > 0 for s in rec["screencap_sizes"])
                                 and rec["adb_screenshot"].get("width") == 2560 and rec["adb_screenshot"].get("height") == 1440
                                 and rec.get("recognize_ok", True))
            copy_log(rdir)
        elif args.scenario == "closedown":
            rec["pre_guest"] = guest_metrics(serial)
            evlog = os.path.join(rdir, "events.jsonl")
            cmd = harness_cmd(args, serial, args.mumu_index, args.extras, args.touch_mode, evlog,
                              task="CloseDown", timeout=120)
            rc, out, err = run(cmd, timeout=150)
            rec["harness_rc"] = rc
            with open(os.path.join(rdir, "harness_stdout.txt"), "w", encoding="utf-8") as f:
                f.write(out + "\n---STDERR---\n" + err)
            time.sleep(3)
            rec["post_guest"] = guest_metrics(serial)
            rec["passed"] = bool(not rec["post_guest"].get("game_pids"))
            copy_log(rdir)
        elif args.scenario == "soak":
            rec["soak"] = True
            rows = []
            end = time.time() + args.soak_minutes * 60
            i = 0
            while time.time() < end:
                i += 1
                iter_dir = os.path.join(rdir, f"iter_{i:03d}")
                os.makedirs(iter_dir, exist_ok=True)
                evlog = os.path.join(iter_dir, "events.jsonl")
                cmd = harness_cmd(args, serial, args.mumu_index, args.extras, args.touch_mode, evlog,
                                  screenshot_out=os.path.join(iter_dir, "preview.png"), screencap_count=3)
                rc, out, err = run(cmd, timeout=120)
                ev = parse_events(evlog)
                gm = guest_metrics(serial)
                hm = host_metrics()
                row = {"iter": i, "ts": datetime.now().isoformat(timespec="seconds"),
                       "screencap_ok": rc == 0, "screencap_cost": ev["screencap_cost"],
                       "game_pids": gm.get("game_pids"), "game_pss_kb": [p["total_pss_kb"] for p in gm.get("game_procs", [])],
                       "mem_available_kb": gm.get("MemAvailable_KB"), "mem_free_kb": gm.get("MemFree_KB"),
                       "mumu_group_ws_mb": hm["mumu_group_ws_mb"], "mumu_group_private_mb": hm["mumu_group_private_mb"],
                       "host_available_mb": hm["host_available_mb"]}
                rows.append(row)
                with open(os.path.join(rdir, "soak_metrics.csv"), "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.DictWriter(f, fieldnames=list(row.keys()))
                    w.writeheader()
                    w.writerows(rows)
                if not gm.get("game_pids"):
                    break
                time.sleep(args.soak_interval)
            rec["soak_iterations"] = len(rows)
            rec["crash"] = crash_check(serial)
            rec["passed"] = bool(rows and all(r["screencap_ok"] and r["game_pids"] for r in rows) and rec["crash"]["crash_lines"] == 0)
            copy_log(rdir)
        rec["elapsed_s"] = round(time.time() - t0, 1)
        rec["finished_at"] = datetime.now().isoformat(timespec="seconds")
        with open(os.path.join(rdir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
        results.append(rec)
        print(json.dumps({k: rec.get(k) for k in ("run_id", "variant", "scenario", "passed", "cold_start_seconds",
                                                  "screencap_samples_ms", "recognize_ok", "elapsed_s")}, ensure_ascii=False))
    summary_path = os.path.join(RUNS_ROOT, "summary.jsonl")
    with open(summary_path, "a", encoding="utf-8") as f:
        for rec in results:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()

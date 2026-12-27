#!/usr/bin/env python
"""Minimal MaaCore C-API harness for MuMu screenshot/touch enhancement A/B tests.

Uses the official MaaCore DLL shipped with MAA v6.23.5. This exists because
maa-cli v0.7.9 does not expose AsstSetConnectionExtras (MuMu Extras), while the
official GUI does not provide scriptable task execution/screenshot capture.
"""
import argparse
import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes

MAA_ROOT = r"G:\MuMuLite\maa\data"
LIB_DIR = os.path.join(MAA_ROOT, "lib")
ADB_PATH = r"J:\MuMuPlayer\nx_main\adb.exe"

os.add_dll_directory(LIB_DIR)
os.environ["PATH"] = LIB_DIR + os.pathsep + os.environ.get("PATH", "")

core = ctypes.CDLL(os.path.join(LIB_DIR, "MaaCore.dll"))

CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_int32, ctypes.c_char_p, ctypes.c_void_p)

core.AsstSetUserDir.argtypes = [ctypes.c_char_p]
core.AsstSetUserDir.restype = ctypes.c_uint8
core.AsstLoadResource.argtypes = [ctypes.c_char_p]
core.AsstLoadResource.restype = ctypes.c_uint8
core.AsstCreateEx.argtypes = [CALLBACK, ctypes.c_void_p]
core.AsstCreateEx.restype = ctypes.c_void_p
core.AsstDestroy.argtypes = [ctypes.c_void_p]
core.AsstDestroy.restype = None
core.AsstSetConnectionExtras.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
core.AsstSetConnectionExtras.restype = None
core.AsstSetInstanceOption.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.c_char_p]
core.AsstSetInstanceOption.restype = ctypes.c_uint8
core.AsstAsyncConnect.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint8]
core.AsstAsyncConnect.restype = ctypes.c_int32
core.AsstConnected.argtypes = [ctypes.c_void_p]
core.AsstConnected.restype = ctypes.c_uint8
core.AsstAsyncScreencap.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
core.AsstAsyncScreencap.restype = ctypes.c_int32
core.AsstGetImage.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64]
core.AsstGetImage.restype = ctypes.c_uint64
core.AsstAppendTask.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
core.AsstAppendTask.restype = ctypes.c_int32
core.AsstStart.argtypes = [ctypes.c_void_p]
core.AsstStart.restype = ctypes.c_uint8
core.AsstStop.argtypes = [ctypes.c_void_p]
core.AsstStop.restype = ctypes.c_uint8
core.AsstRunning.argtypes = [ctypes.c_void_p]
core.AsstRunning.restype = ctypes.c_uint8
core.AsstGetVersion.argtypes = []
core.AsstGetVersion.restype = ctypes.c_char_p
core.AsstSetStaticOption.argtypes = [ctypes.c_int32, ctypes.c_char_p]
core.AsstSetStaticOption.restype = ctypes.c_uint8

MSG_NAMES = {
    0: "InternalError", 1: "InitFailed", 2: "ConnectionInfo", 3: "AllTasksCompleted",
    4: "AsyncCallInfo", 5: "Destroyed", 10000: "TaskChainError", 10001: "TaskChainStart",
    10002: "TaskChainCompleted", 10003: "TaskChainExtraInfo", 10004: "TaskChainStopped",
    20000: "SubTaskError", 20001: "SubTaskStart", 20002: "SubTaskCompleted",
    20003: "SubTaskExtraInfo", 20004: "SubTaskStopped", 30000: "ReportRequest",
}


class Harness:
    def __init__(self, log_path):
        self.events = []
        self.lock = threading.Lock()
        self.log_file = open(log_path, "w", encoding="utf-8")
        self.connected_evt = threading.Event()
        self.connect_ok = None
        self.all_done_evt = threading.Event()
        self.screencap_evt = threading.Event()
        self.screencap_result = None
        self.task_results = []
        self._cb = CALLBACK(self._on_msg)

    def _log(self, obj):
        line = json.dumps(obj, ensure_ascii=False)
        with self.lock:
            self.log_file.write(line + "\n")
            self.log_file.flush()

    def _on_msg(self, msg, details, arg):
        try:
            txt = details.decode("utf-8", "replace") if details else "{}"
            data = json.loads(txt)
        except Exception:
            data = {"raw": details.decode("utf-8", "replace") if details else ""}
        name = MSG_NAMES.get(msg, str(msg))
        self._log({"t": round(time.time(), 3), "msg": name, "details": data})
        if msg == 2:  # ConnectionInfo
            what = data.get("what")
            if what == "Connected":
                self.connect_ok = True
                self.connected_evt.set()
            elif what == "ConnectFailed":
                self.connect_ok = False
                self.connected_evt.set()
        elif msg == 4:  # AsyncCallInfo
            if "Screencap" in str(data.get("what", "")) or "screencap" in str(data.get("what", "")):
                self.screencap_result = data
                self.screencap_evt.set()
        elif msg == 3:
            self.all_done_evt.set()
        elif msg == 10002:
            self.task_results.append({"taskchain": data.get("taskchain"), "status": "completed"})
        elif msg == 10000:
            self.task_results.append({"taskchain": data.get("taskchain"), "status": "error"})

    def init(self, extras_name=None, extras_json=None, gpu_ocr=None, cpu_ocr=False):
        ok_user = core.AsstSetUserDir(MAA_ROOT.encode("utf-8"))
        if gpu_ocr:
            ok_opt = core.AsstSetStaticOption(2, gpu_ocr.encode("utf-8"))
            print(f"static_option gpu_ocr={gpu_ocr} ok={ok_opt}")
        elif cpu_ocr:
            ok_opt = core.AsstSetStaticOption(1, b"")
            print(f"static_option cpu_ocr ok={ok_opt}")
        ok_res = core.AsstLoadResource(MAA_ROOT.encode("utf-8"))
        print(f"set_user_dir={ok_user} load_resource={ok_res} version={core.AsstGetVersion().decode()}")
        if extras_name and extras_json:
            core.AsstSetConnectionExtras(extras_name.encode("utf-8"), extras_json.encode("utf-8"))
            print(f"connection_extras[{extras_name}]={extras_json}")
        self.handle = core.AsstCreateEx(self._cb, None)
        if not self.handle:
            raise RuntimeError("AsstCreateEx failed")

    def connect(self, address, config, touch_mode, client_type="Official", timeout=30):
        core.AsstSetInstanceOption(self.handle, 2, touch_mode.encode("utf-8"))
        core.AsstSetInstanceOption(self.handle, 3, b"0")
        core.AsstSetInstanceOption(self.handle, 4, b"0")
        core.AsstSetInstanceOption(self.handle, 6, client_type.encode("utf-8"))
        t0 = time.time()
        call_id = core.AsstAsyncConnect(self.handle, ADB_PATH.encode("utf-8"), address.encode("utf-8"),
                                        config.encode("utf-8"), 1)
        self.connected_evt.wait(timeout)
        dt = time.time() - t0
        print(f"async_connect id={call_id} ok={self.connect_ok} elapsed={dt:.2f}s")
        return bool(self.connect_ok)

    def screencap(self, out_path, timeout=15, count=1):
        results = []
        for i in range(count):
            self.screencap_evt.clear()
            t0 = time.time()
            call_id = core.AsstAsyncScreencap(self.handle, 1)
            self.screencap_evt.wait(timeout)
            dt = time.time() - t0
            buf = ctypes.create_string_buffer(64 * 1024 * 1024)
            size = core.AsstGetImage(self.handle, buf, len(buf))
            data = buf.raw[:size] if size else b""
            path_i = out_path
            if out_path and count > 1:
                root, ext = os.path.splitext(out_path)
                path_i = f"{root}_{i + 1}{ext}"
            if path_i and data:
                with open(path_i, "wb") as f:
                    f.write(data)
            print(f"screencap id={call_id} idx={i + 1} size={size} elapsed={dt*1000:.0f}ms out={path_i}")
            results.append((size, dt))
        if count > 1:
            avg = sum(r[1] for r in results) / len(results) * 1000
            print(f"screencap_summary count={count} avg_ms={avg:.0f} min_ms={min(r[1] for r in results)*1000:.0f} max_ms={max(r[1] for r in results)*1000:.0f}")
        return results[0] if count == 1 else results

    def run_task(self, task_type, params, timeout=300):
        self.all_done_evt.clear()
        self.task_results.clear()
        tid = core.AsstAppendTask(self.handle, task_type.encode("utf-8"),
                                  json.dumps(params, ensure_ascii=False).encode("utf-8"))
        t0 = time.time()
        ok = core.AsstStart(self.handle)
        print(f"task={task_type} id={tid} start={ok}")
        if not ok:
            return False
        self.all_done_evt.wait(timeout)
        dt = time.time() - t0
        print(f"task={task_type} done={self.all_done_evt.is_set()} elapsed={dt:.2f}s results={self.task_results}")
        return self.all_done_evt.is_set() and any(r["status"] == "completed" for r in self.task_results)

    def close(self):
        try:
            if self.handle:
                core.AsstDestroy(self.handle)
        finally:
            self.log_file.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--address", default="127.0.0.1:16448")
    ap.add_argument("--mumu-index", type=int, default=2)
    ap.add_argument("--mumu-path", default=r"J:\MuMuPlayer")
    ap.add_argument("--extras", choices=["none", "screenshot", "screenshot_touch"], default="none")
    ap.add_argument("--touch-mode", default=None)
    ap.add_argument("--screenshot-out", default=None)
    ap.add_argument("--screencap-count", type=int, default=1)
    ap.add_argument("--task", default=None, help="StartUp|CloseDown")
    ap.add_argument("--start-game", action="store_true")
    ap.add_argument("--event-log", default=r"G:\MuMuLite\work\maa_harness_events.jsonl")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--gpu-ocr", default=None, help="e.g. directml:0, webgpu:0, 0")
    ap.add_argument("--cpu-ocr", action="store_true")
    args = ap.parse_args()

    extras_name = None
    extras_json = None
    if args.extras != "none":
        extras = {"path": args.mumu_path, "index": args.mumu_index,
                  "touch": args.extras == "screenshot_touch", "client_type": "Official"}
        extras_name = "MuMuEmulator12"
        extras_json = json.dumps(extras)
    touch_mode = args.touch_mode
    if not touch_mode:
        touch_mode = "MumuExtras" if args.extras == "screenshot_touch" else "maatouch"

    h = Harness(args.event_log)
    try:
        h.init(extras_name, extras_json, gpu_ocr=args.gpu_ocr, cpu_ocr=args.cpu_ocr)
        if not h.connect(args.address, "MuMuEmulator12", touch_mode):
            return 2
        if args.screenshot_out:
            h.screencap(args.screenshot_out, count=args.screencap_count)
        if args.task == "StartUp":
            ok = h.run_task("StartUp", {"client_type": "Official", "start_game_enabled": bool(args.start_game)}, args.timeout)
            return 0 if ok else 3
        if args.task == "CloseDown":
            ok = h.run_task("CloseDown", {"client_type": "Official"}, args.timeout)
            return 0 if ok else 3
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())

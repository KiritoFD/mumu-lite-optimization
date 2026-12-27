#!/usr/bin/env python
"""Benchmark MaaCore OCR (AsstEvalOcr) on CPU vs DirectML / WebGPU.

Uses official MaaCore.dll C API and the bundled PaddleOCR / PaddleCharOCR ONNX models.
"""
import argparse, ctypes, json, os, sys, threading, time

MAA_ROOT = r"G:\MuMuLite\maa\data"
LIB_DIR = os.path.join(MAA_ROOT, "lib")
os.add_dll_directory(LIB_DIR)
os.environ["PATH"] = LIB_DIR + os.pathsep + os.environ.get("PATH", "")
core = ctypes.CDLL(os.path.join(LIB_DIR, "MaaCore.dll"))
CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_int32, ctypes.c_char_p, ctypes.c_void_p)
core.AsstSetUserDir.argtypes = [ctypes.c_char_p]; core.AsstSetUserDir.restype = ctypes.c_uint8
core.AsstLoadResource.argtypes = [ctypes.c_char_p]; core.AsstLoadResource.restype = ctypes.c_uint8
core.AsstSetStaticOption.argtypes = [ctypes.c_int32, ctypes.c_char_p]; core.AsstSetStaticOption.restype = ctypes.c_uint8
core.AsstEvalOcr.argtypes = [ctypes.c_char_p, CALLBACK, ctypes.c_void_p]; core.AsstEvalOcr.restype = ctypes.c_uint8

def run(backend, images, repeats):
    events = []
    def cb(msg, details, arg):
        try:
            d = json.loads(details.decode("utf-8", "replace")) if details else {}
        except Exception:
            d = {}
        events.append((msg, d))
    cb_c = CALLBACK(cb)
    # static option must be set before resource load / session creation
    if backend == "cpu":
        ok = core.AsstSetStaticOption(1, b"")
    else:
        ok = core.AsstSetStaticOption(2, backend.encode())
    print(f"[{backend}] set_static_option={ok}")
    u = core.AsstSetUserDir(MAA_ROOT.encode()); r = core.AsstLoadResource(MAA_ROOT.encode())
    print(f"[{backend}] user_dir={u} load_resource={r}")
    cases = []
    for img in images:
        for i in range(repeats):
            cases.append({"id": f"{os.path.basename(img)}#{i+1}", "image": img.replace("\\", "/")})
    req = {"resource_dir": os.path.join(MAA_ROOT, "resource").replace("\\", "/"), "cases": cases}
    t0 = time.time()
    ok = core.AsstEvalOcr(json.dumps(req, ensure_ascii=False).encode("utf-8"), cb_c, None)
    dt = time.time() - t0
    items = [d["details"] for m, d in events if d.get("what") == "OcrEvalItem"]
    summary = next((d["details"] for m, d in events if d.get("what") == "OcrEvalSummary"), None)
    print(f"[{backend}] AsstEvalOcr ok={ok} total_wall={dt:.2f}s summary={json.dumps(summary, ensure_ascii=False)}")
    for it in items:
        texts = [x.get("text", "") for x in it.get("results", [])]
        print(f"  {it['id']}: ok={it['ok']} elapsed={it['elapsed_ms']}ms backend={it['active_backend']} fell_back={it['fell_back_to_cpu']} reason={it.get('fallback_reason','')!r} n={len(texts)} sample={texts[:4]} err={it.get('error','')}")
    return {"backend": backend, "ok": ok, "wall_s": dt, "summary": summary, "items": items}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="cpu")
    ap.add_argument("--images", nargs="+", default=[r"G:\MuMuLite\work\baseline\clone2_main_after_touch.png"])
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    res = run(args.backend, args.images, args.repeats)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)

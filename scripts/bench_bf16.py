import argparse, json, os, sys, time, statistics

ap = argparse.ArgumentParser()
ap.add_argument("--runtime", choices=["cpu", "dml"], required=True)
ap.add_argument("--device-id", type=int, default=0)
ap.add_argument("--models", default="all")
ap.add_argument("--runs", type=int, default=15)
ap.add_argument("--out", default="")
args = ap.parse_args()
if args.runtime == "dml":
    sys.path.insert(0, r"G:\MuMuLite\work\ort_dml")
import numpy as np, onnxruntime as ort

ROOT = r"G:\MuMuLite\maa\data\resource"
BF16 = r"G:\MuMuLite\work\bf16"
MODELS = {
    "PaddleOCR_det": (r"PaddleOCR\det\inference.onnx", (1, 3, 640, 640)),
    "PaddleOCR_rec": (r"PaddleOCR\rec\inference.onnx", (1, 3, 48, 320)),
    "PaddleCharOCR_rec": (r"PaddleCharOCR\rec\inference.onnx", (1, 3, 48, 320)),
    "operators_det": (r"onnx\operators_det.onnx", (1, 3, 640, 640)),
    "skill_ready_cls": (r"onnx\skill_ready_cls.onnx", (1, 3, 64, 64)),
    "deploy_direction_cls": (r"onnx\deploy_direction_cls.onnx", (1, 3, 96, 96)),
    "BlackFlow_corridor_net": (r"onnx\BlackFlow_corridor_net.onnx", (1, 3, 40, 160)),
}
so = ort.SessionOptions()
so.intra_op_num_threads = 4
so.inter_op_num_threads = 1
so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
so.log_severity_level = 3
if args.runtime == "cpu":
    providers = ["CPUExecutionProvider"]; provider_options = None
else:
    providers = ["DmlExecutionProvider", "CPUExecutionProvider"]; provider_options = [{"device_id": args.device_id}, {}]

def bench(path, shape, runs):
    sess = ort.InferenceSession(path, sess_options=so, providers=providers, provider_options=provider_options)
    inp = sess.get_inputs()[0]
    x = (np.random.default_rng(1).random(shape, dtype=np.float32) - 0.5).astype(np.float32)
    for _ in range(3):
        y = sess.run(None, {inp.name: x})
    ts = []
    for _ in range(runs):
        t0 = time.perf_counter(); y = sess.run(None, {inp.name: x}); ts.append((time.perf_counter() - t0) * 1000)
    return y[0].astype(np.float32), statistics.median(ts), min(ts), sess.get_providers()

rows = []
names = list(MODELS) if args.models == "all" else args.models.split(",")
for name in names:
    rel, shape = MODELS[name]
    src = os.path.join(ROOT, rel); bf = os.path.join(BF16, name + "_bf16.onnx")
    row = {"runtime": args.runtime, "device_id": args.device_id, "model": name}
    try:
        y32, med32, min32, p32 = bench(src, shape, args.runs)
        row.update({"fp32_ms": round(med32, 3), "fp32_providers": p32})
    except Exception as e:
        row["fp32_error"] = repr(e)[:240]
        rows.append(row); print(json.dumps(row, ensure_ascii=False)); continue
    try:
        ybf, medbf, minbf, pbf = bench(bf, shape, args.runs)
        a = y32.ravel(); b = ybf.ravel()
        cos = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
        row.update({"bf16_ms": round(medbf, 3), "bf16_min": round(minbf, 3), "bf16_cosine": round(cos, 5),
                    "bf16_max_abs": round(float(np.max(np.abs(a - b))), 4),
                    "bf16_speedup": round(med32 / medbf, 2) if medbf > 0 else None, "bf16_providers": pbf})
    except Exception as e:
        row["bf16_error"] = repr(e)[:300]
    rows.append(row); print(json.dumps(row, ensure_ascii=False))
if args.out:
    json.dump(rows, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

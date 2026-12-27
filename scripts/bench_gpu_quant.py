import argparse, json, os, sys, time, statistics

ap = argparse.ArgumentParser()
ap.add_argument("--runtime", choices=["cpu", "cuda", "dml"], required=True)
ap.add_argument("--device-id", type=int, default=0)
ap.add_argument("--models", default="all")
ap.add_argument("--runs", type=int, default=20)
ap.add_argument("--out", default="")
args = ap.parse_args()

if args.runtime == "dml":
    sys.path.insert(0, r"G:\MuMuLite\work\ort_dml")
import numpy as np
import onnxruntime as ort

ROOT = r"G:\MuMuLite\maa\data\resource"
QDQ = r"G:\MuMuLite\work\quant_qdq"
DYN = r"G:\MuMuLite\work\quant"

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
    providers = ["CPUExecutionProvider"]
    provider_options = None
elif args.runtime == "cuda":
    providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    provider_options = [{"device_id": args.device_id}, {}]
else:
    providers = ["DmlExecutionProvider", "CPUExecutionProvider"]
    provider_options = [{"device_id": args.device_id}, {}]

def make_sess(path):
    return ort.InferenceSession(path, sess_options=so, providers=providers, provider_options=provider_options)

def bench(path, shape, runs):
    sess = make_sess(path)
    inp = sess.get_inputs()[0]
    x = (np.random.default_rng(1).random(shape, dtype=np.float32) - 0.5).astype(np.float32)
    for _ in range(5):
        y = sess.run(None, {inp.name: x})
    ts = []
    for _ in range(runs):
        t0 = time.perf_counter(); y = sess.run(None, {inp.name: x}); ts.append((time.perf_counter() - t0) * 1000)
    return sess, x, y[0].astype(np.float32), statistics.median(ts), min(ts), sess.get_providers()

rows = []
names = list(MODELS) if args.models == "all" else args.models.split(",")
for name in names:
    rel, shape = MODELS[name]
    src = os.path.join(ROOT, rel)
    qdq = os.path.join(QDQ, name + "_qdq_int8.onnx")
    dyn = os.path.join(DYN, name + "_int8.onnx")
    row = {"runtime": args.runtime, "device_id": args.device_id, "model": name}
    try:
        _, x, y32, med32, min32, provs = bench(src, shape, args.runs)
        row.update({"fp32_ms": round(med32, 3), "fp32_min": round(min32, 3), "fp32_providers": provs})
    except Exception as e:
        row["fp32_error"] = repr(e)[:240]
        rows.append(row); print(json.dumps(row, ensure_ascii=False)); continue
    for tag, path in (("qdq", qdq), ("dyn", dyn)):
        if not os.path.exists(path):
            continue
        try:
            _, _, yq, medq, minq, provsq = bench(path, shape, args.runs)
            a = y32.ravel(); b = yq.ravel()
            cos = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
            row[f"{tag}_ms"] = round(medq, 3)
            row[f"{tag}_min"] = round(minq, 3)
            row[f"{tag}_cosine"] = round(cos, 5)
            row[f"{tag}_max_abs"] = round(float(np.max(np.abs(a - b))), 4)
            row[f"{tag}_speedup"] = round(med32 / medq, 2) if medq > 0 else None
            row[f"{tag}_providers"] = provsq
        except Exception as e:
            row[f"{tag}_error"] = repr(e)[:240]
    rows.append(row)
    print(json.dumps(row, ensure_ascii=False))

if args.out:
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

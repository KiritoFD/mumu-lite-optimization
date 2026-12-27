import os, time, json, statistics, copy
import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.quantization import quantize_dynamic, QuantType

ROOT = r"G:\MuMuLite\maa\data\resource"
OUT = r"G:\MuMuLite\work\quant"
os.makedirs(OUT, exist_ok=True)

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

def bench(path, shape, runs=20):
    sess = ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    x = np.random.randn(*shape).astype(np.float32)
    for _ in range(5):
        y = sess.run(None, {inp.name: x})
    ts = []
    for _ in range(runs):
        t0 = time.perf_counter(); y = sess.run(None, {inp.name: x}); ts.append((time.perf_counter() - t0) * 1000)
    return sess, x, y, statistics.median(ts), min(ts)

rows = []
for name, (rel, shape) in MODELS.items():
    src = os.path.join(ROOT, rel)
    dst = os.path.join(OUT, name + "_int8.onnx")
    row = {"model": name, "fp32_bytes": os.path.getsize(src)}
    try:
        sess32, x, y32, med32, min32 = bench(src, shape)
        row.update({"fp32_ms_median": round(med32, 2), "fp32_ms_min": round(min32, 2)})
        try:
            quantize_dynamic(src, dst, weight_type=QuantType.QInt8)
            row["int8_bytes"] = os.path.getsize(dst)
            sess8, x, y8, med8, min8 = bench(dst, shape)
            row.update({"int8_ms_median": round(med8, 2), "int8_ms_min": round(min8, 2)})
            # output comparison
            a = y32[0].astype(np.float32).ravel(); b = y8[0].astype(np.float32).ravel()
            cos = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
            row["cosine"] = round(cos, 5)
            row["max_abs_diff"] = round(float(np.max(np.abs(a - b))), 4)
            row["speedup"] = round(med32 / med8, 2) if med8 > 0 else None
        except Exception as e:
            row["quant_error"] = repr(e)[:200]
    except Exception as e:
        row["error"] = repr(e)[:200]
    rows.append(row)
    print(json.dumps(row, ensure_ascii=False))

with open(r"G:\MuMuLite\work\onnx_quant_bench.json", "w", encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=2)

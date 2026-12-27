import sys, os, time, statistics, json
sys.path.insert(0, r"G:\MuMuLite\work\ort_dml")
import onnxruntime as ort, numpy as np
ROOT = r"G:\MuMuLite\maa\data\resource"; FP = r"G:\MuMuLite\work\fp16"
models = {
    "PaddleOCR_det": (r"PaddleOCR\det\inference.onnx", (1, 3, 640, 640)),
    "PaddleOCR_rec": (r"PaddleOCR\rec\inference.onnx", (1, 3, 48, 320)),
    "PaddleCharOCR_rec": (r"PaddleCharOCR\rec\inference.onnx", (1, 3, 48, 320)),
    "operators_det": (r"onnx\operators_det.onnx", (1, 3, 640, 640)),
    "skill_ready_cls": (r"onnx\skill_ready_cls.onnx", (1, 3, 64, 64)),
    "deploy_direction_cls": (r"onnx\deploy_direction_cls.onnx", (1, 3, 96, 96)),
    "BlackFlow_corridor_net": (r"onnx\BlackFlow_corridor_net.onnx", (1, 3, 40, 160)),
}
so = ort.SessionOptions(); so.log_severity_level = 3; so.intra_op_num_threads = 4
def bench(p, shape):
    s = ort.InferenceSession(p, sess_options=so, providers=["DmlExecutionProvider", "CPUExecutionProvider"], provider_options=[{"device_id": 0}, {}])
    x = np.random.default_rng(1).random(shape, dtype=np.float32).astype(np.float32)
    for _ in range(3):
        y = s.run(None, {s.get_inputs()[0].name: x})
    ts = []
    for _ in range(10):
        t0 = time.perf_counter(); y = s.run(None, {s.get_inputs()[0].name: x}); ts.append((time.perf_counter() - t0) * 1000)
    return y[0].astype(np.float32), statistics.median(ts), s.get_providers()
for n, (rel, shape) in models.items():
    p16 = os.path.join(FP, n + "_fp16.onnx")
    if not os.path.exists(p16):
        continue
    try:
        y32, m32, p32 = bench(os.path.join(ROOT, rel), shape)
        y16, m16, p16p = bench(p16, shape)
        a = y32.ravel(); b = y16.ravel()
        cos = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
        print(json.dumps({"model": n, "fp32_ms": round(m32, 2), "fp16_ms": round(m16, 2), "speedup": round(m32 / m16, 2), "cos": round(cos, 5), "fp16_providers": p16p}), flush=True)
    except Exception as e:
        print(json.dumps({"model": n, "error": repr(e)[:260]}), flush=True)

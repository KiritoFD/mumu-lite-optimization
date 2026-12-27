import argparse, json, os, subprocess, sys, time

ap = argparse.ArgumentParser()
ap.add_argument("--runtime", choices=["cpu", "dml"], required=True)
ap.add_argument("--device-id", type=int, default=0)
ap.add_argument("--variant", choices=["fp32", "qdq", "dyn"], default="fp32")
ap.add_argument("--models", default="all")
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
PID = os.getpid()

def gpu_mem():
    ps = r'''$s = Get-Counter '\GPU Process Memory(*)\Dedicated Usage','\GPU Process Memory(*)\Shared Usage' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty CounterSamples
foreach($x in $s){ if($x.InstanceName -match '^pid_PID_'){ $m=[regex]::Match($x.InstanceName,'luid_0x[0-9a-f]+_0x[0-9a-f]+'); $k=$m.Value; if($x.Path -match 'Dedicated'){ Write-Output "$k,D,$([math]::Round($x.CookedValue/1MB,1))" } else { Write-Output "$k,S,$([math]::Round($x.CookedValue/1MB,1))" } } }'''.replace("PID", str(PID))
    p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30)
    out = {}
    for line in p.stdout.splitlines():
        parts = line.strip().split(",")
        if len(parts) == 3:
            k, kind, val = parts
            out.setdefault(k, {"D": 0.0, "S": 0.0})[kind] = float(val)
    return out

so = ort.SessionOptions()
so.intra_op_num_threads = 4
so.inter_op_num_threads = 1
so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
so.log_severity_level = 3
if args.runtime == "cpu":
    providers = ["CPUExecutionProvider"]; provider_options = None
else:
    providers = ["DmlExecutionProvider", "CPUExecutionProvider"]; provider_options = [{"device_id": args.device_id}, {}]

def model_path(name):
    rel, _ = MODELS[name]
    if args.variant == "fp32":
        return os.path.join(ROOT, rel)
    if args.variant == "qdq":
        return os.path.join(QDQ, name + "_qdq_int8.onnx")
    return os.path.join(DYN, name + "_int8.onnx")

names = list(MODELS) if args.models == "all" else args.models.split(",")
base = gpu_mem()
rows = []
sessions = []
cum = {}
print(json.dumps({"event": "baseline", "pid": PID, "mem": base}, ensure_ascii=False))
for name in names:
    path = model_path(name)
    shape = MODELS[name][1]
    row = {"model": name, "variant": args.variant, "runtime": args.runtime, "device_id": args.device_id, "path": path}
    try:
        sess = ort.InferenceSession(path, sess_options=so, providers=providers, provider_options=provider_options)
        x = np.random.default_rng(1).random(shape, dtype=np.float32).astype(np.float32)
        for _ in range(5):
            sess.run(None, {sess.get_inputs()[0].name: x})
        sessions.append(sess)
        time.sleep(1.0)
        mem = gpu_mem()
        row["mem_after"] = mem
        row["providers"] = sess.get_providers()
        # deltas vs baseline
        for luid in set(list(mem.keys()) + list(base.keys())):
            d = mem.get(luid, {"D": 0, "S": 0})["D"] - base.get(luid, {"D": 0, "S": 0})["D"]
            s = mem.get(luid, {"D": 0, "S": 0})["S"] - base.get(luid, {"D": 0, "S": 0})["S"]
            if abs(d) > 1 or abs(s) > 1:
                row[f"delta_D_{luid}"] = round(d, 1)
                row[f"delta_S_{luid}"] = round(s, 1)
        row["ok"] = True
    except Exception as e:
        row["ok"] = False
        row["error"] = repr(e)[:240]
    rows.append(row)
    print(json.dumps(row, ensure_ascii=False))

time.sleep(1.0)
final = gpu_mem()
res = {"runtime": args.runtime, "device_id": args.device_id, "variant": args.variant, "pid": PID, "baseline": base, "final": final, "rows": rows}
print(json.dumps({"event": "final", "mem": final}, ensure_ascii=False))
if args.out:
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)

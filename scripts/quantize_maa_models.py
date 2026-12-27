import os, sys, json, glob
import numpy as np
import cv2
from onnxruntime.quantization import quantize_static, CalibrationDataReader, CalibrationMethod, QuantFormat, QuantType

ROOT = r"G:\MuMuLite\maa\data\resource"
OUT = r"G:\MuMuLite\work\quant_qdq"
os.makedirs(OUT, exist_ok=True)
IMAGES = [
    r"G:\MuMuLite\work\baseline\clone2_main_after_touch.png",
    r"G:\MuMuLite\work\baseline\screen_baseline.png",
    r"G:\MuMuLite\work\baseline\screen_after_startup2.png",
    r"G:\MuMuLite\work\runs\B3_candidate_3GB_final_startup\post.png",
]

MODELS = {
    "PaddleOCR_det": (r"PaddleOCR\det\inference.onnx", (640, 640), "ocr_det"),
    "PaddleOCR_rec": (r"PaddleOCR\rec\inference.onnx", (48, 320), "ocr_rec"),
    "PaddleCharOCR_rec": (r"PaddleCharOCR\rec\inference.onnx", (48, 320), "ocr_rec"),
    "operators_det": (r"onnx\operators_det.onnx", (640, 640), "yolo"),
    "skill_ready_cls": (r"onnx\skill_ready_cls.onnx", (64, 64), "imagenet"),
    "deploy_direction_cls": (r"onnx\deploy_direction_cls.onnx", (96, 96), "imagenet"),
    "BlackFlow_corridor_net": (r"onnx\BlackFlow_corridor_net.onnx", (40, 160), "blackflow"),
}

def make_samples(kind, hw, n=12):
    h, w = hw
    imgs = [cv2.imread(p) for p in IMAGES]
    imgs = [im for im in imgs if im is not None]
    rng = np.random.default_rng(0)
    out = []
    for i in range(n):
        im = imgs[i % len(imgs)]
        ih, iw = im.shape[:2]
        if kind == "ocr_rec":
            # random crop strip from screenshot, resize to 48 x 320
            ch = int(rng.integers(24, max(25, ih // 10)))
            cw = int(rng.integers(120, max(121, iw // 3)))
            x = int(rng.integers(0, max(1, iw - cw))); y = int(rng.integers(0, max(1, ih - ch)))
            crop = im[y:y + ch, x:x + cw]
            crop = cv2.resize(crop, (w, h))
            rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            arr = (rgb - 0.5) / 0.5
        elif kind == "imagenet":
            x = int(rng.integers(0, max(1, iw - w))); y = int(rng.integers(0, max(1, ih - h)))
            crop = im[y:y + h, x:x + w]
            rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            mean = np.array([0.485, 0.456, 0.406], np.float32); std = np.array([0.229, 0.224, 0.225], np.float32)
            arr = (rgb - mean) / std
        elif kind == "ocr_det":
            crop = cv2.resize(im, (w, h))
            rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            mean = np.array([0.485, 0.456, 0.406], np.float32); std = np.array([0.229, 0.224, 0.225], np.float32)
            arr = (rgb - mean) / std
        elif kind == "yolo":
            crop = cv2.resize(im, (w, h))
            rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            arr = rgb
        else:  # blackflow
            arr = rng.random((h, w, 3), dtype=np.float32) * 2 - 1
        x = np.transpose(arr.astype(np.float32), (2, 0, 1))[None, ...]
        out.append(x)
    return out

class Reader(CalibrationDataReader):
    def __init__(self, input_name, samples):
        self.it = iter(samples); self.name = input_name
    def get_next(self):
        try:
            return {self.name: next(self.it)}
        except StopIteration:
            return None

def main():
    results = []
    for name, (rel, hw, kind) in MODELS.items():
        src = os.path.join(ROOT, rel)
        dst = os.path.join(OUT, name + "_qdq_int8.onnx")
        row = {"model": name, "src": src, "dst": dst}
        try:
            import onnx
            m = onnx.load(src, load_external_data=False)
            input_name = m.graph.input[0].name
            opsets = [o.version for o in m.opset_import if o.domain in ("", "ai.onnx")]
            if opsets and min(opsets) < 13:
                m = onnx.version_converter.convert_version(m, 13)
                conv_src = os.path.join(OUT, name + "_opset13.onnx")
                onnx.save(m, conv_src)
                src = conv_src
            samples = make_samples(kind, hw)
            reader = Reader(input_name, samples)
            quantize_static(src, dst, reader, quant_format=QuantFormat.QDQ,
                            activation_type=QuantType.QUInt8, weight_type=QuantType.QInt8,
                            per_channel=True, calibrate_method=CalibrationMethod.MinMax,
                            extra_options={"ActivationSymmetric": False, "WeightSymmetric": True})
            row["ok"] = True
            row["fp32_bytes"] = os.path.getsize(src)
            row["qdq_bytes"] = os.path.getsize(dst)
        except Exception as e:
            row["ok"] = False
            row["error"] = repr(e)[:300]
        results.append(row)
        print(json.dumps(row, ensure_ascii=False))
    with open(r"G:\MuMuLite\work\quant_qdq\quantize_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()

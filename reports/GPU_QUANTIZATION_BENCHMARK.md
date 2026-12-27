# MAA 模型量化在 RTX 4070 / Radeon 610M 上的实测（2026-12-28）

## 环境与设备映射

- RTX 4070 Laptop GPU 8 GB：DirectML device 0（`nvidia-smi` 确认 python 推理进程占用该 GPU，GPU 利用率 90%）。
- AMD Radeon 610M：DirectML device 1（性能明显更慢）。
- CUDA EP：本机 Python onnxruntime 缺 `cudnn64_9.dll`，CUDA 不可用；MAA 本身走 DirectML，因此用 DirectML 测 4070/610M 最贴近实际。
- 量化方式：
  - `qdq`：ONNX Runtime `quantize_static` QDQ INT8（QDQ 格式，激活 QUInt8，权重 QInt8，per-channel，MinMax 校准，12 张/份截图样本；PaddleOCR det/rec 先 opset 11→13）。
  - `dyn`：`quantize_dynamic` QInt8（之前 CPU 上已测，3–20× 变慢）。
- 基准：ORT Python 1.24.4-directml（DirectML）/ 1.28.0（CPU），固定随机输入，warmup 5 + 20 次取中位数；时间单位 ms。MAA 实际 ORT 版本为 6.23.5 内置 `onnxruntime_maa.dll`，绝对值会有差异，但相对趋势一致。

## 结果（中位耗时 ms）

| 模型 | CPU FP32 | CPU QDQ | RTX 4070 FP32 | RTX 4070 QDQ | RTX 4070 DYN | Radeon 610M FP32 | Radeon 610M QDQ |
|---|---:|---:|---:|---:|---:|---:|---:|
| PaddleOCR det | 86.74 | 123.22 | **11.88** | 33.29 | 36.24 | 163.88 | 1124.89 |
| PaddleOCR rec | 11.57 | 11.56 | **6.96** | 19.40 | 13.43 | 52.55 | 246.65 |
| PaddleCharOCR rec | 19.28 | 10.04 | **7.70** | 14.25 (CPU fallback) | 14.49 | 38.06 | 13.35 (CPU fallback) |
| operators_det | 37.26 | 19.31 | **3.31** | 6.64 | 7.55 | 52.19 | 112.80 |
| skill_ready_cls | **0.20** | 0.24 | 5.13 | 2.56 | 5.47 | 5.56 | 13.34 |
| deploy_direction_cls | 34.89 | 9.61 | **2.69** | 11.14 (CPU fallback) | 2.12 | 33.75 | 11.83 (CPU fallback) |
| BlackFlow_corridor_net | 1.96 | 1.24 | **1.10** | 4.14 | 4.56 | 3.51 | 28.18 |

（QDQ 在 4070 上的 providers 为 `['DmlExecutionProvider','CPUExecutionProvider']`；标 CPU fallback 的模型实际全部/主要回退 CPU。）

## 结论

1. **RTX 4070 + DirectML + FP32 是最快组合**：PaddleOCR det 11.9 ms、rec 7.0 ms、operators_det 3.3 ms、deploy_direction 2.7 ms，相比 CPU 提升数倍到十倍。
2. **量化在 4070 DirectML 上没有收益**：
   - QDQ 大多数模型比 4070 FP32 慢 1.5–3×（det 11.9→33.3、rec 7.0→19.4、operators_det 3.3→6.6、BlackFlow 1.1→4.1）；
   - 部分 QDQ 模型（PaddleCharOCR rec、deploy_direction_cls）在 DML 上直接回退 CPU，失去 GPU 加速；
   - 唯一 QDQ 快于 4070 FP32 的 `skill_ready_cls`（5.1→2.6 ms）仍远慢于 CPU FP32 的 0.20 ms（该模型太小，GPU dispatch 固定开销占主导）；
   - 动态 INT8（DYN）同样普遍慢于 FP32。
3. **Radeon 610M 太慢，不适合作为 OCR/推理加速设备**：FP32 下 det 164 ms、operators_det 52 ms，均远慢于 4070；QDQ 在 610M 上进一步恶化（det 1125 ms），部分模型回退 CPU。
4. **精度风险**：QDQ 在校准样本上 det 余弦仅 0.29–0.32、rec 0.81，PaddleOCR 输出漂移明显（校准数据有限也是原因之一）；operators_det/deploy/BlackFlow 余弦接近 1，但速度仍不如 4070 FP32。
5. 建议：**保持 MAA 原版 FP32 模型，直接启用 `gpu_ocr = "directml:0"`（RTX 4070）**；不要用 QDQ/动态 INT8 替换 `resource/` 模型，也不要用 610M 跑 OCR。

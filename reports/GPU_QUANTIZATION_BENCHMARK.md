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

## 显存占用（Windows GPU Process Memory 计数器，DirectML）

| 配置 | 全部 7 个模型累计 Dedicated | Shared | 说明 |
|---|---:|---:|---|
| RTX 4070 FP32 | **449.8 MB** | 94.6 MB | 首次 DML session 约含 200 MB 运行时开销；OCR 三件套(det+rec+CharOCR)约 303 MB D + 50 MB S |
| RTX 4070 QDQ INT8 | 330.1 MB | 66.0 MB | 省约 120 MB D / 28 MB S，但慢 1.5–3× 且 2 个模型回退 CPU |
| Radeon 610M FP32 | 159.0 MB | 271.0 MB | iGPU 使用共享系统内存，总占用约 430 MB，但速度远慢于 4070 |

单模型增量（4070 FP32）：det 238.6 MB（含运行时）、rec +39.8 MB、CharOCR +24.4 MB、operators_det +91.6 MB、skill_ready +11.4 MB、deploy_direction +34.3 MB、BlackFlow +9.7 MB。
MAA 按需懒加载：只跑主界面 OCR 时约 280–300 MB 显存；进入战斗后才加载 operators_det 等，全部加载约 450 MB D + 95 MB S。对 8 GB RTX 4070 来说占比很小；若显存紧张可改回 CPU OCR（0 显存，但 OCR 慢约 1.9×）。

## BF16 / FP16 测试（2026-12-28）

- **BF16**：将 7 个模型权重/激活转为 BF16（Cast 保持 FP32 IO）。ORT CPU 与 DirectML 均拒绝：
  - opset 17 下报 `Type 'tensor(bfloat16)' of input parameter of operator Conv is invalid`（ONNX Conv 到 opset 22 才允许 BF16）；
  - 升级到 opset 22 后：CPU 报 `Could not find an implementation for Conv(22)`；DirectML 报 `Provider type for Conv node ... is not set`。
  - 结论：**MAA 所用 onnxruntime_maa（DirectML/CPU）不支持 BF16 Conv，BF16 不可用**。
- **FP16**（作为对比，DML device 0，FP16 模型权重减半）：det 15.29→11.87 ms（1.29×，余弦 0.9998）、operators_det 4.99→4.27 ms（1.17×）、PaddleCharOCR 7.49→7.32 ms；但 PaddleOCR rec 7.11→18.48 ms（0.38×）、deploy_direction 2.55→53.02 ms（0.05×）、BlackFlow 1.39→2.08 ms。结果不一致且 rec 明显变慢，**不建议替换**。

# MAA 模型格式与推理加速分析（2026-12-28）

## 1. MAA 内置模型清单

所有模型都是 **ONNX（FP32）**，没有 INT8/FP16 量化模型，也没有 ncnn/TFLite/PyTorch 运行时模型（PaddleOCR 名字是模型来源，实际文件均为 `inference.onnx`）。

| 模型 | 位置（相对 `resource/`） | 大小 | 输入 | 输出 | Opset | 用途 / 调用方 |
|---|---|---:|---|---|---|---|
| PaddleOCR det | `PaddleOCR/det/inference.onnx` | 9.96 MB | `x:FP32[N,3,H,W]` 动态 | `FP32[N,1,H',W']` | 11 | 通用文字检测（FastDeploy PP-OCRv6，DB 检测） |
| PaddleOCR rec | `PaddleOCR/rec/inference.onnx` | 21.22 MB | `x:FP32[N,3,48,W]` 动态 | `FP32[N,T,18710]` | 11 | 通用文字识别（PP-OCRv6） |
| PaddleCharOCR rec | `PaddleCharOCR/rec/inference.onnx` | 12.12 MB | `x:FP32[N,3,48,W]` 动态 | `FP32[N,T,96]` | 17 | 干员名/单字 OCR（CNN+Transformer/MLP） |
| operators_det | `onnx/operators_det.onnx` | 12.24 MB | `images:FP32[1,3,640,640]` | `output0:FP32[1,5,8400]` | 17 | 战斗干员检测（YOLO 风格，OnnxSessions） |
| skill_ready_cls | `onnx/skill_ready_cls.onnx` | 9.96 MB | `input:FP32[batch,3,64,64]` | `output:FP32[batch,3]` | 17 | 技能就绪分类 |
| deploy_direction_cls | `onnx/deploy_direction_cls.onnx` | 18.90 MB | `input:FP32[1,3,96,96]` | `output:FP32[1,4]` | 14 | 部署方向分类 |
| BlackFlow_corridor_net | `onnx/BlackFlow_corridor_net.onnx` | 3.44 MB | `input:FP32[batch,3,40,160]` | `logit:FP32[batch]` | 17 | 界园肉鸽走廊网络 |

- 权重全部是 FP32 initializer（例如 rec 模型 149 个 FLOAT + 13 个 INT64），图中没有 QuantizeLinear/DequantizeLinear/QLinearConv/MatMulInteger 等量化节点。
- 算子以 Conv/Add/Mul/Reshape/MatMul/Transpose/Sigmoid/Resize 为主，包含动态 shape（`Shape/Gather/Slice/Reshape`），对静态量化/固定 shape 优化不友好。
- OCR 模型由 `fastdeploy_ppocr_maa.dll` + `onnxruntime_maa.dll` 运行；其余 ONNX 由 `OnnxSessions` 直接调用 `onnxruntime_maa.dll`。

## 2. MAA 已内置的推理加速开关（无需改模型）

MaaCore 支持 `AsstSetStaticOption`：

- `StaticOptionKey::CpuOCR = 1`：CPU OCR（当前默认，4 线程，`ORT_SEQUENTIAL`）。
- `StaticOptionKey::GpuOCR = 2`：GPU OCR，值为设备选择器：
  - `"0"` / `"1"`（DirectML 设备 ID）
  - `"directml:0"` / `"directml:<id>"` / `"luid:<hex>"`
  - `"webgpu:0"` / `"webgpu:<id>"`
- maa-cli profile 支持 `[static_options] gpu_ocr = "directml:0"`（或 `cpu_ocr = true`）。
- MAA 源码注释也提示：DirectML 在部分环境有 `_com_error` 风险，WebGPU 首次 shader 编译较慢；需要实测。

### 实测（3 GB 候选实例，MAA StartUp 冷启动到主界面，MumuExtras 截图/触控）

| OCR 后端 | 日志确认 | OCR 调用数 | OCR 总耗时 | 平均 | 中位 | P90 | 最大 | StartUp 任务耗时 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| CPU（4 线程） | `FastDeploy CPU mode with 4 threads` | 151 | 16,254 ms | 107.6 ms | 49 ms | 269 ms | 739 ms | 97.52 s |
| **DirectML device 0** | `FastDeploy DirectML mode with device 0` | 127 | **7,286 ms** | **57.4 ms** | 43 ms | 103 ms | 388 ms | **69.13 s** |
| WebGPU device 0 | `FastDeploy WebGPU mode with device 0` | 207 | 12,493 ms | 60.4 ms | 43 ms | 103 ms | 734 ms | 123.41 s |

结论：**DirectML GPU OCR 是当前最有效的加速方式**：OCR 总耗时约降 55%，平均延迟约 1.9×，冷启动任务约快 29%，且不需要改动任何模型/精度；WebGPU 单次 OCR 接近 DirectML，但首次 shader 编译/初始化开销大，整体反而更慢。

复现命令（官方 MaaCore 驱动）：

```powershell
python G:\MuMuLite\scripts\maa_core_harness.py --address 127.0.0.1:16480 --mumu-index 3 `
  --extras screenshot_touch --touch-mode MumuExtras --gpu-ocr "directml:0" `
  --task StartUp --start-game
```

## 3. 量化可行性与实测

用 Python ONNX Runtime 1.28（CPU EP，4 线程）对 7 个模型做 `quantize_dynamic(QInt8)`（把 MatMul/Conv 等转 INT8 + Dequantize），结果：

| 模型 | FP32 中位 | INT8 动态中位 | 加速比 | 输出余弦相似度 | 体积 FP32→INT8 |
|---|---:|---:|---:|---:|---|
| PaddleOCR det | 60.43 ms | 594.77 ms | 0.10×（慢 10×） | 0.483 | 9.96→2.71 MB |
| PaddleOCR rec | 7.82 ms | 107.26 ms | 0.07× | 0.989 | 21.22→5.58 MB |
| PaddleCharOCR rec | 8.82 ms | 26.30 ms | 0.34× | 0.9997 | 12.12→3.21 MB |
| operators_det | 26.99 ms | 405.82 ms | 0.07× | 0.9999 | 12.24→3.34 MB |
| skill_ready_cls | 0.27 ms | 3.96 ms | 0.07× | **-0.292** | 9.96→2.65 MB |
| deploy_direction_cls | 33.20 ms | 556.10 ms | 0.06× | 0.982 | 18.90→4.73 MB |
| BlackFlow_corridor_net | 1.24 ms | 24.97 ms | 0.05× | 1.000 | 3.44→0.92 MB |

- **动态 INT8 量化在本机 ORT CPU 上反而慢 3–20 倍**：Conv 被拆成 Dequantize+FP32 计算或缺少整数融合 kernel，且部分模型输出严重漂移（det 余弦 0.48、skill_ready_cls 余弦 -0.29），不能直接用于 MAA。
- **静态 QDQ INT8** 理论上能让 Conv 走整数 kernel，但需要真实校准集、会引入精度风险（OCR 识别错字/技能判断错误），且 DirectML/WebGPU 对量化算子支持不一致；MAA 官方也未提供量化模型。
- **FP16** 在 MAA 的 CPU EP 上无收益，DirectML/WebGPU 对 FP16 支持依算子而定；收益通常不如直接使用 FP32 的 GPU OCR。
- 结论：**不建议对 MAA 模型做量化**；优先用官方 `GpuOCR=directml:0`。若确实想试量化，应只改副本（不要动 MAA 安装目录），并用 `resource/user_resource` 覆盖后跑完整的 OCR 回归与任务成功率对比；目前实测结果不支持投入。

## 4. 建议

1. 在 maa-cli profile 中加入：
   ```toml
   [static_options]
   gpu_ocr = "directml:0"
   ```
   或在自定义 MaaCore 驱动中 `AsstSetStaticOption(2, "directml:0")`（必须在 `AsstLoadResource`/创建 OCR 会话之前）。
2. 使用 RTX 4070 对应的 DirectML 设备号；若设备号 0 不是 RTX（本机 device 0 实测可用且明显加速），可用 `"luid:<hex>"` 精确指定适配器。
3. 保持模型 FP32 原样；不要用 `quantize_dynamic` 的 INT8 结果覆盖 `resource/PaddleOCR` 等目录。
4. 量化/裁剪模型带来的额外收益远小于 `MumuExtras` 截图（18–25 ms vs 255–405 ms）和 DirectML OCR（约 1.9×），这两项已足够降低 MAA 整体耗时。

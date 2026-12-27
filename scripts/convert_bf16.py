import os, sys, numpy as np, onnx
from onnx import helper, numpy_helper, TensorProto

ROOT = r"G:\MuMuLite\maa\data\resource"
OUT = r"G:\MuMuLite\work\bf16"
os.makedirs(OUT, exist_ok=True)

MODELS = {
    "PaddleOCR_det": r"PaddleOCR\det\inference.onnx",
    "PaddleOCR_rec": r"PaddleOCR\rec\inference.onnx",
    "PaddleCharOCR_rec": r"PaddleCharOCR\rec\inference.onnx",
    "operators_det": r"onnx\operators_det.onnx",
    "skill_ready_cls": r"onnx\skill_ready_cls.onnx",
    "deploy_direction_cls": r"onnx\deploy_direction_cls.onnx",
    "BlackFlow_corridor_net": r"onnx\BlackFlow_corridor_net.onnx",
}

def f32_to_bf16_bytes(arr):
    a = np.ascontiguousarray(arr.astype(np.float32, copy=False))
    u = a.view(np.uint32)
    # round to nearest even
    rounding = np.uint32(0x7FFF) + ((u >> np.uint32(16)) & np.uint32(1))
    b = ((u + rounding) >> np.uint32(16)).astype(np.uint16)
    return b.tobytes()

def convert(src, dst):
    m = onnx.load(src)
    g = m.graph
    # collect initializer names that are FLOAT -> convert to BFLOAT16
    init_names = set()
    for init in g.initializer:
        if init.data_type == TensorProto.FLOAT:
            arr = numpy_helper.to_array(init).astype(np.float32)
            init.CopyFrom(helper.make_tensor(init.name, TensorProto.BFLOAT16, list(arr.shape), f32_to_bf16_bytes(arr), raw=True))
            init_names.add(init.name)
    # Constant nodes with FLOAT value
    for n in g.node:
        if n.op_type == "Constant":
            for attr in n.attribute:
                if attr.name == "value" and attr.t.data_type == TensorProto.FLOAT:
                    arr = numpy_helper.to_array(attr.t).astype(np.float32)
                    attr.t.CopyFrom(helper.make_tensor(attr.t.name or "const", TensorProto.BFLOAT16, list(arr.shape), f32_to_bf16_bytes(arr), raw=True))
    # IO: keep external FP32, insert casts
    new_nodes = []
    in_casts = {}
    for inp in g.input:
        if inp.type.tensor_type.elem_type == TensorProto.FLOAT:
            bf_name = inp.name + "__bf16"
            new_nodes.append(helper.make_node("Cast", [inp.name], [bf_name], to=TensorProto.BFLOAT16, name=f"cast_in_{inp.name}"))
            in_casts[inp.name] = bf_name
    out_casts = {}
    for out in g.output:
        if out.type.tensor_type.elem_type == TensorProto.FLOAT:
            bf_out = out.name + "__bf16"
            out_casts[out.name] = bf_out
    # rewrite consumers of graph inputs
    for n in g.node:
        for i, name in enumerate(n.input):
            if name in in_casts:
                n.input[i] = in_casts[name]
    # rewrite output producers
    for out_name, bf_out in out_casts.items():
        for n in g.node:
            for i, name in enumerate(n.output):
                if name == out_name:
                    n.output[i] = bf_out
                    new_nodes.append(helper.make_node("Cast", [bf_out], [out_name], to=TensorProto.FLOAT, name=f"cast_out_{out_name}"))
    # insert input casts at start
    del g.node[:]
    for n in new_nodes[:len(in_casts)]:
        g.node.append(n)
    for n in new_nodes[len(in_casts):]:
        if not (n.op_type == "Cast" and n.name.startswith("cast_out_")):
            g.node.append(n)
    # append output casts (they were also in new_nodes after input casts; ensure all nodes present)
    # rebuild cleanly: easier collect original nodes before modification
    # (re-load and redo properly below if needed)
    # update value_info dtypes
    for vi in list(g.value_info):
        if vi.type.tensor_type.elem_type == TensorProto.FLOAT:
            vi.type.tensor_type.elem_type = TensorProto.BFLOAT16
    # actually rebuild node list cleanly from original nodes
    return m

# cleaner implementation
def convert_clean(src, dst):
    m = onnx.load(src)
    g = m.graph
    # convert initializers
    for init in g.initializer:
        if init.data_type == TensorProto.FLOAT:
            arr = numpy_helper.to_array(init).astype(np.float32)
            init.CopyFrom(helper.make_tensor(init.name, TensorProto.BFLOAT16, list(arr.shape), f32_to_bf16_bytes(arr), raw=True))
    for n in g.node:
        if n.op_type == "Constant":
            for attr in n.attribute:
                if attr.name == "value" and attr.t.data_type == TensorProto.FLOAT:
                    arr = numpy_helper.to_array(attr.t).astype(np.float32)
                    attr.t.CopyFrom(helper.make_tensor(attr.t.name or "const", TensorProto.BFLOAT16, list(arr.shape), f32_to_bf16_bytes(arr), raw=True))
    orig_nodes = list(g.node)
    in_casts = {}
    pre_nodes = []
    for inp in g.input:
        if inp.type.tensor_type.elem_type == TensorProto.FLOAT:
            bf = inp.name + "__bf16"
            pre_nodes.append(helper.make_node("Cast", [inp.name], [bf], to=TensorProto.BFLOAT16, name="cast_in_" + inp.name))
            in_casts[inp.name] = bf
    out_casts = {}
    post_nodes = []
    for out in g.output:
        if out.type.tensor_type.elem_type == TensorProto.FLOAT:
            bf = out.name + "__bf16"
            out_casts[out.name] = bf
            post_nodes.append(helper.make_node("Cast", [bf], [out.name], to=TensorProto.FLOAT, name="cast_out_" + out.name))
    for n in orig_nodes:
        for i, name in enumerate(n.input):
            if name in in_casts:
                n.input[i] = in_casts[name]
        for i, name in enumerate(n.output):
            if name in out_casts:
                n.output[i] = out_casts[name]
    del g.node[:]
    g.node.extend(pre_nodes)
    g.node.extend(orig_nodes)
    g.node.extend(post_nodes)
    for vi in list(g.value_info):
        if vi.type.tensor_type.elem_type == TensorProto.FLOAT:
            vi.type.tensor_type.elem_type = TensorProto.BFLOAT16
    # keep IO value_info as FLOAT (external); they stay unchanged
    onnx.save(m, dst)

if __name__ == "__main__":
    names = sys.argv[1:] or list(MODELS)
    for name in names:
        src = os.path.join(ROOT, MODELS[name])
        dst = os.path.join(OUT, name + "_bf16.onnx")
        convert_clean(src, dst)
        print(name, os.path.getsize(src), "->", os.path.getsize(dst), dst)

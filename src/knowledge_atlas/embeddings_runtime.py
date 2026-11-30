"""Pinned MiniLM ONNX inference, reference pooling, and vector validation.

The model card specifies masked token averaging, unit normalization and a
256-wordpiece limit. Pooling is appended to the published ONNX graph so the
device transfers only one 384-coordinate vector per article.
https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2
"""

from __future__ import annotations

import ctypes
import hashlib
import os
from pathlib import Path
from uuid import UUID

import numpy as np


MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_SHA = "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452"
TOKENIZER_SHA = "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"
DIM = 384
MAX_TOKENS = 256
NORM_TOLERANCE = 0.001


def hash_file(path: Path) -> str:
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def reference_pool(hidden: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Independent NumPy equivalent of the model card's PyTorch mean_pooling."""
    weights = mask.astype(np.float32)[..., None]
    mean = (hidden * weights).sum(axis=1) / np.maximum(weights.sum(axis=1), 1e-9)
    return mean / np.maximum(np.linalg.norm(mean, axis=1, keepdims=True), 1e-12)


def verify_vectors(vectors: np.ndarray, expected: int) -> float:
    """Audit the serialized float16 precision using float64 norms."""
    if vectors.shape != (expected, DIM) or vectors.dtype != np.float16:
        raise ValueError(f"Expected {expected} x {DIM} float16, found {vectors.shape} {vectors.dtype}")
    if not np.isfinite(vectors).all():
        raise ValueError("Nonfinite coordinate")
    error = np.abs(np.linalg.norm(vectors.astype(np.float64), axis=1)-1)
    maximum = float(error.max(initial=0))
    if maximum > NORM_TOLERANCE:
        raise ValueError(f"Unit norm error {maximum} exceeds {NORM_TOLERANCE}")
    return maximum


def pooled_graph(model_dir: Path) -> Path:
    """Attach the publisher's mean-pool and L2 normalization to ONNX opset 14."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    original = model_dir / "onnx" / "model.onnx"
    if hash_file(original) != MODEL_SHA or hash_file(model_dir/"tokenizer.json") != TOKENIZER_SHA:
        raise ValueError("Pinned model or tokenizer SHA-256 mismatch")
    target = model_dir.parent / f"minilm-pooled-{MODEL_SHA[:16]}-v1.onnx"
    if target.exists():
        return target
    graph = onnx.load(str(original))
    if [o.name for o in graph.graph.output] != ["last_hidden_state"] or graph.opset_import[0].version != 14:
        raise ValueError("Unexpected published output or ONNX opset")
    constants = {"atlas_last": np.array([-1],np.int64), "atlas_seq": np.array([1],np.int64),
                 "atlas_count_eps": np.array(1e-9,np.float32), "atlas_norm_eps": np.array(1e-12,np.float32)}
    graph.graph.initializer.extend(numpy_helper.from_array(value,name) for name,value in constants.items())
    def add(op, source, out, **attrs):
        graph.graph.node.append(helper.make_node(op, source, [out], name=out, **attrs))
    add("Cast", ["attention_mask"], "atlas_mask_float", to=TensorProto.FLOAT)
    add("Unsqueeze", ["atlas_mask_float","atlas_last"], "atlas_mask")
    add("Mul", ["last_hidden_state","atlas_mask"], "atlas_weighted")
    add("ReduceSum", ["atlas_weighted","atlas_seq"], "atlas_sum", keepdims=0)
    add("ReduceSum", ["atlas_mask","atlas_seq"], "atlas_count", keepdims=0)
    add("Max", ["atlas_count","atlas_count_eps"], "atlas_denominator")
    add("Div", ["atlas_sum","atlas_denominator"], "atlas_mean")
    add("Mul", ["atlas_mean","atlas_mean"], "atlas_squared")
    add("ReduceSum", ["atlas_squared","atlas_seq"], "atlas_norm_sq", keepdims=1)
    add("Sqrt", ["atlas_norm_sq"], "atlas_norm")
    add("Max", ["atlas_norm","atlas_norm_eps"], "atlas_safe_norm")
    add("Div", ["atlas_mean","atlas_safe_norm"], "embedding")
    del graph.graph.output[:]
    graph.graph.output.append(helper.make_tensor_value_info("embedding",TensorProto.FLOAT,["batch",DIM]))
    onnx.checker.check_model(graph)
    temp = target.with_suffix(f".{os.getpid()}.part")
    onnx.save(graph, str(temp))
    os.replace(temp,target)
    return target


def dxgi_adapters() -> list[dict]:
    """Enumerate Windows adapters in DirectML's documented DXGI device-ID order.

    COM methods and structures follow IDXGIFactory1::EnumAdapters1 and
    IDXGIAdapter1::GetDesc1 in the Windows SDK's dxgi.h.
    https://learn.microsoft.com/windows/win32/api/dxgi/nf-dxgi-idxgifactory1-enumadapters1
    """
    if os.name != "nt":
        return []
    from ctypes import wintypes as w
    class Description(ctypes.Structure):
        _fields_ = [("name",w.WCHAR*128),("vendor",w.UINT),("device",w.UINT),
                    ("subsystem",w.UINT),("revision",w.UINT),("dedicated_video",ctypes.c_size_t),
                    ("dedicated_system",ctypes.c_size_t),("shared",ctypes.c_size_t),
                    ("luid",ctypes.c_int64),("flags",w.UINT)]
    pointer = ctypes.c_void_p
    iid = (ctypes.c_ubyte*16).from_buffer_copy(UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le)
    factory = pointer()
    make = ctypes.windll.dxgi.CreateDXGIFactory1
    make.argtypes = [pointer,ctypes.POINTER(pointer)]
    make.restype = ctypes.c_long
    if make(ctypes.byref(iid),ctypes.byref(factory)) < 0:
        raise RuntimeError("DXGI adapter enumeration unavailable")
    def method(obj, index, result, *args):
        table = ctypes.cast(obj,ctypes.POINTER(ctypes.POINTER(pointer))).contents
        return ctypes.WINFUNCTYPE(result,pointer,*args)(table[index])
    adapters = []
    try:
        for index in range(32):
            adapter = pointer()
            hr = method(factory,12,ctypes.c_long,w.UINT,ctypes.POINTER(pointer))(factory,index,ctypes.byref(adapter))
            if hr < 0:
                break
            try:
                desc = Description()
                hr = method(adapter,10,ctypes.c_long,ctypes.POINTER(Description))(adapter,ctypes.byref(desc))
                if hr == 0:
                    adapters.append(dict(id=index,name=desc.name,vendor=desc.vendor,bytes=desc.dedicated_video))
            finally:
                method(adapter,2,w.ULONG)(adapter)
    finally:
        method(factory,2,w.ULONG)(factory)
    return adapters


class Encoder:
    """Batch by token length on GPU and restore original page ordering."""

    def __init__(self, model_dir: Path, device: str, batch: int):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        model = pooled_graph(model_dir)
        self.tokenizer = Tokenizer.from_file(str(model_dir/"tokenizer.json"))
        # The publisher's standalone tokenizer file includes an old 128-token pad;
        # explicitly enforce the sentence-transformer model's 256-piece contract.
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(max_length=MAX_TOKENS)
        self.batch = batch
        self.options = ort.SessionOptions()
        self.options.enable_mem_pattern = False
        self.options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.options.intra_op_num_threads = 2
        self.options.log_severity_level = 3
        self.model_dir = model_dir
        provider = {"dml":"DmlExecutionProvider","cuda":"CUDAExecutionProvider","cpu":"CPUExecutionProvider"}[device]
        if provider not in ort.get_available_providers():
            raise RuntimeError(f"{provider} unavailable: {ort.get_available_providers()}")
        info = {}
        if device == "dml":
            candidates = [a for a in dxgi_adapters() if a["vendor"] == 0x10DE]
            if not candidates:
                raise RuntimeError("NVIDIA DirectML adapter missing")
            info = max(candidates,key=lambda a:a["bytes"])
        options = {"device_id":str(info["id"])} if info else {}
        self.session = ort.InferenceSession(str(model), self.options, providers=[(provider,options)])
        if self.session.get_providers()[0] != provider:
            raise RuntimeError("Requested model execution provider was unavailable")
        self.identity = dict(provider=provider, adapter=info, onnxruntime=ort.__version__, batch=batch)

    def inputs(self, encodings, width: int) -> dict:
        """Right-pad with zeros, matching BERT's [PAD] ID and attention mask."""
        ids = np.zeros((len(encodings),width),np.int64)
        mask = np.zeros_like(ids)
        for i, encoding in enumerate(encodings):
            n = len(encoding.ids)
            ids[i,:n] = encoding.ids
            mask[i,:n] = 1
        return dict(input_ids=ids,attention_mask=mask,token_type_ids=np.zeros_like(ids))

    def encode(self, texts: list[str]) -> np.ndarray:
        """Return normalized float16 vectors arranged exactly as the caller's inputs."""
        tokens = self.tokenizer.encode_batch(texts)
        groups: dict[int, list[int]] = {}
        for i, sequence in enumerate(tokens):
            width = next(w for w in (32,64,96,128,192,256) if w >= len(sequence.ids))
            groups.setdefault(width,[]).append(i)
        outputs = np.empty((len(texts),DIM),np.float16)
        for width, indexes in groups.items():
            for start in range(0,len(indexes),self.batch):
                selection = indexes[start:start+self.batch]
                feed = self.inputs([tokens[i] for i in selection],width)
                outputs[selection] = self.session.run(["embedding"],feed)[0].astype(np.float16)
        verify_vectors(outputs,len(texts))
        return outputs

    def reference_check(self) -> dict:
        """Compare GPU graph outputs with independent CPU pooling on a padded batch."""
        import onnxruntime as ort
        examples = ["A prime has precisely two positive divisors.","Optics is the physical study of light and its interactions with matter.", "Light obeys physical laws. "*150]
        tokens = self.tokenizer.encode_batch(examples)
        feed = self.inputs(tokens,MAX_TOKENS)
        cpu = ort.InferenceSession(str(self.model_dir/"onnx/model.onnx"),self.options,providers=["CPUExecutionProvider"])
        reference = reference_pool(cpu.run(["last_hidden_state"],feed)[0],feed["attention_mask"])
        actual = self.encode(examples).astype(np.float32)
        ref64,actual64 = reference.astype(np.float64),actual.astype(np.float64)
        cosines = np.sum(ref64*actual64,axis=1)/(np.linalg.norm(ref64,axis=1)*np.linalg.norm(actual64,axis=1))
        if min(cosines) < 0.999 or len(tokens[-1].ids) != MAX_TOKENS:
            raise ValueError(f"Published-graph check failed: {cosines.tolist()}")
        return dict(cases=len(examples),minimum_cosine=float(min(cosines)),maximum_coordinate_error=float(np.max(np.abs(reference-actual))),long_input_tokens=len(tokens[-1].ids))

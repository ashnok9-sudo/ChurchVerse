"""Meaning search: finds verses whose meaning matches what was said, whatever Bible version the pastor reads.
Uses a small open sentence-embedding model (ONNX, CPU). Optional: the app works without it."""
import os

import numpy as np

from .bible import words
from .books import NAMES
from .refs import Ref


class OnnxEmbedder:
    def __init__(self, model_path, tokenizer_path, threads=2, max_len=128):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        opts = ort.SessionOptions()
        opts.intra_op_num_threads, opts.inter_op_num_threads = threads, 1
        self.session = ort.InferenceSession(model_path, opts, providers=["CPUExecutionProvider"])
        self.names = {i.name for i in self.session.get_inputs()}
        self.tok = Tokenizer.from_file(tokenizer_path)
        self.tok.enable_truncation(max_length=max_len)
        self.tok.enable_padding()

    def __call__(self, texts):
        enc = self.tok.encode_batch(list(texts))
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask,
                "token_type_ids": np.array([e.type_ids for e in enc], dtype=np.int64)}
        out = self.session.run(None, {k: v for k, v in feed.items() if k in self.names})[0]
        if out.ndim == 3:   # per-word vectors -> one vector per sentence
            m = mask[..., None].astype(np.float32)
            out = (out * m).sum(1) / np.maximum(m.sum(1), 1)
        out = out.astype(np.float32)
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


class Semantic:
    THRESHOLD, MARGIN, MIN_WORDS = 0.66, 0.04, 6

    def __init__(self, embed, vectors, refs):
        self.embed, self.vectors, self.refs = embed, vectors, refs
        self.threshold = self.THRESHOLD
        self.trace = None   # optional callable(str) for the session log

    @classmethod
    def load(cls, root, bible):
        data, model = os.path.join(root, "data"), os.path.join(root, "models", "embed")
        files = [os.path.join(data, "vec.npy"), os.path.join(data, "vec_ids.npy"),
                 os.path.join(model, "model.onnx"), os.path.join(model, "tokenizer.json")]
        if not all(os.path.isfile(f) for f in files):
            return None
        meta = {i: (b, c, v) for i, b, c, v in bible._q("SELECT id, book, chapter, verse FROM verses")}
        refs = [meta[int(i)] for i in np.load(files[1])]
        return cls(OnnxEmbedder(files[2], files[3]), np.load(files[0]).astype(np.float32), refs)

    def best(self, text):
        """-> (Ref, score) only when one verse clearly stands out, else None."""
        ws = words(text)
        if len(ws) < self.MIN_WORDS:
            return None
        sims = self.vectors @ self.embed([" ".join(ws[-40:])])[0]
        k = min(12, len(sims))
        top = np.argpartition(-sims, k - 1)[:k]
        ranked = {}
        for i in top[np.argsort(-sims[top])]:
            ranked.setdefault(self.refs[i], float(sims[i]))   # same verse in two Bibles counts once
        order = list(ranked.items())
        if self.trace:
            self.trace("top " + " | ".join(f"{NAMES[b - 1]} {c}:{v} {s:.2f}" for (b, c, v), s in order[:3]))
        (ref, score), second = order[0], (order[1][1] if len(order) > 1 else 0.0)
        if score >= self.threshold and score - second >= self.MARGIN:
            return Ref(*ref), score
        return None

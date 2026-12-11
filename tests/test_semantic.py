"""Checks the meaning-search plumbing with a tiny stand-in ONNX model (word-average embeddings)."""
from pathlib import Path

import numpy as np
import pytest

onnx = pytest.importorskip("onnx")
from onnx import TensorProto, helper, numpy_helper  # noqa: E402
from tokenizers import Tokenizer, models, normalizers, pre_tokenizers  # noqa: E402

from cv.bible import Bible, words  # noqa: E402
from cv.semantic import OnnxEmbedder, Semantic  # noqa: E402

DB = Path(__file__).resolve().parent.parent / "data" / "bible.db"
SAME = {"gave": "give", "gives": "give", "everything": "all", "strength": "power", "tired": "weary"}


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    bible = Bible(DB)
    rows = bible._q("SELECT id, book, chapter, verse, text FROM verses WHERE t='KJV' AND book IN (43, 20, 50, 40)")
    vocab = {"[PAD]": 0, "[UNK]": 1}
    for _, _, _, _, text in rows:
        for w in words(text):
            vocab.setdefault(SAME.get(w, w), len(vocab))
    tok = Tokenizer(models.WordLevel({w: i for i, w in enumerate(vocab)}, unk_token="[UNK]"))
    tok.normalizer = normalizers.Lowercase()
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    folder = tmp_path_factory.mktemp("embed")
    tok.save(str(folder / "tokenizer.json"))
    table = np.random.default_rng(1).normal(size=(len(vocab), 32)).astype(np.float32)
    graph = helper.make_graph(
        [helper.make_node("Gather", ["table", "input_ids"], ["last_hidden_state"])], "toy",
        [helper.make_tensor_value_info(n, TensorProto.INT64, ["b", "s"]) for n in
         ("input_ids", "attention_mask", "token_type_ids")],
        [helper.make_tensor_value_info("last_hidden_state", TensorProto.FLOAT, ["b", "s", 32])],
        [numpy_helper.from_array(table, "table")])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    model.ir_version = 8
    onnx.save(model, str(folder / "model.onnx"))
    embed = OnnxEmbedder(str(folder / "model.onnx"), str(folder / "tokenizer.json"), threads=1)
    vecs = np.vstack([embed([words_text(t)]) for *_, t in rows])
    refs = [(b, c, v) for _, b, c, v, _ in rows]
    return bible, Semantic(embed, vecs, refs)


def words_text(text):
    return " ".join(SAME.get(w, w) for w in words(text))


def test_embeddings_are_normalised_and_batch_consistent(setup):
    _, sem = setup
    a = sem.embed(["for god so loved the world", "trust in the lord"])
    assert a.shape == (2, 32) and np.allclose(np.linalg.norm(a, axis=1), 1, atol=1e-5)
    assert np.allclose(a[1], sem.embed(["trust in the lord"])[0], atol=1e-5)   # padding must not change results


def test_finds_the_verse_from_reworded_speech(setup):
    _, sem = setup
    sem.threshold = 0.5
    log = []
    sem.trace = log.append
    found = sem.best("God so loved the world that he gives his only begotten Son")
    assert found and found[0].label() == "John 3:16"
    assert log and log[-1].startswith("top ")


def test_unrelated_speech_and_short_speech_are_ignored(setup):
    _, sem = setup
    sem.threshold = 0.9
    assert sem.best("please remember the youth meeting on friday evening") is None
    assert sem.best("amen amen") is None

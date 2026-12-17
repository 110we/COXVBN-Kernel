from types import SimpleNamespace

from coxvbn_runtime.metadata import inspect_gguf


class FakeField:
    def __init__(self, value):
        self.value = value

    def contents(self):
        return self.value


class FakeReader:
    def __init__(self, path, mode="r"):
        self.fields = {
            "general.architecture": FakeField("llama"),
            "general.name": FakeField("Tiny Test"),
            "general.file_type": FakeField(15),
            "tokenizer.ggml.tokens": FakeField(["a", "b", "c"]),
        }
        self.tensors = [
            SimpleNamespace(
                name="blk.0.weight",
                shape=[2, 3],
                n_elements=6,
                n_bytes=12,
                tensor_type=SimpleNamespace(name="Q4_K"),
            ),
            SimpleNamespace(
                name="output.weight",
                shape=[3, 2],
                n_elements=6,
                n_bytes=12,
                tensor_type=SimpleNamespace(name="F16"),
            ),
        ]


def test_inspect_gguf_reads_metadata_and_tensor_summary(tmp_path, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "gguf", SimpleNamespace(GGUFReader=FakeReader))
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"fixture")
    result = inspect_gguf(model)
    assert result["architecture"] == "llama"
    assert result["display_name"] == "Tiny Test"
    assert result["parameter_count"] == 12
    assert result["tensor_count"] == 2
    assert result["quantization_tensor_counts"] == {"Q4_K": 1, "F16": 1}
    assert result["tensors"] is None


def test_inspect_gguf_can_include_tensor_inventory(tmp_path, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "gguf", SimpleNamespace(GGUFReader=FakeReader))
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"fixture")
    result = inspect_gguf(model, include_tensors=True)
    assert result["tensor_inventory_included"] is True
    assert result["tensors"][0]["name"] == "blk.0.weight"
    assert result["tensors"][0]["shape"] == [2, 3]

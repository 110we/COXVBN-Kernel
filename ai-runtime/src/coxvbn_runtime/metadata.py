"""Read-only GGUF metadata and tensor inventory inspection."""
from __future__ import annotations

import os
from collections import Counter
from pathlib import Path
from typing import Any


def _json_value(value: Any, *, array_limit: int) -> Any:
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _json_value(v, array_limit=array_limit) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        result = [_json_value(v, array_limit=array_limit) for v in value[:array_limit]]
        if len(value) > array_limit:
            result.append({"_truncated": True, "remaining_items": len(value) - array_limit})
        return result
    return str(value)


def inspect_gguf(path: Path, *, include_tensors: bool = False) -> dict:
    """Parse GGUF header, metadata and tensor descriptors without loading weights."""
    try:
        from gguf import GGUFReader
    except ImportError as exc:
        raise RuntimeError("The 'gguf' package is required for deep GGUF inspection.") from exc

    try:
        reader = GGUFReader(str(path), mode="r")
        limit = max(1, int(os.getenv("COXVBN_GGUF_ARRAY_LIMIT", "2048")))
        metadata = {}
        for key, field in reader.fields.items():
            try:
                metadata[key] = _json_value(field.contents(), array_limit=limit)
            except Exception as exc:
                metadata[key] = {"unreadable": str(exc)}

        quantization = Counter()
        total_parameters = 0
        tensor_rows = []
        for tensor in reader.tensors:
            tensor_type = getattr(tensor.tensor_type, "name", str(tensor.tensor_type))
            quantization[tensor_type] += 1
            total_parameters += int(tensor.n_elements)
            if include_tensors:
                tensor_rows.append({
                    "name": tensor.name,
                    "shape": [int(x) for x in _json_value(tensor.shape, array_limit=limit)],
                    "elements": int(tensor.n_elements),
                    "bytes": int(tensor.n_bytes),
                    "quantization": tensor_type,
                })

        architecture = metadata.get("general.architecture")
        return {
            "status": "inspected",
            "file_size_bytes": path.stat().st_size,
            "gguf_version": metadata.get("GGUF.version"),
            "architecture": architecture,
            "display_name": metadata.get("general.name"),
            "file_type": metadata.get("general.file_type"),
            "parameter_count": total_parameters,
            "parameter_count_human": f"{total_parameters:,}",
            "tensor_count": len(reader.tensors),
            "quantization_tensor_counts": dict(quantization),
            "metadata_field_count": len(metadata),
            "metadata": metadata,
            "tensors": tensor_rows if include_tensors else None,
            "tensor_inventory_included": include_tensors,
            "metadata_array_limit": limit,
            "note": "GGUF metadata and tensor descriptors were inspected without loading model weights. Tensor element count is an exact sum of GGUF tensor shapes, not a guarantee of active parameter count for every architecture.",
        }
    except Exception as exc:
        raise ValueError(f"GGUF inspection failed: {exc}") from exc

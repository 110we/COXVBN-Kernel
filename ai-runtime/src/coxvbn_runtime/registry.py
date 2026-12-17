"""Local JSON model registry. It stores metadata and never executes model files."""
import json
import os
import re
import tempfile
from pathlib import Path


class ModelRegistry:
    def __init__(self, manifest: Path | None = None):
        configured_root = os.environ.get("COXVBN_MODEL_DIR")
        root = Path(configured_root) if configured_root else (manifest.parent if manifest else Path("./models"))
        self.root = root.resolve()
        self.manifest = (manifest or self.root / "registry.json").resolve()
        self.manifest.parent.mkdir(parents=True, exist_ok=True)
        if not self.manifest.exists():
            self._write({"models": []})

    def _read(self) -> dict:
        try:
            data = json.loads(self.manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot read model registry: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise ValueError("Invalid model registry manifest")
        if not all(isinstance(item, dict) for item in data["models"]):
            raise ValueError("Every model registry entry must be an object")
        return data

    def _write(self, data: dict) -> None:
        self.manifest.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix="registry-", suffix=".json", dir=self.manifest.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(temporary, self.manifest)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def list_models(self) -> list[dict]:
        return self._read()["models"]

    def get(self, name: str) -> dict | None:
        return next((item for item in self.list_models() if item.get("name") == name), None)

    def register_local_gguf(self, name: str, relative_path: str) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", name):
            raise ValueError("Model name must be 1-64 safe ASCII characters")
        candidate = (self.root / relative_path).resolve()
        if self.root not in candidate.parents:
            raise ValueError("Model path must remain inside the model directory")
        if candidate.suffix.lower() != ".gguf":
            raise ValueError("Only .gguf model files can be registered by this endpoint")
        if not candidate.is_file():
            raise FileNotFoundError("Model file does not exist inside the model directory")
        data = self._read()
        if any(item.get("name") == name for item in data["models"]):
            raise FileExistsError(f"Model already registered: {name}")
        item = {"name": name, "format": "gguf", "path": candidate.relative_to(self.root).as_posix()}
        data["models"].append(item)
        self._write(data)
        return item

    def unregister(self, name: str) -> bool:
        data = self._read()
        remaining = [item for item in data["models"] if item.get("name") != name]
        if len(remaining) == len(data["models"]):
            return False
        data["models"] = remaining
        self._write(data)
        # Unregistering removes metadata only. It never deletes model files.
        return True

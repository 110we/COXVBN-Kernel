"""Local JSON model registry. It stores metadata and never executes model files."""
import json
import os
from pathlib import Path


class ModelRegistry:
    def __init__(self, manifest: Path | None = None):
        root = Path(os.environ.get("COXVBN_MODEL_DIR", "./models"))
        self.root = root
        self.manifest = manifest or root / "registry.json"
        self.manifest.parent.mkdir(parents=True, exist_ok=True)
        if not self.manifest.exists():
            self.manifest.write_text(json.dumps({"models": []}, indent=2), encoding="utf-8")

    def list_models(self) -> list[dict]:
        data = json.loads(self.manifest.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise ValueError("Invalid model registry manifest")
        return data["models"]

    def get(self, name: str) -> dict | None:
        return next((m for m in self.list_models() if isinstance(m, dict) and m.get("name") == name), None)

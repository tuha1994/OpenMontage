"""Resolve public aliases without substituting a different provider or model."""
import os
from pathlib import Path

import yaml

CATALOG = yaml.safe_load((Path(__file__).resolve().parents[3] /
                          "config/fork/dreamina_models.yaml").read_text(encoding="utf-8"))


def resolve(inputs):
    backend = inputs.get("backend", os.getenv("DREAMINA_BACKEND", "cli"))
    if backend not in ("cli", "byteplus", "apimart"):
        raise ValueError("Unknown Dreamina backend")
    alias = inputs.get("model", os.getenv("DREAMINA_DEFAULT_MODEL", CATALOG["default"]))
    raw = inputs.get("model_id")
    if raw is not None:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("model_id must identify a backend model")
        if "model" in inputs and alias != "raw" and CATALOG["models"].get(alias, {}).get(backend) != raw:
            raise ValueError("Conflicting model and model_id")
        return backend, raw
    model = CATALOG["models"].get(alias, {}).get(backend)
    if not model:
        raise ValueError("No verified model mapping for the chosen backend")
    return backend, model

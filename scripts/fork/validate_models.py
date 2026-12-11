"""Validate the alias-to-backend mapping used by the Dreamina adapter."""
import argparse
from pathlib import Path

import yaml


def validate(data):
    if not isinstance(data, dict) or not isinstance(data.get("models"), dict):
        raise ValueError("models must be a mapping")
    models = data["models"]
    if not isinstance(data.get("default"), str) or data["default"] not in models:
        raise ValueError("default must identify a configured alias")
    for alias, item in models.items():
        if not isinstance(alias, str) or not alias.strip() or not isinstance(item, dict):
            raise ValueError("Invalid model entry")
        for backend in ("cli", "byteplus", "apimart"):
            if backend not in item:
                raise ValueError(f"{alias}: missing {backend} mapping (use null if unverified)")
            value = item[backend]
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{alias}: invalid {backend} mapping")
        if not any(item[key] for key in ("cli", "byteplus", "apimart")):
            raise ValueError(f"{alias}: no verified backend mapping")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    try:
        validate(yaml.safe_load(args.config.read_text(encoding="utf-8")))
    except (ValueError, OSError, yaml.YAMLError) as error:
        parser.exit(1, f"Invalid model config: {error}\n")


if __name__ == "__main__":
    main()

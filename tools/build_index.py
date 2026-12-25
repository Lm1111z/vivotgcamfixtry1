#!/usr/bin/env python3
"""Собирает extera-plugins.json — индекс репозитория плагинов exteraGram / AyuGram.

Берёт метаданные прямо из .plugin (как это делает приложение), считает sha256 и размер.
Запуск:  python3 tools/build_index.py
"""
import ast
import hashlib
import json
import pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "extera-plugins.json"
REPO_URL = "https://github.com/Lm1111z/vivotgcamfixtry1"


def metadata(path: pathlib.Path) -> dict:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    meta = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name.startswith("__") and name.endswith("__"):
                try:
                    meta[name] = ast.literal_eval(node.value)
                except Exception:
                    pass
    return meta


def plugin_entry(path: pathlib.Path) -> dict:
    meta = metadata(path)
    data = path.read_bytes()
    entry = {
        "id": meta["__id__"],
        "name": meta["__name__"],
        "version": meta["__version__"],
        "file": path.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "description": meta.get("__description__", ""),
        "author": meta.get("__author__", ""),
        "category": meta.get("__category__", []),
        "updated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }
    if meta.get("__app_version__"):
        entry["app_version"] = meta["__app_version__"]
    elif meta.get("__min_version__"):
        entry["app_version"] = ">=" + str(meta["__min_version__"])
    if meta.get("__sdk_version__"):
        entry["sdk_version"] = meta["__sdk_version__"]
    if meta.get("__icon__"):
        entry["icon"] = meta["__icon__"]
    return entry


def main() -> None:
    files = sorted(p for p in ROOT.glob("*.plugin"))
    plugins = [plugin_entry(p) for p in files]
    index = {
        "schema": 1,
        "name": "Vivo Round Cam Fix",
        "description": "Плагины для exteraGram / AyuGram: камера кружков на Vivo X300 и других телефонах на Camera X.",
        "homepage": REPO_URL,
        "plugins": plugins,
    }
    INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for entry in plugins:
        print(f"{entry['id']} {entry['version']} — {entry['size']} B, sha256 {entry['sha256'][:16]}…")


if __name__ == "__main__":
    main()

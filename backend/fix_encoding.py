"""Corrige etiquetas y textos del catálogo de estilos de Musicia.

Herramienta de mantenimiento: no hace nada al importarse. Se ejecuta a mano:

    python backend/fix_encoding.py
"""
from __future__ import annotations

import json
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().with_name("style_catalog.json")


def fix_catalog(path: Path = CATALOG_PATH) -> None:
    catalog = json.loads(path.read_text(encoding="utf-8"))
    for mod in catalog["modifiers"]:
        label = mod["label"]
        if "Bater" in label and "protagonistas" in label:
            mod["label"] = "Baterías protagonistas"
            mod["text"] = "con las baterías como protagonistas"
        if "Armon" in label and "coros" in label:
            mod["label"] = "Armonías y coros"
            mod["text"] = "con armonías y coros de fondo"
    path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Catálogo corregido: {path}")


if __name__ == "__main__":
    fix_catalog()

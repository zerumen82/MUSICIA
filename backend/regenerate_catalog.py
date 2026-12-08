"""Regenera el catálogo de estilos desde su copia de seguridad local.

Herramienta de mantenimiento: no hace nada al importarse. Necesita
`style_catalog_backup.json` (copia local, ignorada por git) junto al catálogo:

    python backend/regenerate_catalog.py
"""
from __future__ import annotations

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BACKUP_PATH = BASE_DIR / "style_catalog_backup.json"
CATALOG_PATH = BASE_DIR / "style_catalog.json"

# Cláusulas nuevas basadas en corpus real.
NEW_CLAUSES = {
    '4x4 (bombo a cada pulso)': 'a steady four-on-the-floor kick drum',
    'Doble bombo': 'aggressive double bass drumming',
    'A toda velocidad': 'a fast, energetic tempo',
    'Distorsionado': 'heavy distorted synths and guitars',
    'Baterías protagonistas': 'driving drums as the lead of the track',
    'Oscuro': 'a dark aggressive energy',
    'Épico': 'an epic, euphoric emotional lift throughout',
    'Melancólico': 'a melancholic, nostalgic emotional mood',
    'Luminoso': 'a bright, upbeat energy',
    'Voz susurrada': 'soft, whispered vocals',
    'Voz potente': 'powerful, commanding lead vocals',
    'Falsete': 'soaring falsetto vocals',
    'Voz gritada': 'raw, shouted vocals with grit',
    'Voz rapeada': 'rhythmic rapped verses',
    'Voz hablada': 'intimate, spoken passages',
    'Armonías y coros': 'rich vocal harmonies with ad-libs',
    'Tempo lento': 'a slow, laid-back tempo',
    'Tempo moderado': 'a steady mid-tempo feel',
    'Imparable (driving)': 'a relentless driving rhythm',
    'Pulso constante': 'a tight, steady pulse',
    'Himno': 'an anthemic, sing-along chorus',
    'Explosivo': 'explosive high-energy drops',
    'Con capas': 'layered, evolving textures',
    'Pegadizo': 'a catchy, memorable hook',
    'Riffs': 'punchy distorted guitar riffs',
    'Caja de ritmos': 'a raw, electronic drum-machine groove',
    'Contrabajo': 'a deep, upright bassline',
    'Sin voz': 'instrumental with no vocals',
}


def regenerate(backup: Path = BACKUP_PATH, target: Path = CATALOG_PATH) -> None:
    if not backup.is_file():
        raise FileNotFoundError(f"No existe la copia de seguridad: {backup}")
    catalog = json.loads(backup.read_text(encoding="utf-8-sig"))
    for mod in catalog["modifiers"]:
        if mod["label"] in NEW_CLAUSES:
            mod["clause"] = NEW_CLAUSES[mod["label"]]
            print(f"Actualizado: {mod['label']} -> {mod['clause']}")
    target.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Catálogo regenerado: {target}")


if __name__ == "__main__":
    regenerate()

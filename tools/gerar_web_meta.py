#!/usr/bin/env python3
"""gerar_web_meta.py - gera manifest, hub e resultados a partir dos JSONs do B3.

Uso (depois de rodar tools/exportar_web.py para cada camera):
  python tools/gerar_web_meta.py
  python tools/checar_dados.py
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

CAMERAS = [
    {
        "id": "cam-patio",
        "nome": "Pátio de içamento",
        "local": "Canteiro · câmera fixa",
        "modo": "replay",
        "dados": "data/cam-patio.json",
        "startAt_s": 9,
        "selo": "REPRODUÇÃO",
    },
    {
        "id": "cam-offshore",
        "nome": "Operação offshore",
        "local": "Conves de carga · replay validado",
        "modo": "replay",
        "dados": "data/cam-offshore.json",
        "startAt_s": 6,
        "selo": "REPRODUÇÃO",
    },
    {
        "id": "cam-ao-vivo",
        "nome": "Mesa ao vivo",
        "local": "Notebook da equipe · telemetria",
        "modo": "ao_vivo",
        "camera_id": "mesa-ao-vivo",
        "live_w": 640,
        "live_h": 480,
        "selo": "AO VIVO",
    },
]

RESULTADOS = [
    {
        "rotulo": "Erro de altura no transporte",
        "valor": "0,076 m",
        "detalhe": "Aceite ≤ 0,15 m · vídeo sintético 75°.",
        "aceito": True,
    },
    {
        "rotulo": "Pátio · alerta",
        "valor": "1 alerta",
        "detalhe": "Em 14,1 s, dentro do evento real (13,9–19,6 s).",
        "aceito": True,
    },
    {
        "rotulo": "Pátio · pós-pouso",
        "valor": "0 alertas",
        "detalhe": "Nenhuma zona fantasma após 28 s no run de 75°.",
        "aceito": True,
    },
    {
        "rotulo": "Offshore · corrida validada",
        "valor": "0 alertas",
        "detalhe": "1080 frames processados com prumo manual válido; nenhuma intrusão registrada.",
        "aceito": True,
    },
    {
        "rotulo": "FOV não calibrado",
        "valor": "conservador",
        "detalhe": "Gancho na sombra: altura pelo prumo e faixa amarela maior.",
        "aceito": True,
    },
    {
        "rotulo": "Carga perdida",
        "valor": "cinza",
        "detalhe": "Estado indeterminate; o site nunca mostra verde sem avaliação.",
        "aceito": True,
    },
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", default="web/public")
    a = ap.parse_args()
    raiz = Path(a.raiz)
    data = raiz / "data"

    manifest = {"versao": "2.0.0", "cameras": CAMERAS}
    (data / "manifest.json").write_text(
        json.dumps(manifest, separators=(",", ":"), ensure_ascii=False),
        encoding="utf8",
    )

    hub = []
    for cam in CAMERAS:
        if cam["modo"] == "ao_vivo":
            hub.append(
                {
                    "id": cam["id"],
                    "nome": cam["nome"],
                    "local": cam["local"],
                    "modo": cam["modo"],
                    "selo": cam["selo"],
                    "thumb": "",
                    "thumb_ini": 0,
                    "duracao_s": 0,
                    "linha_tempo": [],
                    "alertas_n": 0,
                    "camera_id": cam["camera_id"],
                    "live_w": cam["live_w"],
                    "live_h": cam["live_h"],
                }
            )
            continue

        doc = json.loads((raiz / cam["dados"]).read_text(encoding="utf8"))
        meta = doc["meta"]
        hub.append(
            {
                "id": cam["id"],
                "nome": cam["nome"],
                "local": cam["local"],
                "modo": cam["modo"],
                "selo": cam["selo"],
                "thumb": meta["thumb"],
                "thumb_ini": meta.get("thumb_ini", 0),
                "duracao_s": meta["duracao_s"],
                "linha_tempo": doc.get("linha_tempo", []),
                "alertas_n": len(doc.get("alertas", [])),
                "dados": cam["dados"],
            }
        )

    (data / "hub.json").write_text(
        json.dumps({"cameras": hub}, separators=(",", ":"), ensure_ascii=False),
        encoding="utf8",
    )

    resultados = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "itens": RESULTADOS,
    }
    (data / "resultados.json").write_text(
        json.dumps(resultados, indent=2, ensure_ascii=False),
        encoding="utf8",
    )

    print(f"ok manifest={len(CAMERAS)} cameras; hub={len(hub)}; resultados={len(RESULTADOS)}")


if __name__ == "__main__":
    main()

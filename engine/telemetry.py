"""Payloads de telemetria sem dependencia do motor (validos no contrato da API).

Usado quando nao ha avaliacao possivel, por exemplo perda de imagem de uma
camera ao vivo. O contrato so admite "sem avaliacao" como carga perdida +
risco indeterminate, sem zonas e sem IDs ativos.
"""


def payload_sem_imagem(
    frame_id: int,
    timestamp_ms: int,
    *,
    bbox_carga,
    escala_px_por_m: float,
    fonte_escala: str,
    fov_info: dict | None = None,
) -> dict:
    """Telemetria de quadro sem imagem: nunca representa "sem risco".

    Repete a ultima caixa conhecida apenas para o schema (status `lost`); nao
    marca pessoas, nao define zonas e nao zera alertas.
    """
    bbox = [int(v) for v in (bbox_carga or (0, 0, 0, 0))]
    if len(bbox) != 4:
        bbox = [0, 0, 0, 0]
    altura_px = max(1.0, float(escala_px_por_m))
    return {
        "frame_id": int(frame_id),
        "timestamp_ms": int(timestamp_ms),
        "vision": {
            "load": {
                "bbox": bbox,
                "status": "lost",
                "velocity_px_s": [0.0, 0.0],
            },
            "hook": {"point": None, "status": "lost"},
            "people": [],
        },
        "risk": {
            "scale": {"person_height_px": altura_px, "source": fonte_escala},
            "zones": [
                {"level": "red", "polygon": []},
                {"level": "yellow", "polygon": []},
            ],
            "risk": {
                "status": "indeterminate",
                "level": "none",
                "person_ids": [],
                "assessment": "unavailable",
            },
            "signals": [],
            "unassessed_person_ids": [],
        },
        "margem_conservadora_m": 0.0,
        "fov": None if fov_info is None else {
            "graus": fov_info["graus"],
            "fonte": fov_info["fonte"],
            "calibrado": fov_info["calibrado"],
            "incerteza_graus": fov_info["incerteza_graus"],
            "aviso": fov_info["aviso"],
            "nota": fov_info["nota"],
        },
    }

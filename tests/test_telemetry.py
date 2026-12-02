"""Testes do payload de telemetria de quadro sem imagem (contrato da API)."""
from app.schemas.telemetry import FrameTelemetry
from engine.telemetry import payload_sem_imagem

FOV = {
    "graus": 75.0, "fonte": "confirmado", "calibrado": True,
    "incerteza_graus": 2.0, "aviso": None, "nota": None,
    "foco_diverge_pct": 13.5,
}


def test_payload_sem_imagem_e_valido_no_contrato():
    payload = payload_sem_imagem(
        7, 1234, bbox_carga=(10.6, 20.2, 30.9, 40.1),
        escala_px_por_m=120.0, fonte_escala="homography_local_scale",
        fov_info=FOV,
    )
    FrameTelemetry.model_validate(payload)

    assert payload["vision"]["load"]["status"] == "lost"
    assert payload["vision"]["hook"] == {"point": None, "status": "lost"}
    assert payload["vision"]["people"] == []
    risk = payload["risk"]["risk"]
    assert risk == {
        "status": "indeterminate", "level": "none",
        "person_ids": [], "assessment": "unavailable",
    }
    assert all(zone["polygon"] == [] for zone in payload["risk"]["zones"])
    assert payload["fov"]["graus"] == 75.0


def test_payload_sem_imagem_aceita_bbox_ausente_e_fov_ausente():
    payload = payload_sem_imagem(
        0, 0, bbox_carga=None, escala_px_por_m=0.0,
        fonte_escala="homography_default",
    )
    FrameTelemetry.model_validate(payload)
    assert payload["vision"]["load"]["bbox"] == [0, 0, 0, 0]
    assert payload["risk"]["scale"]["person_height_px"] == 1.0
    assert payload["fov"] is None

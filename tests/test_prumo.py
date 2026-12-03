import json
from pathlib import Path

from engine.geo3d import Geo3D
from engine.geometry import PlanoHomografia
from engine.icada import Icada


def test_prumo_manual_nao_e_substituido_ao_depositar():
    icada = Icada([300.0, 400.0], (500.0, 300.0), 450.0, 1.0, tem_prumo=True)

    icada.on = True
    icada.hist = [(0.0, 1.0, 1.0, 0.4), (0.2, 1.0, 1.0, 0.4), (0.4, 1.0, 1.0, 0.4),
                  (0.6, 1.0, 1.0, 0.4), (0.8, 1.0, 1.0, 0.4), (1.0, 1.0, 1.0, 0.4)]
    icada, reancorou = icada.atualizar(1.1, 520.0, 340.0, 450.0, 150.0, z_cg=0.4, pos_chao=(5.0, 2.0))

    assert icada is False


def test_prumo_manual_permanece_o_mesimo_pixel_apos_reancoragem():
    icada = Icada([300.0, 400.0], (500.0, 300.0), 450.0, 1.0, tem_prumo=True)
    icada.on = True

    icada.hist = [(0.0, 1.0, 1.0, 0.4), (0.2, 1.0, 1.0, 0.4), (0.4, 1.0, 1.0, 0.4),
                  (0.6, 1.0, 1.0, 0.4), (0.8, 1.0, 1.0, 0.4), (1.0, 1.0, 1.0, 0.4)]
    icada.on, reancorou = icada.atualizar(1.1, 500.0, 300.0, 300.0, 150.0, z_cg=0.0, pos_chao=(1.0, 1.0))

    assert reancorou
    assert icada.prumo_px == [300.0, 400.0]


def test_prumo_manual_consistente_3d_homografia():
    raiz = Path(__file__).resolve().parents[1]
    calib = json.loads((raiz / "saida" / "cam-offshore_calib.json").read_text(encoding="utf-8"))
    c = calib["calibration"]

    g3 = Geo3D(c["ref_quad"], c["ref_size_m"], 1280, 720, fov_graus=70)
    plano = PlanoHomografia(c["ref_quad"], *c["ref_size_m"])

    px, py = c["plumb_point"]
    zc = g3.zc_por_altura(px, py, 0.0)
    F = g3.ponto(px, py, zc)[:2]

    g3.definir_prumo(c["load_bbox"], 0.5 * c["load_width_m"], F=F)

    u, v = g3.proj_h(F[0], F[1], 0.0)
    ponto_h = plano.chao(u, v)
    pixel_h = plano.pixel(*ponto_h)

    assert abs(u - px) < 0.01
    assert abs(v - py) < 0.01
    assert abs(pixel_h[0] - px) < 0.01
    assert abs(pixel_h[1] - py) < 0.01

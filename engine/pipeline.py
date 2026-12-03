"""Motor V.I.G.I.A. (versao modular, com publicacao opcional para a API).

Homografia planar + profundidade 3D (Geo3D): a carga no ar e projetada no chao pela pose da camera,
nao pela linha do prumo travada. A altura vem do prumo fundida com a escala suavizada da caixa, com peso
conforme a confianca; o pendulo 3D tem pivo no carrinho e raio por energia do balanco.

Quando a geometria 3D nao pode ser ancorada (ou com --sem-3d), o motor cai para o calculo 2d antigo.
"""
import argparse
import json
import math
import os
import statistics
import time
from collections import deque
from pathlib import Path
import cv2
import numpy as np
from shapely.geometry import Polygon
from ultralytics import YOLO
import calib_auto
from .config import (HOOK_BOX_PX, TOL_PERDA_CARGA, TOL_PERDA_GANCHO, JANELA, ALTURA_PESSOA_M,
                     C_VERDE, C_AMARELO, C_VERMELHO, C_AZUL, C_LARANJA, JANELA_BALANCO_S,
                     VEL_MIN_MOVIMENTO_MS, SIN_MAX,
                     FATOR_CARGA_ALTURA, ANGULO_MAX_GRAUS, THETA_PISO_GRAUS, TAU_DECAI_R_S,
                     PESO_ESCALA_OK, PESO_ESCALA_CONGELADO, LIM_CONSENSO_M, FATOR_ERRO_CONGELADO, PESO_GANCHO_CONSENSO, V_ICAMENTO_MAX_MS, TAU_ALTURA_GANCHO_S, LIM_DIVERGENCIA_ALTURA_M, GANCHO_RESIDUO_MAX_PX, ALTURA_MAX_GANCHO_M, GANCHO_DIVERGENCIA_REJEITA_M, S_MIN_M, S_MAX_M, S_FOLGA_PONTE_M, GANCHO_HISTERESE_N, V_SAIDA_ALTURA_MS, S_RECAL_Z_EXTRA_M, S_RECAL_DESVIO_MAX_M, S_RECAL_MIN_AMOSTRAS)
from .device import resolver_dispositivo
from .geometry import PlanoHomografia, coords_int
from .calibration import calibrar, marcar_carga_gancho
from .vision import Alvo, detectar_pessoas
from .risk import calcular_zonas, projetar, nivel_pessoa, calcular_sinais, margem_conservadora_m
from .fov import avaliar_fov
from .icada import Icada
from .evidence import GestorEvidencias
from .rendering import desenhar_zonas, desenhar_grade, desenhar_pessoa, desenhar_carga_cabo, desenhar_hud
from . import geo3d
from .source import ErroFonte, abrir_fonte, nome_calibracao
from .telemetry import payload_sem_imagem
from integration.publisher import Publisher


def parse():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="ine.mp4",
                    help="arquivo de video, indice de camera (0, 1) ou URL (rtsp://, http://)")
    ap.add_argument("--fonte", choices=("auto", "arquivo", "camera"), default="auto",
                    help="origem dos quadros; auto decide pelo valor de --video")
    ap.add_argument("--calib-nome", default=None,
                    help="nome base do arquivo de calibracao (ex.: celular-hotel)")
    ap.add_argument("--resolucao", default=None,
                    help="resolucao pedida a camera ao vivo, no formato LxA (ex.: 1280x720)")
    ap.add_argument("--fps-alvo", type=float, default=None,
                    help="fps pedido a camera ao vivo (o fps real e medido em execucao)")
    ap.add_argument("--timeout-sem-imagem", type=float, default=5.0,
                    help="segundos sem quadro novo ate declarar sem_imagem (ao vivo)")
    ap.add_argument("--backend-camera", choices=("auto", "dshow", "msmf", "v4l2"), default="auto",
                    help="backend do OpenCV para camera local (dshow/msmf no Windows)")
    ap.add_argument("--api-url", default=os.getenv("VIGIA_API_URL"), help="URL base da API (opcional)")
    ap.add_argument("--camera-id", default=os.getenv("VIGIA_CAMERA_ID", "camera-01"))
    ap.add_argument("--headless", action="store_true", help="sem janela; exige calibracao salva")
    ap.add_argument("--max-frames", type=int, default=None, help="limite opcional para testes")
    ap.add_argument("--modelo", default="yolo26n.pt")
    ap.add_argument("--imgsz", type=int, default=928)
    ap.add_argument("--conf", type=float, default=0.20)
    ap.add_argument("--device", default="auto",
                    help="auto (usa GPU NVIDIA se houver) | cuda | cpu | indice da GPU")
    ap.add_argument("--pular", type=int, default=3, help="detectar pessoas a cada N quadros")
    ap.add_argument("--saida", default="saida")
    ap.add_argument("--reusar-calib", "--reusar-calib-cena", dest="reusar_calib", action="store_true")
    ap.add_argument("--ja-icada", action="store_true", help="assume carga ja icada")
    ap.add_argument("--dump", action="store_true", help="grava frames.jsonl (contrato de dados)")
    ap.add_argument("--largura-carga", type=float, default=None, help="largura real da carga em metros")
    ap.add_argument("--alerta-so-em-movimento", action="store_true",
                    help="so alerta com a carga em movimento (padrao: carga suspensa parada tambem alerta)")
    ap.add_argument("--cliente", action="store_true", help="inicia no modo cliente (sem informacoes tecnicas)")
    ap.add_argument("--grade", action="store_true", help="mostra grade de 2 m no chao (validacao)")
    ap.add_argument("--fov", type=float, default=None,
                    help="FOV horizontal aprox. do celular em graus (3D, padrao 70); IGNORADO se o calib tem lente (a lente define o foco)")
    ap.add_argument("--gancho-sempre", action="store_true",
                    help="usa a altura pelo gancho mesmo com FOV NAO calibrado (padrao: so com FOV calibrado/confirmado, senao so o prumo; "
                         "com FOV errado o gancho piorou o erro em testes)")
    ap.add_argument("--fov-confirmado", action="store_true",
                    help="voce garante que o FOV em uso (--fov ou lente) e o da camera: incerteza +-2 graus e sem aviso permanente")
    ap.add_argument("--altura-carga", type=float, default=None,
                    help="altura (m) da BASE da carga icada, medida; sem isso usa o prumo/escala (3D)")
    ap.add_argument("--sem-3d", action="store_true", help="usa o calculo antigo (profundidade travada no prumo)")
    ap.add_argument("--altura-ponte", type=float, default=None,
                    help="altura (m) do carrinho / ponto de fixacao do cabo, medida; sem isso o cabo vale 4 m")
    ap.add_argument("--erro-altura", type=float, default=0.1,
                    help="erro de altura admitido (m): alonga a zona vermelha ao longo do raio da camera")
    ap.add_argument("--calib-auto", action="store_true",
                    help="chao em metros pelos 4 marcadores ArUco (ids 0-3, ver gerar_marcadores.py), sem clicar nos 4 cantos")
    ap.add_argument("--aruco-larg", type=float, default=4.0,
                    help="largura TOTAL (m) do retangulo, de borda externa a borda externa dos marcadores 0->1")
    ap.add_argument("--aruco-comp", type=float, default=6.0,
                    help="comprimento TOTAL (m), de borda externa a borda externa dos marcadores 1->2")
    ap.add_argument("--aruco-lado", type=float, default=0.15, help="lado do quadrado preto impresso (m), MEDIDO com regua")
    ap.add_argument("--lente", default=None,
                    help="'geocalib' (estima FOV/distorcao de 1 quadro) ou lente.json (calibrar_lente.py): corrige a distorcao")
    return ap.parse_args()


def main():
    args = parse()
    out = Path(args.saida)
    (out / "clipes").mkdir(parents=True, exist_ok=True)

    fonte = abrir_fonte(
        args.video, args.fonte,
        resolucao=args.resolucao, fps_alvo=args.fps_alvo,
        timeout_ler=0.25, backend=args.backend_camera,
    )
    calib_path = out / f"{nome_calibracao(args.video, args.calib_nome, fonte.ao_vivo)}_calib.json"
    if args.headless and not (args.reusar_calib and calib_path.exists()):
        raise SystemExit("--headless exige --reusar-calib e arquivo de calibracao existente")
    try:
        first = fonte.abrir()
    except ErroFonte as exc:
        raise SystemExit(f"ERRO: {exc}")
    H, W = first.shape[:2]
    fps_video = fonte.fps

    # ---- calibracao ----
    lente = None
    if args.reusar_calib and calib_path.exists():
        calib = json.loads(calib_path.read_text())
        if "ref_quad" not in calib["calibration"]:
            raise SystemExit("Calibracao antiga (sem homografia). Rode sem --reusar-calib.")
        if calib.get("lente"):                                   # a lente foi calibrada junto: reaplica sem GeoCalib/torch
            lente = calib_auto.Lente.de_dict(calib["lente"]).ajustar_para(W, H)
            first = lente.aplicar(first)
            print("[lente] correcao de distorcao reaplicada da calibracao salva")
    else:
        info_lente, auto = {}, None
        if args.lente:
            lente, info_lente = calib_auto.preparar_lente(args.lente, first)
            first = lente.aplicar(first)
            extra = f" | FOV horizontal {info_lente['hfov_graus']:.0f} graus" if "hfov_graus" in info_lente else ""
            print(f"[lente] {info_lente.get('fonte')}: distorcao k1={lente.dist[0]:+.3f}{extra}")
            if "sintet" in Path(args.video).name.lower():
                print("[lente] AVISO: video parece sintetico; lente/distorsao calibrada em camera real costuma piorar a geometria. Considere rodar sem --lente.")
        if args.calib_auto:
            auto = calib_auto.calibrar_aruco(
                first, args.aruco_larg, args.aruco_comp, args.aruco_lado,
                K=lente.K if lente else None, gravidade=info_lente.get("gravidade"),
                debug_path=out / "aruco_check.jpg")
            print(f"[aruco] {auto['n_marcadores']}/4 marcadores | erro de ajuste {auto['erro_rms_cm']:.1f} cm (rms), "
                  f"{auto['erro_max_cm']:.1f} cm (max) | confira {out / 'aruco_check.jpg'} e aperte G para ver a grade")
            if "desvio_chao_vs_gravidade_graus" in auto:
                print(f"[aruco] chao do ArUco vs gravidade do GeoCalib: {auto['desvio_chao_vs_gravidade_graus']:.1f} graus de diferenca")
        calib = calibrar(first, args.largura_carga, auto)
        calib["video"] = Path(args.video).name
        if lente:
            calib["lente"] = lente.para_dict()
            calib["lente_fonte"] = info_lente.get("fonte")           # origem do FOV (arquivo/geocalib): vira aviso quando nao calibrado
        if auto:
            calib["aruco"] = {k: auto[k] for k in ("n_marcadores", "erro_rms_cm", "erro_max_cm")}
        calib_path.write_text(json.dumps(calib, indent=2))
    c = calib["calibration"]
    _bb = c["load_bbox"]
    prumo_chk = c.get("plumb_point") or [(_bb[0] + _bb[2]) / 2.0, float(_bb[3])]
    largura_m = args.largura_carga or c.get("load_width_m") or 1.5

    q = c["ref_quad"]
    cr = [(q[(i + 1) % 4][0] - q[i][0]) * (q[(i + 2) % 4][1] - q[(i + 1) % 4][1])
          - (q[(i + 1) % 4][1] - q[i][1]) * (q[(i + 2) % 4][0] - q[(i + 1) % 4][0]) for i in range(4)]
    if not (all(v > 0 for v in cr) or all(v < 0 for v in cr)):
        raise SystemExit("Os 4 cantos do chao estao CRUZADOS (ordem errada). Clique em sequencia ao redor do "
                         "retangulo: Sup-Esq -> Sup-Dir -> Inf-Dir -> Inf-Esq. Rode de novo sem --reusar-calib.")
    plano = PlanoHomografia(c["ref_quad"], *c["ref_size_m"])
    deck_px = Polygon(c["deck_polygon"]).buffer(0)
    deck_w = Polygon([plano.chao(x, y) for x, y in c["deck_polygon"]]).buffer(0)     # conves em metros
    if deck_w.is_empty:
        raise SystemExit("Poligono do conves invalido apos a homografia. Refaca a calibracao.")
    deck_w = deck_w.intersection(plano.semiplano_valido()).buffer(0)         # nunca alem do horizonte
    if deck_w.is_empty:
        raise SystemExit("Conves fica todo alem do horizonte da homografia. Refaca os 4 cantos do chao.")
    yh = plano.y_horizonte(W / 2.0)
    yh_txt = f"{yh:.0f}" if yh is not None else "n/d"
    print(f"[calibracao] horizonte da homografia em y={yh_txt}px (imagem {H}px); prumo y={prumo_chk[1]:.0f}px; "
          f"conves y de {min(p[1] for p in c['deck_polygon']):.0f} a {max(p[1] for p in c['deck_polygon']):.0f}")
    if yh is not None and yh > min(prumo_chk[1], min(p[1] for p in c["deck_polygon"])) - 0.1 * H:
        print("[calibracao] ATENCAO: horizonte muito perto da carga/conves -> zonas distorcidas. Marque os 4 cantos "
              "num retangulo MAIOR, em torno da area da carga, e confira as medidas reais (largura x comprimento).")
    deck_ok = deck_w.buffer(0.5)                    # area de piso confiavel (pe fora dela = nao avaliado)
    minx, miny, maxx, maxy = deck_px.bounds
    rect = (max(0, int(minx)), max(0, int(miny)), min(W, int(maxx)), min(H, int(maxy)))

    # ---- carga, gancho, prumo ----
    carga, gancho = Alvo(alpha=0.6), Alvo(alpha=0.7)
    carga.iniciar(first, c["load_bbox"])
    if c.get("hook_point"):
        hx0, hy0 = c["hook_point"]
        gancho.iniciar(first, [hx0 - HOOK_BOX_PX / 2, hy0 - HOOK_BOX_PX / 2,
                               hx0 + HOOK_BOX_PX / 2, hy0 + HOOK_BOX_PX / 2])
    if not fonte.ao_vivo:
        fonte.rebobinar()                # ao vivo o primeiro quadro ja foi consumido

    bb0 = c["load_bbox"]
    c0 = ((bb0[0] + bb0[2]) / 2.0, (bb0[1] + bb0[3]) / 2.0)
    tem_prumo = bool(c.get("plumb_point"))                       # sem clique: so da p/ detectar por deslocamento
    prumo_px = c.get("plumb_point") or [c0[0], float(bb0[3])]   # sem clique: carga apoiada no chao
    if tem_prumo:
        print(f"[calibracao] PRUMO MANUAL recebido: x={prumo_px[0]:.1f}px y={prumo_px[1]:.1f}px")
    else:
        print("[calibracao] PRUMO nao clicado: usando a base da carga como fallback")

    def prumo_m_no_piso(g3_, px=None, py=None):
        """Ponto real do prumo no chão usando o raio 3D da câmera."""
        if g3_ is None:
            return None
        px = prumo_px[0] if px is None else px
        py = prumo_px[1] if py is None else py
        zc = g3_.zc_por_altura(float(px), float(py), 0.0)
        if zc is not None and zc > 0.3:
            X, Y, _ = g3_.ponto(float(px), float(py), zc)
            if np.isfinite(X) and np.isfinite(Y):
                return (float(X), float(Y))
        return plano.chao(float(px), float(py))

    args.device, desc_dev = resolver_dispositivo(args.device)
    fov_explicito = args.fov is not None
    if args.fov is None:
        args.fov = 70.0
    args.half = args.device != "cpu"                 # FP16 so na GPU: ~2x mais rapido
    print(f"[processamento] {desc_dev}" + (" | FP16" if args.half else ""))

    # ---- geometria 3D: posicao da carga NO AR -> ponto do chao embaixo dela ----
    g3, pend, alt3, alt_g, fov_info, fusao = None, None, None, None, None, None
    gancho_ativo = False

    def criar_gancho(g3_, pend_, largura_):
        """AlturaGancho + FusaoAltura. S da calibracao so entra se plausivel; recalibra no inicio do icamento."""
        ag = geo3d.AlturaGancho(g3_, pend_.S, 0.5 * largura_, altura_ponte=args.altura_ponte, hmax=ALTURA_MAX_GANCHO_M,
                                tau=TAU_ALTURA_GANCHO_S, vmax=V_ICAMENTO_MAX_MS, resid_max=GANCHO_RESIDUO_MAX_PX,
                                s_min=S_MIN_M, s_max=S_MAX_M, folga_ponte=S_FOLGA_PONTE_M, recal_z_extra=S_RECAL_Z_EXTRA_M,
                                recal_desvio=S_RECAL_DESVIO_MAX_M, recal_min=S_RECAL_MIN_AMOSTRAS)
        fu = geo3d.FusaoAltura(LIM_DIVERGENCIA_ALTURA_M, GANCHO_DIVERGENCIA_REJEITA_M, PESO_GANCHO_CONSENSO,
                               GANCHO_HISTERESE_N, V_SAIDA_ALTURA_MS)
        return ag, fu

    if not args.sem_3d:
        try:
            _len = calib.get("lente")
            g3 = geo3d.Geo3D(c["ref_quad"], c["ref_size_m"], W, H,
                             K=_len["camera_matrix"] if isinstance(_len, dict) else None, fov_graus=args.fov)
            if args.ja_icada and args.altura_carga is None:
                print("[3D] --ja-icada sem --altura-carga: sem carga apoiada para ancorar o prumo. 3D desligado.")
                g3 = None
            elif not g3.definir_prumo(bb0, 0.5 * largura_m, F=(prumo_m_no_piso(g3) if tem_prumo else None)):
                print("[3D] nao consegui ancorar a carga no chao calibrado (base fora do chao). 3D desligado.")
                g3 = None
            tam_ok = False
            if g3 is not None:
                try:                                          # carga apoiada no quadro de calibracao = profundidade conhecida
                    tam_ok = bool(g3.calibrar_tamanho(bb0))
                except Exception:                             # noqa: BLE001
                    tam_ok = False
                pend = geo3d.Pendulo3D(g3, bb0, c.get("hook_point"), 0.5 * largura_m, altura_ponte=args.altura_ponte,
                                       erro_altura=args.erro_altura, theta_max_deg=ANGULO_MAX_GRAUS,
                                       theta_piso_deg=THETA_PISO_GRAUS,
                                       prumo_m=(prumo_m_no_piso(g3) if tem_prumo else None))
                alt3 = geo3d.AlturaCarga(g3, 0.5 * largura_m)
                if args.altura_carga is None:                        # altura pelo gancho (cabo de comprimento conhecido)
                    alt_g, fusao = criar_gancho(g3, pend, largura_m)
                fov_info = avaliar_fov(g3, c["ref_quad"], c["ref_size_m"], W, calib.get("lente_fonte"), bool(calib.get("lente")),
                                       confirmado=args.fov_confirmado)
                print(f"[fov] {fov_info['graus']:.0f} graus ({fov_info['fonte']}), incerteza +-{fov_info['incerteza_graus']:.1f}"
                      + (f" | diagnostico: foco da lente x homografia {fov_info['foco_diverge_pct']:.1f}% (nao entra na incerteza)"
                         if fov_info["foco_diverge_pct"] is not None else ""))
                if fov_explicito and isinstance(calib.get("lente"), dict):
                    print("[fov] --fov IGNORADO: o calib tem lente e ela define o foco (remova a lente do calib para usar --fov)")
                if fov_info["aviso"]:
                    print(f"[fov] AVISO: {fov_info['aviso']}")
                if fov_info["nota"]:
                    print(f"[fov] nota: {fov_info['nota']}")
                gancho_ativo = bool(fov_info["calibrado"] or args.gancho_sempre)
                if alt_g is None:
                    print("[3D] altura da carga: so prumo (altura medida informada)")
                elif not gancho_ativo:
                    print("[3D] altura da carga: PRUMO. O gancho roda em sombra (so decide se a carga apoiou): o FOV nao esta calibrado e, com FOV errado, "
                          "o gancho piorou o erro. Use tabuleiro ou --fov-confirmado (ou --gancho-sempre) para liga-lo.")
                elif alt_g.S is None:
                    print(f"[3D] altura da carga: prumo; gancho DESLIGADO ate recalibrar S no icamento "
                          f"(S da calibracao {('%.2f m' % pend.S) if pend.S else 'indisponivel'} e implausivel)")
                else:
                    print(f"[3D] altura da carga: prumo + gancho (S={alt_g.S:.2f} m da calibracao; recalibra no icamento)")
                print("[3D] " + g3.resumo() + " | altura da carga por "
                      + ("valor medido" if args.altura_carga is not None else "prumo (escala so por consenso)")
                      + (f" | escala calibrada k={g3.k_tam:.2f} m" if tam_ok else " | escala por tamanho indisponivel")
                      + (f" | gancho a {pend.S:.2f} m do centro da carga" if pend.S else " | SEM gancho: raio so por deslocamento")
                      + (f" | ponte {args.altura_ponte:g} m" if args.altura_ponte else " | ponte NAO informada: cabo = 4 m"))
        except Exception as e:                                       # noqa: BLE001  (nunca derruba o ao vivo)
            print(f"[3D] desligado por erro: {e}")
            g3, pend, alt3, alt_g, fov_info, fusao = None, None, None, None, None, None
            gancho_ativo = False

    def no_chao3(px, py, zc):
        """Ponto do chao (m) embaixo do pixel (px, py) de um objeto a profundidade zc; sem 3D, usa homografia."""
        if g3 is not None and zc is not None:
            X, Y, _ = g3.ponto(px, py, zc)
            return (X, Y)
        return plano.chao(px, py)

    model = YOLO(args.modelo)
    if args.half:                                    # aquecimento: a 1a inferencia na GPU e lenta
        model.predict(np.zeros((args.imgsz, args.imgsz, 3), np.uint8), imgsz=args.imgsz,
                      device=args.device, half=True, verbose=False)
    gestor = GestorEvidencias(fps_video, (W, H), out / "clipes")
    dump = open(out / "frames.jsonl", "w") if args.dump else None

    ic = Icada(prumo_px, c0, bb0[3], largura_m, tem_prumo=tem_prumo, ja_icada=args.ja_icada)
    icada = ic.on
    hist = deque()
    off_cabo = None                                 # (dx, dy) px da carga em relacao ao gancho (quadros bons)
    trilha = deque(maxlen=int(fps_video * 2))
    L_ema, R_atual, t_R = None, 0.0, 0.0             # metros, metros, instante da ultima atualizacao de R
    vel_g = (0.0, 0.0)                              # velocidade da carga no chao (m/s), suavizada
    fator_carga = 2
    mostrar_grade = args.grade
    pessoas, frame_id = [], 0
    fps_ema, t_prev = fps_video, time.time()
    m = {"marg": [], "gancho_usado": 0, "frames": 0, "indeterminado": 0, "aproximado": 0, "com_gancho": 0, "angulos": [], "fps": [],
         "fusao": 0, "congelado": 0, "divergencia": 0, "erro_h": []}

    if not args.headless:
        cv2.namedWindow(JANELA, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    tecnico, tela_cheia = not args.cliente, False
    print("Rodando. Q sai | ESPACO pausa | R remarca | 1/2/3 altura da carga | G grade 2 m | H oculta/mostra info tecnica | F tela cheia")

    publisher = (Publisher(args.api_url, args.camera_id,
                           source_mode="camera" if fonte.ao_vivo else "video")
                 if args.api_url else None)
    if publisher:
        gestor.on_clip_closed = publisher.clip

    # estado de perda de imagem (ao vivo): nunca vira "sem risco"
    ultimo_frame_bom = None
    ultimo_bbox = [int(v) for v in bb0]
    ultimo_frame_mono = time.monotonic()
    em_sem_imagem = False
    ultimo_log_sem = -1e9
    ultimo_envio_sem = -1e9

    try:
        while True:
            if args.max_frames is not None and m["frames"] >= args.max_frames:
                break
            ok, frame, t = fonte.ler()
            if not ok:
                if not fonte.ao_vivo:
                    break
                agora = time.monotonic()
                sem_ha = agora - ultimo_frame_mono
                if sem_ha < args.timeout_sem_imagem:
                    continue
                em_sem_imagem = True
                if agora - ultimo_log_sem >= 10.0:
                    print(f"[fonte] SEM IMAGEM ha {sem_ha:.1f}s; tentando reconectar...", flush=True)
                    ultimo_log_sem = agora
                if not args.headless:
                    base = ultimo_frame_bom if ultimo_frame_bom is not None else np.zeros((H, W, 3), np.uint8)
                    tela = base.copy()
                    cv2.rectangle(tela, (0, 0), (W - 1, H - 1), C_VERMELHO, 10)
                    desenhar_hud(tela, "SEM IMAGEM", C_VERMELHO,
                                 [f"Sem quadro novo ha {sem_ha:.1f} s",
                                  "Verifique camera, cabo ou rede"],
                                 [], fps_ema, False, len(gestor.alertas), tecnico)
                    cv2.imshow(JANELA, tela)
                    if (cv2.waitKey(1) & 0xFF) == ord("q"):
                        break
                if agora - ultimo_envio_sem >= 1.0:
                    payload = payload_sem_imagem(
                        frame_id, int(t * 1000), bbox_carga=ultimo_bbox,
                        escala_px_por_m=ALTURA_PESSOA_M * plano.px_por_metro_em(prumo_px[1]),
                        fonte_escala=plano.fonte, fov_info=fov_info)
                    frame_id += 1       # telemetria sem_imagem consome um id (API exige ids crescentes)
                    if dump:
                        dump.write(json.dumps(payload) + "\n")
                    if publisher:
                        publisher.frame(payload)
                    ultimo_envio_sem = agora
                continue
            if em_sem_imagem:
                print(f"[fonte] imagem restabelecida apos {time.monotonic() - ultimo_frame_mono:.1f}s", flush=True)
                em_sem_imagem = False
                t_prev = time.time()
            ultimo_frame_mono = time.monotonic()
            if lente is not None:
                frame = lente.aplicar(frame)
            ultimo_frame_bom = frame

            carga.atualizar(frame)
            gancho.atualizar(frame)
            carga_ok = carga.tracker is not None and carga.perdido <= TOL_PERDA_CARGA
            gancho_ok = gancho.tracker is not None and gancho.perdido <= TOL_PERDA_GANCHO

            # ---- coerencia fisica: a carga pende ABAIXO do gancho, com no maximo ~35 graus ----
            if carga_ok and gancho_ok:
                hb, lb = gancho.box, carga.box
                dxc = (lb[0] + lb[2]) / 2 - (hb[0] + hb[2]) / 2
                dyc = (lb[1] + lb[3]) / 2 - (hb[1] + hb[3]) / 2
                if dyc > 0.5 * carga.ref_wh[1] and abs(dxc) <= 0.7 * dyc:
                    if abs(dxc) <= 0.4 * dyc:                        # quadro bom: aprende o deslocamento
                        off_cabo = (dxc, dyc) if off_cabo is None else (0.8 * off_cabo[0] + 0.2 * dxc,
                                                                        0.8 * off_cabo[1] + 0.2 * dyc)
                elif off_cabo is not None:                           # rastreador derivou: reancora no cabo
                    rw, rh = carga.wh
                    ncx, ncy = (hb[0] + hb[2]) / 2 + off_cabo[0], (hb[1] + hb[3]) / 2 + off_cabo[1]
                    carga.iniciar(frame, [ncx - rw / 2, ncy - rh / 2, ncx + rw / 2, ncy + rh / 2])
                    hist.clear()
                    trilha.clear()

            if frame_id % max(1, args.pular) == 0:
                pessoas = detectar_pessoas(model, frame, rect, args)
                plano.atualizar_escala(pessoas)
            px_m = plano.px_por_metro_em(prumo_px[1])      # escala LOCAL na linha do chao da carga
            m_px = 1.0 / px_m

            estado, cor_estado, status, nivel_geral = "MONITORANDO", C_VERDE, "monitoring", "green"
            info, sinais, vermelha, amarela = [], [], Polygon(), Polygon()
            verm_px, amar_px = [], []
            ids_vermelho, niveis, ativos, dur = [], {}, set(), {}
            nao_avaliados = []
            angulo, aprox, vel = None, False, (0.0, 0.0)
            risk_assessment, esc_px = "homography_2d", ALTURA_PESSOA_M * px_m
            z_prumo, z_esc, z_cg, conf_esc, erro_h = None, None, None, 0.0, args.erro_altura
            prumo_ok, lw = True, 0.0
            z_gancho, div_h, fonte_z, marg_cons, gancho_rej, z_sombra = None, 0.0, "prumo", 0.0, False, None

            if carga_ok:
                bx1, by1, bx2, by2 = carga.box
                lw, lh = bx2 - bx1, by2 - by1
                cx, cy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
                zc3, z_cg = None, 0.5 * largura_m                   # profundidade 3D (m no eixo da camera) e altura do centro
                if g3 is not None:
                    if args.altura_carga is not None:
                        z_cg = (args.altura_carga if icada else 0.0) + 0.5 * largura_m
                        risk_assessment = "geo3d_altura_medida"
                    elif alt3 is not None:
                        z_cg = alt3.atualizar(cx, cy, lw, icada)    # altura pelo prumo; congela se a carga anda de lado
                        prumo_ok = alt3.ok
                        if not prumo_ok:
                            erro_h *= FATOR_ERRO_CONGELADO          # prumo congelou: incerteza maior
                    z_prumo = z_cg
                    if alt_g is not None and args.altura_carga is None:
                        if not icada:
                            alt_g.reset()
                            fusao.reset()
                        else:
                            hk_e, z_g, g_ok = None, None, False
                            if gancho_ok:
                                gb_ = gancho.box
                                hk_e = ((gb_[0] + gb_[2]) / 2.0, (gb_[1] + gb_[3]) / 2.0)
                            if hk_e is not None and (by1 - hk_e[1]) > 5:     # gancho visivel e acima da carga
                                z_g, g_ok, _sig = alt_g.atualizar(t, cx, cy, hk_e, icada, z_prumo, prumo_ok)
                            z_gancho = z_g if g_ok else None
                            z_f, div_f, fonte_f, rej_f = fusao.atualizar(t, z_prumo, prumo_ok, z_gancho, g_ok, alt_g.versao)
                            z_sombra, div_h = z_f, div_f
                            if gancho_ativo:                                 # FOV calibrado/confirmado (ou --gancho-sempre): usa o gancho
                                z_cg, fonte_z, gancho_rej = z_f, fonte_f, rej_f
                                if fonte_z != "prumo":
                                    m["gancho_usado"] += 1
                            else:                                            # FOV nao calibrado: so prumo na geometria (gancho em sombra)
                                fonte_z = "prumo(fov nao calibrado)"
                    z_base = z_cg
                    # ---- 2a estimativa: tamanho aparente da caixa (escala ja suavizada em Alvo) ----
                    if (icada and g3.k_tam is not None and carga.escala_ok
                            and args.altura_carga is None):
                        zc_e = g3.zc_por_tamanho(lw, alpha=1.0)
                        if zc_e is not None and zc_e > 0.3:
                            z_esc = float(g3.ponto(cx, cy, zc_e)[2])
                    if z_esc is not None:
                        diverg = abs(z_esc - z_base)
                        if diverg <= LIM_CONSENSO_M:
                            # consenso: a escala da um voto pequeno; nunca assume (o CSRT nao mede aproximacao)
                            conf_esc = PESO_ESCALA_CONGELADO if not prumo_ok else PESO_ESCALA_OK
                            z_cg = (1 - conf_esc) * z_base + conf_esc * z_esc
                            risk_assessment = "geo3d_pendulum+scale"
                        else:
                            # discordancia: escala e ruidosa (perspectiva/rotacao da caixa) -> ignora e sinaliza
                            m["divergencia"] += 1
                            risk_assessment = "geo3d_pendulum"
                    elif args.altura_carga is None:
                        risk_assessment = "geo3d_pendulum"
                    zc3 = g3.zc_por_altura(cx, cy, z_cg)
                    if zc3 is not None and zc3 > 0.3:
                        px_m = g3.px_por_metro(zc3)                 # escala NA PROFUNDIDADE da carga (nao na linha do prumo)
                        m_px = 1.0 / px_m
                    else:
                        zc3 = None
                hist.append((t, cx, cy))
                trilha.append((int(cx), int(cy)))
                while hist and t - hist[0][0] > JANELA_BALANCO_S:
                    hist.popleft()

                ref = next((h for h in hist if t - h[0] <= 0.5), hist[0])
                if t - ref[0] > 1e-3:
                    vel = ((cx - ref[1]) / (t - ref[0]), (cy - ref[2]) / (t - ref[0]))
                vel_ms = (vel[0] * m_px, vel[1] * m_px)

                # carga SUSPENSA:
                #  - com prumo clicado: base da caixa acima da linha do chao sob ela (histerese; apoiar desliga)
                #  - sem prumo (ESC): a elevacao nao existe como medida -> liga ao deslocar >25% da altura (trava)
                # ---- pivo e carga no chao (metros, via homografia ou 3D) ----
                load_g = no_chao3(cx, cy, zc3)
                ref_dt = t - ref[0]
                if ref_dt > 1e-3:
                    g_ref = no_chao3(ref[1], ref[2], zc3)
                    load_g_h = g3_para_homografia(g3, plano, load_g) if g3 is not None else load_g
                    g_ref_h = g3_para_homografia(g3, plano, g_ref) if g3 is not None else g_ref
                    vg = ((load_g_h[0] - g_ref_h[0]) / ref_dt,
                          (load_g_h[1] - g_ref_h[1]) / ref_dt)
                    vel_g = (0.7 * vel_g[0] + 0.3 * vg[0], 0.7 * vel_g[1] + 0.3 * vg[1])
                carga_movendo = (math.hypot(*vel_g) > VEL_MIN_MOVIMENTO_MS                # lateral, no chao
                                 or abs(vel_ms[1]) > VEL_MIN_MOVIMENTO_MS)                # subida/descida (vertical)
                # carga SUSPENSA: regra de pixels + carga APOIADA de fato (altura baixa e parada numa janela de ~1 s; engine/icada.py).
                # A altura do apoio usa a medida do gancho mesmo em modo sombra (FOV nao calibrado): so decide "esta no chao?".
                z_apoio = z_sombra if z_sombra is not None else z_cg
                icada, reanc = ic.atualizar(t, cx, cy, by2, lh, z_apoio if g3 is not None else None,
                                            g3_para_homografia(g3, plano, load_g) if g3 is not None else load_g)
                prumo_px, c0 = ic.prumo_px, ic.c0
                if tem_prumo and g3 is not None and not icada:
                    load_g = (g3.F[0], g3.F[1])

                elev, desloc = prumo_px[1] - by2, math.hypot(cx - c0[0], cy - c0[1])      # so para o painel tecnico
                if reanc:                                                    # depositada: novo ponto de repouso para o proximo icamento
                    if g3 is not None:
                        try:
                            g3.definir_prumo(carga.box, 0.5 * largura_m, F=(prumo_m_no_piso(g3) if tem_prumo else None))
                            g3.calibrar_tamanho(carga.box)                  # recalibra a escala com a carga reapoiada
                            pend = geo3d.Pendulo3D(g3, carga.box, None, 0.5 * largura_m, altura_ponte=args.altura_ponte,
                                                   erro_altura=args.erro_altura, theta_max_deg=ANGULO_MAX_GRAUS,
                                                   theta_piso_deg=THETA_PISO_GRAUS,
                                                   prumo_m=(prumo_m_no_piso(g3) if tem_prumo else None))
                            alt3 = geo3d.AlturaCarga(g3, 0.5 * largura_m)
                            if args.altura_carga is None:
                                alt_g, fusao = criar_gancho(g3, pend, largura_m)
                        except Exception as e:                               # noqa: BLE001
                            print(f"[3D] reancoragem apos apoiar falhou: {e}")
                    if alt_g is not None:
                        alt_g.reset()
                        fusao.reset()
                    R_atual = 0.0
                pivo, hook_pt, com_gancho = load_g, None, False
                if gancho_ok:
                    gb = gancho.box
                    hook_pt = ((gb[0] + gb[2]) / 2.0, (gb[1] + gb[3]) / 2.0)
                    L_px = by1 - hook_pt[1]
                    com_gancho = L_px > 5
                st3, ext_zona = None, None
                if com_gancho and pend is not None and zc3 is not None:
                    st3 = pend.estado(t, cx, cy, hook_pt, z_cg, erro_h=erro_h)
                if st3 is not None and st3.get("theta_deg") is not None:
                    # pendulo 3D: pivo = ponto do chao sob o CARRINHO (nao o gancho); R = L sen(amplitude), so cresce se balanca
                    L_ema, angulo, pivo, ext_zona = st3["L"], st3["theta_deg"], st3["pivo"], st3["ext"]
                    m["com_gancho"] += 1
                    m["angulos"].append(angulo)
                    R_alvo = st3["R"]
                elif com_gancho and g3 is None:                      # --sem-3d: calculo antigo
                    L = max(0.5, L_px * m_px)                        # cabo em metros (escala humana)
                    L_ema = L if L_ema is None else 0.8 * L_ema + 0.2 * L
                    angulo = math.degrees(math.atan2(abs(cx - hook_pt[0]), L_px))
                    pivo = no_chao3(hook_pt[0], hook_pt[1], zc3)     # pendulo gira em torno do gancho
                    m["com_gancho"] += 1
                    m["angulos"].append(angulo)
                    R_alvo = L_ema * SIN_MAX
                else:                                                # sem gancho valido: so o deslocamento observado
                    aprox = True
                    L_fb = L_ema if L_ema is not None else FATOR_CARGA_ALTURA[fator_carga] * max(lh * m_px, 0.5)
                    xs = [h[1] for h in hist]
                    R_obs = (max(xs) - min(xs)) / 2 * m_px if len(xs) > 3 else 0.0
                    R_alvo = max(L_fb * SIN_MAX, R_obs) if g3 is None else max(
                        R_obs, L_fb * math.sin(math.radians(THETA_PISO_GRAUS)))
                dt_R, t_R = max(0.0, t - t_R), t
                R_atual = R_alvo if R_alvo > R_atual else R_alvo + (R_atual - R_alvo) * math.exp(-dt_R / TAU_DECAI_R_S)

                meia_carga = 0.5 * math.hypot(largura_m, largura_m)
                load_g_h = g3_para_homografia(g3, plano, load_g) if g3 is not None else load_g
                pivo_h = g3_para_homografia(g3, plano, pivo) if g3 is not None else pivo
                chao_px = plano.pixel(*load_g_h)

                if icada:
                    if conf_esc > 0:
                        m["fusao"] += 1
                    if not prumo_ok:
                        m["congelado"] += 1
                    if z_cg is not None:
                        m["erro_h"].append(erro_h)
                    if g3 is not None and z_cg is not None and fov_info is not None:
                        marg_cons = margem_conservadora_m(fov_info["incerteza_graus"], div_h,
                                                          g3.elevacao_tan(load_g[0], load_g[1], z_cg))
                        m["marg"].append(marg_cons)
                    vermelha, amarela = calcular_zonas(deck_w, pivo_h, load_g_h, R_atual, meia_carga, vel_g, ext_zona, marg_cons)
                    verm_px, amar_px = projetar(plano, vermelha), projetar(plano, amarela)
                    for p in pessoas:
                        niveis[id(p)] = nivel_pessoa(plano, p, vermelha, amarela, deck_ok)
                    ids_vermelho = [p["id"] for p in pessoas if niveis[id(p)] == "red"]
                    nao_avaliados = [p["id"] for p in pessoas if niveis[id(p)] == "unknown"]
                    ids_timer = [i for i in ids_vermelho if i >= 0]          # sem ID nao ha contagem individual
                    ids_fora = [p["id"] for p in pessoas if p["id"] >= 0 and niveis[id(p)] != "red"]
                    ativos, novos, dur = gestor.exposicao(
                        t, ids_timer, ids_fora, liberada=(carga_movendo or not args.alerta_so_em_movimento))
                    em_zona = [p for p in pessoas if niveis[id(p)] in ("red", "yellow")]
                    sinais = calcular_sinais(angulo, vel_ms, em_zona)

                    if any(v == "yellow" for v in niveis.values()):
                        estado, cor_estado, nivel_geral = "AVISO: PESSOA NA ZONA AMARELA", C_AMARELO, "yellow"
                    if ids_vermelho:
                        estado, cor_estado, nivel_geral = "PESSOA NA ZONA VERMELHA", C_VERMELHO, "red"
                    if ativos:
                        estado, cor_estado, status = "ALERTA CRITICO: PESSOA NA ZONA VERMELHA!", C_VERMELHO, "intrusion_detected"
                    if novos:
                        gestor.disparar({
                            "frame_id": frame_id, "timestamp_ms": int(t * 1000), "person_ids": sorted(novos),
                            "level": "red", "assessment": risk_assessment,
                            "approximate": bool(aprox or (fov_info is not None and fov_info["aviso"])),
                            "scale": {"person_height_px": round(esc_px, 1), "source": plano.fonte},
                            "swing_radius_m": round(R_atual, 2), "load_moving": bool(carga_movendo),
                            "unassessed_people": len(nao_avaliados), "signals": sinais})
                        if publisher:
                            publisher.alert(gestor.alertas[-1])
                        (out / "alertas.json").write_text(json.dumps(gestor.alertas, indent=2))
                else:
                    estado, cor_estado = (
                        "AGUARDANDO ICAMENTO (carga apoiada)" if tem_prumo
                        else "AGUARDANDO MOVIMENTO (sem prumo: mexa a carga ou use --ja-icada)",
                        C_AZUL,
                    )

                # ---- desenho ----
                cv2.polylines(frame, [np.array(c["deck_polygon"], np.int32)], True, C_AZUL, 2, cv2.LINE_AA)
                if mostrar_grade:
                    desenhar_grade(frame, plano, deck_w)
                if icada:
                    desenhar_zonas(frame, verm_px, amar_px)
                desenhar_carga_cabo(frame, carga.box, hook_pt if com_gancho else None, angulo, aprox,
                                    list(trilha), chao_px, tecnico, prumo_px=prumo_px)
                for p in pessoas:
                    desenhar_pessoa(frame, p, niveis.get(id(p), "green"), dur.get(p["id"], 0.0), tecnico)

                d_prumo = f"{z_prumo:.2f} m" if z_prumo is not None else "n/d"
                d_esc = f"{z_esc:.2f} m" if z_esc is not None else "n/d"
                d_linha = (f"Profundidade: {z_cg:.2f} m | prumo {d_prumo} / escala {d_esc} "
                           f"(peso escala {conf_esc:.2f}, +-{erro_h:.2f} m)" if g3 is not None
                           else "Profundidade: homografia 2d (3D desligado)")
                info = [f"Carga: {'SUSPENSA' if icada else 'APOIADA'} | gancho: {'ok' if com_gancho else 'FORA/aprox.'}"
                        f" | elev {elev / max(lh, 1):+.2f}h desl {desloc / max(lh, 1):.2f}h"
                        f" | prumo: {prumo_px[0]:.0f},{prumo_px[1]:.0f}px"
                        f"{'' if tem_prumo else ' (sem clique)'}",
                        f"Cabo L: {L_ema:.1f} m | raio de balanco R: {R_atual:.1f} m" if L_ema is not None
                        else f"Cabo L: n/d | raio de balanco R: {R_atual:.1f} m (aprox.)",
                        f"Angulo observado: {angulo:.1f} deg (max {ANGULO_MAX_GRAUS:.0f})" if angulo is not None
                        else "Angulo observado: n/d (aproximado)",
                        f"Escala local: {px_m:.1f} px/m [{plano.fonte}] | largura carga: {largura_m:.1f} m "
                        f"(caixa {lw:.0f} px)",
                        d_linha,
                        f"Pessoas: {len(pessoas)} | fator carga: {'baixa media alta'.split()[fator_carga - 1]}"]
                n_sem_id = sum(1 for p in pessoas if p["id"] < 0)
                if nao_avaliados:
                    info.append(f"Fora da area calibrada: {len(nao_avaliados)} (risco NAO avaliado)")
                if n_sem_id:
                    info.append(f"Pessoas sem ID: {n_sem_id} (sem contagem de tempo)")
                if aprox:
                    m["aproximado"] += 1
            else:
                status, nivel_geral, risk_assessment = "indeterminate", "none", "unavailable"
                estado, cor_estado = "INDETERMINADO: CARGA PERDIDA (aperte R p/ remarcar)", C_LARANJA
                m["indeterminado"] += 1
                cv2.polylines(frame, [np.array(c["deck_polygon"], np.int32)], True, C_AZUL, 2, cv2.LINE_AA)
                if mostrar_grade:
                    desenhar_grade(frame, plano, deck_w)
                for p in pessoas:
                    desenhar_pessoa(frame, p, "unknown", 0.0, tecnico)   # cinza: risco nao avaliado (correcao do VIGIA)
                nao_avaliados = [p["id"] for p in pessoas]
                info = ["Carga: PERDIDA", f"Pessoas: {len(pessoas)}"]

            now = time.time()
            fps_ema = 0.9 * fps_ema + 0.1 / max(now - t_prev, 1e-6)
            t_prev = now
            m["fps"].append(fps_ema)
            if ativos and (frame_id // 6) % 2 == 0:
                cv2.rectangle(frame, (0, 0), (W - 1, H - 1), C_VERMELHO, 10)
            est_h, cor_h = estado, cor_estado
            if not tecnico:                                  # texto limpo para o cliente
                if estado.startswith("AGUARDANDO"):
                    est_h, cor_h = "MONITORANDO", C_VERDE
                elif estado.startswith("INDETERMINADO"):
                    est_h = "NAO CONSIGO AVALIAR"
            desenhar_hud(frame, est_h, cor_h, info, sinais, fps_ema, gestor.gravando, len(gestor.alertas), tecnico,
                         aviso=(fov_info or {}).get("aviso_curto"))

            if fonte.ao_vivo and frame_id and frame_id % 30 == 0:
                gestor.ajustar_fps(fonte.fps)
            gestor.push(frame)
            if publisher and frame_id % 6 == 0:
                h, w = frame.shape[:2]
                if w > 960:
                    snap = cv2.resize(frame, (960, int(h * 960 / w)), interpolation=cv2.INTER_AREA)
                else:
                    snap = frame
                ok_jpg, jpg = cv2.imencode(".jpg", snap, [cv2.IMWRITE_JPEG_QUALITY, 72])
                if ok_jpg:
                    publisher.snapshot(jpg.tobytes())
            if dump or publisher:
                hp = None
                if gancho.box is not None:
                    hp = [int((gancho.box[0] + gancho.box[2]) / 2), int((gancho.box[1] + gancho.box[3]) / 2)]
                payload = {
                    "frame_id": frame_id, "timestamp_ms": int(t * 1000),
                    "depth": {"prumo_m": None if z_prumo is None else round(z_prumo, 3),
                              "escala_m": None if z_esc is None else round(z_esc, 3),
                              "final_m": None if z_cg is None else round(z_cg, 3),
                              "peso_escala": round(conf_esc, 3), "erro_h_m": round(erro_h, 3),
                              "gancho_m": None if z_gancho is None else round(z_gancho, 3),
                              "divergencia_gancho_m": round(div_h, 3), "fonte_altura": fonte_z,
                              "gancho_rejeitado": bool(gancho_rej), "S_gancho_m": None if alt_g is None or alt_g.S is None else round(alt_g.S, 3),
                              "prumo_ok": prumo_ok, "largura_px": round(lw, 1), "metodo": risk_assessment},
                    "fov": None if fov_info is None else {
                        "graus": fov_info["graus"], "fonte": fov_info["fonte"], "calibrado": fov_info["calibrado"],
                        "incerteza_graus": fov_info["incerteza_graus"], "aviso": fov_info["aviso"], "nota": fov_info["nota"]},
                    "margem_conservadora_m": round(marg_cons, 3),
                    "vision": {
                        "load": {"bbox": [int(v) for v in carga.box], "status": "tracking" if carga_ok else "lost",
                                 "velocity_px_s": [round(v, 1) for v in vel]},
                        "hook": {"point": hp, "status": "tracking" if gancho_ok else "lost"},
                        "people": [{"id": p["id"], "bbox": [int(v) for v in p["bbox"]],
                                    "foot_point": [int(p["foot"][0]), int(p["foot"][1])]} for p in pessoas]},
                    "risk": {
                        "scale": {"person_height_px": round(esc_px, 1), "source": plano.fonte},
                        "zones": [{"level": "red", "polygon": coords_int(verm_px)},
                                  {"level": "yellow", "polygon": coords_int(amar_px)}],
                        "risk": {"status": status, "level": nivel_geral, "person_ids": sorted(ativos),
                                 "assessment": risk_assessment},
                        "signals": sinais, "unassessed_person_ids": nao_avaliados}}
                if dump:
                    dump.write(json.dumps(payload) + "\n")
                if publisher:
                    publisher.frame(payload)
            m["frames"] += 1

            if args.headless:
                frame_id += 1
                continue
            cv2.imshow(JANELA, frame)
            k = cv2.waitKey(1) & 0xFF
            if k == ord("q"):
                break
            if k == ord(" "):
                while cv2.waitKey(50) & 0xFF not in (ord(" "), ord("q")):
                    pass
            if k in (ord("1"), ord("2"), ord("3")):
                fator_carga = int(chr(k))
            if k == ord("g"):
                mostrar_grade = not mostrar_grade
            if k == ord("h"):
                tecnico = not tecnico
            if k == ord("f"):
                tela_cheia = not tela_cheia
                cv2.setWindowProperty(JANELA, cv2.WND_PROP_FULLSCREEN,
                                      cv2.WINDOW_FULLSCREEN if tela_cheia else cv2.WINDOW_NORMAL)
            if k == ord("r"):
                bb, hk, pp = marcar_carga_gancho(frame)
                carga.iniciar(frame, bb)
                if hk:
                    gancho.iniciar(frame, [hk[0] - HOOK_BOX_PX / 2, hk[1] - HOOK_BOX_PX / 2,
                                           hk[0] + HOOK_BOX_PX / 2, hk[1] + HOOK_BOX_PX / 2])
                c0 = ((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0)
                tem_prumo = bool(pp)
                prumo_px = pp or [c0[0], float(bb[3])]
                # R precisa atualizar a calibracao salva: antes disso era um ajuste apenas da sessao.
                c["load_bbox"] = [float(v) for v in bb]
                c["hook_point"] = [float(v) for v in hk] if hk else None
                c["load_width_m"] = float(largura_m)
                if pp:
                    c["plumb_point"] = [float(pp[0]), float(pp[1])]
                else:
                    c.pop("plumb_point", None)
                try:
                    calib_path.write_text(json.dumps(calib, indent=2), encoding="utf-8")
                    if pp:
                        print(f"[calibracao] PRUMO REMARCADO e salvo em {calib_path}: x={pp[0]:.1f}px y={pp[1]:.1f}px")
                    else:
                        print(f"[calibracao] PRUMO removido/ESC salvo em {calib_path}")
                except Exception as exc:
                    print(f"[calibracao] nao consegui salvar remarcacao em {calib_path}: {exc}")
                if g3 is not None:
                    try:
                        g3.definir_prumo(bb, 0.5 * largura_m, F=(prumo_m_no_piso(g3) if tem_prumo else None))
                        g3.calibrar_tamanho(bb)
                        pend = geo3d.Pendulo3D(g3, bb, hk or None, 0.5 * largura_m,
                                               altura_ponte=args.altura_ponte,
                                               erro_altura=args.erro_altura,
                                               theta_max_deg=ANGULO_MAX_GRAUS,
                                               theta_piso_deg=THETA_PISO_GRAUS,
                                               prumo_m=(prumo_m_no_piso(g3) if tem_prumo else None))
                        alt3 = geo3d.AlturaCarga(g3, 0.5 * largura_m)
                        if args.altura_carga is None:
                            alt_g, fusao = criar_gancho(g3, pend, largura_m)
                    except Exception as e:
                        print(f"[3D] reancoragem falhou: {e}")
                        pend, alt3, alt_g, fusao = None, None, None, None
                hist.clear()
                trilha.clear()
                L_ema = None
                off_cabo = None
                vel_g = (0.0, 0.0)
                if not hk:
                    gancho.tracker, gancho.box = None, None
                ic = Icada(prumo_px, c0, bb[3], largura_m,
                           tem_prumo=tem_prumo, ja_icada=args.ja_icada)
                icada = ic.on
                R_atual = 0.0
                t_R = 0.0
                gestor.exp.clear()
            frame_id += 1
    finally:
        gestor.fechar()
        fonte.fechar()
        if dump:
            dump.close()
        if not args.headless:
            cv2.destroyAllWindows()
        (out / "alertas.json").write_text(json.dumps(gestor.alertas, indent=2))
        n = max(1, m["frames"])
        ang = m["angulos"]
        resumo = {
            "video": Path(args.video).name, "frames": m["frames"], "alertas_criticos": len(gestor.alertas),
            "fps_medio": round(statistics.mean(m["fps"]), 1) if m["fps"] else None,
            "pct_indeterminado": round(100 * m["indeterminado"] / n, 1),
            "pct_aproximado": round(100 * m["aproximado"] / n, 1),
            "angulo_max_observado_deg": round(max(ang), 1) if ang else None,
            "cobertura_balanco_pct": round(100 * sum(a <= ANGULO_MAX_GRAUS for a in ang) / len(ang), 1) if ang else None,
            "escala_px_por_m": round(plano.px_por_metro_em(prumo_px[1]), 1), "escala_fonte": plano.fonte,
            "modelo": args.modelo, "imgsz": args.imgsz, "largura_carga_m": largura_m,
            "profundidade": {"metodo": ("sem_3d" if g3 is None else
                                        ("altura_medida" if args.altura_carga is not None else "prumo+escala")),
                             "pct_fusao_escala": round(100 * m["fusao"] / n, 1),
                             "pct_prumo_congelado": round(100 * m["congelado"] / n, 1),
                             "pct_escala_descartada": round(100 * m["divergencia"] / n, 1),
                             "erro_altura_admitido_m": float(args.erro_altura),
                             "erro_altura_medio_m": round(statistics.mean(m["erro_h"]), 3) if m["erro_h"] else None,
                             "pct_altura_por_gancho": round(100 * m["gancho_usado"] / n, 1)},
            "fov": None if fov_info is None else {k: fov_info[k] for k in
                                                  ("graus", "fonte", "calibrado", "incerteza_graus", "aviso", "nota", "foco_diverge_pct")},
            "zona_conservadora": {"margem_media_m": round(statistics.mean(m["marg"]), 2) if m["marg"] else None,
                                  "margem_max_m": round(max(m["marg"]), 2) if m["marg"] else None}}
        (out / "resumo.json").write_text(json.dumps(resumo, indent=2))
        print("\n=== RESUMO ===")
        print(json.dumps(resumo, indent=2, ensure_ascii=False))
        if publisher and not publisher.close(resumo):
            print("[api] AVISO: entrega incompleta; confira alertas.json e logs locais.", flush=True)

def g3_para_homografia(g3_, plano_, ponto_m):
        """Converte (X,Y) do quadro 3D para coordenadas da homografia sem misturar dois sistemas."""
        if g3_ is None or ponto_m is None:
            return ponto_m
        px, py = g3_.proj_h(float(ponto_m[0]), float(ponto_m[1]), 0.0)
        return plano_.chao(px, py)

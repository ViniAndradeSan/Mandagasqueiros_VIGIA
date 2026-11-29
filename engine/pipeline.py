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
from .config import (HOOK_BOX_PX, TOL_PERDA_CARGA, TOL_PERDA_GANCHO, JANELA, ALTURA_PESSOA_M, C_VERDE, C_AMARELO, C_VERMELHO, C_AZUL, C_LARANJA, JANELA_BALANCO_S, ICADA_LIGA_FRAC, ICADA_DESLIGA_FRAC, VEL_MIN_MOVIMENTO_MS, SIN_MAX, FATOR_CARGA_ALTURA, ANGULO_MAX_GRAUS)
from .device import resolver_dispositivo
from .geometry import PlanoHomografia, coords_int
from .calibration import calibrar, marcar_carga_gancho
from .vision import Alvo, detectar_pessoas
from .risk import calcular_zonas, projetar, nivel_pessoa, calcular_sinais
from .evidence import GestorEvidencias
from .rendering import desenhar_zonas, desenhar_grade, desenhar_pessoa, desenhar_carga_cabo, desenhar_hud
from integration.publisher import Publisher


def parse():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="ine.mp4")
    ap.add_argument("--api-url", default=os.getenv("VIGIA_API_URL"), help="URL base da API (opcional)")
    ap.add_argument("--camera-id", default=os.getenv("VIGIA_CAMERA_ID", "camera-01"))
    ap.add_argument("--headless", action="store_true", help="sem janela; exige calibracao salva")
    ap.add_argument("--max-frames", type=int, default=None, help="limite opcional para testes")
    ap.add_argument("--modelo", default="yolo26n.pt")
    ap.add_argument("--imgsz", type=int, default=928)
    ap.add_argument("--conf", type=float, default=0.20)
    ap.add_argument("--device", default="auto",
                    help="auto (usa GPU NVIDIA se houver) | cuda | cpu | indice da GPU")
    ap.add_argument("--pular", type=int, default=2, help="detectar pessoas a cada N quadros")
    ap.add_argument("--saida", default="saida")
    ap.add_argument("--reusar-calib", action="store_true")
    ap.add_argument("--ja-icada", action="store_true", help="assume carga ja icada")
    ap.add_argument("--dump", action="store_true", help="grava frames.jsonl (contrato de dados)")
    ap.add_argument("--largura-carga", type=float, default=None, help="largura real da carga em metros")
    ap.add_argument("--alerta-so-em-movimento", action="store_true",
                    help="so alerta com a carga em movimento (padrao: carga suspensa parada tambem alerta)")
    ap.add_argument("--cliente", action="store_true", help="inicia no modo cliente (sem informacoes tecnicas)")
    ap.add_argument("--grade", action="store_true", help="mostra grade de 2 m no chao (validacao)")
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
    cap = cv2.VideoCapture(args.video)
    ok, first = cap.read()
    if not ok:
        cap.release()
        raise SystemExit(f"ERRO: nao consegui abrir '{args.video}'.")
    H, W = first.shape[:2]
    fps_video = cap.get(cv2.CAP_PROP_FPS) or 30.0

    # ---- calibracao ----
    lente = None
    calib_path = out / f"{Path(args.video).stem}_calib.json"
    if args.headless and not (args.reusar_calib and calib_path.exists()):
        cap.release()
        raise SystemExit("--headless exige --reusar-calib e arquivo de calibracao existente")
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
    print(f"[calibracao] horizonte da homografia em y={str(round(yh)) if yh is not None else 'n/d'}px (imagem {H}px); prumo y={prumo_chk[1]:.0f}px; "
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
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    bb0 = c["load_bbox"]
    c0 = ((bb0[0] + bb0[2]) / 2.0, (bb0[1] + bb0[3]) / 2.0)
    tem_prumo = bool(c.get("plumb_point"))                       # sem clique: so da p/ detectar por deslocamento
    prumo_px = c.get("plumb_point") or [c0[0], float(bb0[3])]   # sem clique: carga apoiada no chao

    def no_chao(px):
        """Posicao no chao (m) de um ponto a x=px: linha do prumo (profundidade travada) + deslocamento lateral."""
        return plano.chao(prumo_px[0] + (px - c0[0]), prumo_px[1])

    args.device, desc_dev = resolver_dispositivo(args.device)
    args.half = args.device != "cpu"                 # FP16 so na GPU: ~2x mais rapido
    print(f"[processamento] {desc_dev}" + (" | FP16" if args.half else ""))
    model = YOLO(args.modelo)
    if args.half:                                    # aquecimento: a 1a inferencia na GPU e lenta
        model.predict(np.zeros((args.imgsz, args.imgsz, 3), np.uint8), imgsz=args.imgsz,
                      device=args.device, half=True, verbose=False)
    gestor = GestorEvidencias(fps_video, (W, H), out / "clipes")
    dump = open(out / "frames.jsonl", "w") if args.dump else None

    icada = args.ja_icada
    hist = deque()
    off_cabo = None                                 # (dx, dy) px da carga em relacao ao gancho (quadros bons)
    trilha = deque(maxlen=int(fps_video * 2))
    L_ema, R_atual = None, 0.0                      # metros
    vel_g = (0.0, 0.0)                              # velocidade da carga no chao (m/s), suavizada
    fator_carga = 2
    mostrar_grade = args.grade
    pessoas, frame_id = [], 0
    fps_ema, t_prev = fps_video, time.time()
    m = {"frames": 0, "indeterminado": 0, "aproximado": 0, "com_gancho": 0, "angulos": [], "fps": []}

    if not args.headless:
        cv2.namedWindow(JANELA, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    tecnico, tela_cheia = not args.cliente, False
    print("Rodando. Q sai | ESPACO pausa | R remarca | 1/2/3 altura da carga | G grade 2 m | H oculta/mostra info tecnica | F tela cheia")

    publisher = Publisher(args.api_url, args.camera_id) if args.api_url else None
    if publisher:
        gestor.on_clip_closed = publisher.clip
    try:
        while True:
            if args.max_frames is not None and frame_id >= args.max_frames:
                break
            ok, frame = cap.read()
            if not ok:
                break
            if lente is not None:
                frame = lente.aplicar(frame)
            t = frame_id / fps_video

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
                    rw, rh = carga.ref_wh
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

            if carga_ok:
                bx1, by1, bx2, by2 = carga.box
                lw, lh = bx2 - bx1, by2 - by1
                cx, cy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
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
                elev = prumo_px[1] - by2
                desloc = math.hypot(cx - c0[0], cy - c0[1])
                if args.ja_icada:
                    icada = True
                elif tem_prumo:
                    if not icada and (elev > ICADA_LIGA_FRAC * lh or desloc > 0.60 * lh):
                        icada = True
                    elif icada and elev < ICADA_DESLIGA_FRAC * lh and desloc < 0.30 * lh:
                        icada = False
                elif not icada and desloc > ICADA_LIGA_FRAC * lh:
                    icada = True

                # ---- pivo e carga no chao (metros, via homografia) ----
                load_g = no_chao(cx)
                ref_dt = t - ref[0]
                if ref_dt > 1e-3:
                    g_ref = no_chao(ref[1])
                    vg = ((load_g[0] - g_ref[0]) / ref_dt, (load_g[1] - g_ref[1]) / ref_dt)
                    vel_g = (0.7 * vel_g[0] + 0.3 * vg[0], 0.7 * vel_g[1] + 0.3 * vg[1])
                carga_movendo = (math.hypot(*vel_g) > VEL_MIN_MOVIMENTO_MS                # lateral, no chao
                                 or abs(vel_ms[1]) > VEL_MIN_MOVIMENTO_MS)                # subida/descida (vertical)
                pivo, hook_pt, com_gancho = load_g, None, False
                if gancho_ok:
                    gb = gancho.box
                    hook_pt = ((gb[0] + gb[2]) / 2.0, (gb[1] + gb[3]) / 2.0)
                    L_px = by1 - hook_pt[1]
                    com_gancho = L_px > 5
                if com_gancho:
                    L = max(0.5, L_px * m_px)                        # cabo em metros (escala humana)
                    L_ema = L if L_ema is None else 0.8 * L_ema + 0.2 * L
                    angulo = math.degrees(math.atan2(abs(cx - hook_pt[0]), L_px))
                    pivo = no_chao(hook_pt[0])                       # pendulo gira em torno do gancho
                    m["com_gancho"] += 1
                    m["angulos"].append(angulo)
                    R_alvo = L_ema * SIN_MAX
                else:
                    aprox = True
                    L_fb = L_ema if L_ema is not None else FATOR_CARGA_ALTURA[fator_carga] * max(lh * m_px, 0.5)
                    xs = [h[1] for h in hist]
                    R_obs = (max(xs) - min(xs)) / 2 * m_px if len(xs) > 3 else 0.0
                    R_alvo = max(L_fb * SIN_MAX, R_obs)
                R_atual = R_alvo if R_alvo > R_atual else 0.9 * R_atual + 0.1 * R_alvo

                meia_carga = 0.5 * math.hypot(largura_m, largura_m)
                chao_px = plano.pixel(*load_g)

                if icada:
                    vermelha, amarela = calcular_zonas(deck_w, pivo, load_g, R_atual, meia_carga, vel_g)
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
                            "level": "red", "assessment": risk_assessment, "approximate": aprox,
                            "scale": {"person_height_px": round(esc_px, 1), "source": plano.fonte},
                            "swing_radius_m": round(R_atual, 2), "load_moving": bool(carga_movendo),
                            "unassessed_people": len(nao_avaliados), "signals": sinais})
                        if publisher:
                            publisher.alert(gestor.alertas[-1])
                        (out / "alertas.json").write_text(json.dumps(gestor.alertas, indent=2))
                else:
                    estado, cor_estado = ("AGUARDANDO ICAMENTO (carga apoiada)" if tem_prumo
                                      else "AGUARDANDO MOVIMENTO (sem prumo: mexa a carga ou use --ja-icada)"), C_AZUL

                # ---- desenho ----
                cv2.polylines(frame, [np.array(c["deck_polygon"], np.int32)], True, C_AZUL, 2, cv2.LINE_AA)
                if mostrar_grade:
                    desenhar_grade(frame, plano, deck_w)
                if icada:
                    desenhar_zonas(frame, verm_px, amar_px)
                desenhar_carga_cabo(frame, carga.box, hook_pt if com_gancho else None, angulo, aprox,
                                    list(trilha), chao_px, tecnico)
                for p in pessoas:
                    desenhar_pessoa(frame, p, niveis.get(id(p), "green"), dur.get(p["id"], 0.0), tecnico)

                info = [f"Carga: {'SUSPENSA' if icada else 'APOIADA'} | gancho: {'ok' if com_gancho else 'FORA/aprox.'}"
                        f" | elev {elev / max(lh, 1):+.2f}h desl {desloc / max(lh, 1):.2f}h"
                        f"{'' if tem_prumo else ' (sem prumo)'}",
                        f"Cabo L: {L_ema:.1f} m | raio de balanco R: {R_atual:.1f} m" if L_ema is not None
                        else f"Cabo L: n/d | raio de balanco R: {R_atual:.1f} m (aprox.)",
                        f"Angulo observado: {angulo:.1f} deg (max {ANGULO_MAX_GRAUS:.0f})" if angulo is not None
                        else "Angulo observado: n/d (aproximado)",
                        f"Escala local: {px_m:.1f} px/m [{plano.fonte}] | largura carga: {largura_m:.1f} m",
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
                    desenhar_pessoa(frame, p, "unknown", 0.0, tecnico)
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
            desenhar_hud(frame, est_h, cor_h, info, sinais, fps_ema, gestor.gravando, len(gestor.alertas), tecnico)

            gestor.push(frame)
            if dump or publisher:
                hp = None
                if gancho.box is not None:
                    hp = [int((gancho.box[0] + gancho.box[2]) / 2), int((gancho.box[1] + gancho.box[3]) / 2)]
                payload = {
                    "frame_id": frame_id, "timestamp_ms": int(t * 1000),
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
                hist.clear()
                trilha.clear()
                L_ema = None
                off_cabo = None
                vel_g = (0.0, 0.0)
                if not hk:                                   # sem gancho novo: descarta o rastreador antigo
                    gancho.tracker, gancho.box = None, None
                icada = args.ja_icada
                R_atual = 0.0
                gestor.exp.clear()
            frame_id += 1
    finally:
        gestor.fechar()
        cap.release()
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
            "modelo": args.modelo, "imgsz": args.imgsz, "largura_carga_m": largura_m}
        (out / "resumo.json").write_text(json.dumps(resumo, indent=2))
        print("\n=== RESUMO ===")
        print(json.dumps(resumo, indent=2, ensure_ascii=False))
        if publisher and not publisher.close(resumo):
            print("[api] AVISO: entrega incompleta; confira alertas.json e logs locais.", flush=True)


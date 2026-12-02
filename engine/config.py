import math
import cv2

ANGULO_MAX_GRAUS = 20.0                 # pior caso assumido de balanco
SIN_MAX = math.sin(math.radians(ANGULO_MAX_GRAUS))
ALTURA_PESSOA_M = 1.75                  # regua humana para escala vertical
ESCALA_BETA = 0.12                     # EMA da escala da caixa (~8 quadros): filtra o "incha/encolhe" do CSRT
PESO_ESCALA_OK = 0.15                  # voto da escala so quando CONCORDA com o prumo (CSRT nao mede aproximacao)
PESO_ESCALA_CONGELADO = 0.0            # nunca deixa a escala ASSUMIR: no sintetico ela errou 0,85 m vs 0,21 m do prumo
LIM_CONSENSO_M = 0.35                  # acima disto as estimativas discordam -> descarta a escala, aumenta a incerteza
# Altura pelo GANCHO: o cabo tem comprimento conhecido (S), entao a separacao gancho<->carga na imagem diz a profundidade.
# Nao se confunde quando a carga se aproxima da camera (o prumo fixo se confunde: la descer e aproximar sao o mesmo movimento no pixel).
V_ICAMENTO_MAX_MS = 1.0                 # a altura nao muda mais rapido que um icamento real (m/s)
TAU_ALTURA_GANCHO_S = 0.4               # suavizacao da altura medida pelo gancho
PESO_GANCHO_CONSENSO = 0.5              # peso do gancho na media com o prumo quando concordam
LIM_DIVERGENCIA_ALTURA_M = 0.30         # gancho x prumo discordam acima disto: confia no gancho e alarga a zona conservadora
# --- guardas do gancho (ver prova_correcoes.py) ---
GANCHO_DIVERGENCIA_REJEITA_M = 1.0      # com o prumo valido, gancho que discorda mais que isto e rastreador/geometria falhando: rejeita
S_MIN_M, S_MAX_M = 0.3, 4.0             # gancho acima do centro da carga: faixa plausivel (sem --altura-ponte)
S_FOLGA_PONTE_M = 0.3                   # com --altura-ponte: S <= ponte - z_cg0 - folga
GANCHO_HISTERESE_N = 5                  # quadros validos seguidos para passar a usar o gancho (e invalidos seguidos para largar)
V_SAIDA_ALTURA_MS = 1.5                 # a altura FUNDIDA nunca varia mais rapido que isto (sem saltos de metros entre quadros)
S_RECAL_Z_EXTRA_M = 1.5                 # recalibra S enquanto a carga esta ate z0 + isto, com o prumo valido. Era 0,5: o icamento passa dessa
                                        # janela em ~0,55 s e o icada liga com ~0,25 m de subida => 1 amostra a 10 fps, ~0 a 6 fps (provado)
S_RECAL_DESVIO_MAX_M = 0.1              # S_i so e aceito se estavel (desvio) ...
S_RECAL_MIN_AMOSTRAS = 3                # ... com pelo menos N amostras
# --- carga APOIADA de fato (desliga o icada; elimina a zona fantasma depois de depositar) ---
APOIO_Z_EXTRA_M = 0.2                   # z_cg < APOIO_Z_EXTRA_M + 0,5 * largura
APOIO_VEL_MS = 0.12                     # velocidade 3D (chao + vertical), medida numa JANELA de APOIO_TEMPO_S (nao instantanea) ...
APOIO_TEMPO_S = 1.0                     # ... abaixo disto na janela inteira
# --- cooldown por EVENTO (alem do por ID): ID trocando na borda da zona nao gera segundo alerta ---
T_COOLDOWN_EVENTO_S = 10.0
GANCHO_RESIDUO_MAX_PX = 80.0            # gancho previsto x observado: o balanco (S*tan 20 graus ~ 100 px) desloca na horizontal sem enviesar a altura; acima disto = rastreador perdido
ALTURA_MAX_GANCHO_M = 8.0               # busca de altura ate aqui
# Zona CONSERVADORA (= faixa amarela): largura pela incerteza geometrica. NAO corrige o erro, so reduz a chance de deixar alguem de fora.
FOV_FAIXA_TIPICA = (70.0, 85.0)         # FOV horizontal tipico de celular (graus)
# Incerteza do FOV por ORIGEM. Medido: o GeoCalib errou 11 graus no sintetico (75 real contra 86,1 estimado), entao NAO e 3-4 graus.
# So tabuleiro (calibrar_lente.py) ou FOV confirmado por quem conhece a camera (--fov-confirmado) valem como calibrados.
FOV_INCERTEZA_GRAUS = {"tabuleiro": 1.5, "confirmado": 2.0, "geocalib": 10.0, "arquivo": 10.0, "desconhecida": 10.0, "manual": 10.0}
FOV_M_POR_GRAU = 0.10                   # erro de posicao por grau de FOV errado: 0,09-0,12 m/grau com altura por gancho (scripts/prova_correcoes.py)
FOCO_DIVERGE_MAX = 0.10                 # foco da lente x homografia: SO DIAGNOSTICO (marcou 5% com foco 22% errado e 13% com foco certo: nao protege)
MARGEM_CONSERVADORA_MAX_M = 1.5         # teto (a zona nao pode ficar absurda: ver FATOR_ERRO_CONGELADO)
FATOR_ERRO_CONGELADO = 1.0             # ZONA: nao ampliar por congelamento (rodada anterior ficou absurda)
RAIO_PESSOA_M = 0.35                    # "pegada" da pessoa no chao
T_ANTECIPA_S = 1.0                      # zona avanca na direcao do movimento: velocidade x este tempo
D_ANTECIPA_MAX_M = 2.0                  # ... limitado a esta distancia (m)
THETA_PISO_GRAUS = 2.0                  # balanco minimo assumido (carga suspensa nunca e 'zero')
TAU_DECAI_R_S = 2.0                     # o raio de balanco cresce NA HORA e so encolhe em ~2 s (o pendulo volta)
AMARELA_FRAC = 0.5                      # largura da faixa amarela = 50% do raio da vermelha
AMARELA_MIN_M = 0.5                     # ... com minimo (carga parada: vermelha pequena)
LIM_CHAO_M = 300.0                      # limite de distancia no chao (evita infinitos da homografia)

# Regras temporais de alerta (dwell time, graca, cooldown e movimento)
T_ALERTA_S = 1.0                        # tempo continuo na zona vermelha para disparar
T_GRACA_S = 0.4                         # tolerancia a falhas rapidas de deteccao
T_COOLDOWN_S = 10.0                     # tempo minimo entre alertas para o mesmo ID
VEL_MIN_MOVIMENTO_MS = 0.12             # velocidade minima (m/s) para considerar a carga em movimento

ICADA_LIGA_FRAC = 0.10                  # liga a zona: base da carga acima do prumo (ou deslocada) > 10% da altura dela
ICADA_DESLIGA_FRAC = 0.05               # desliga so abaixo disto (histerese)
CLIP_ANTES_S, CLIP_DEPOIS_S = 3.0, 3.0
TOL_PERDA_CARGA = 8
TOL_PERDA_GANCHO = 4
HOOK_BOX_PX = 28
JANELA_BALANCO_S = 2.0
FATOR_CARGA_ALTURA = {1: 2.0, 2: 4.0, 3: 7.0}   # L ~ fator x altura da carga (so sem gancho)
ANGULO_SWAY_FORTE = 12.0
VEL_SWAY_MS = 1.5
VEL_DESCIDA_RAPIDA_MS = 1.0
DIST_AGLOMERADO_M = 1.5
FONT = cv2.FONT_HERSHEY_SIMPLEX
JANELA = "Hack IA++ - Desafio 06"

# Cores BGR
C_VERDE, C_AMARELO, C_VERMELHO = (80, 200, 80), (0, 220, 255), (40, 40, 240)
C_LARANJA, C_AZUL, C_CIANO, C_BRANCO = (0, 150, 255), (255, 150, 40), (255, 255, 0), (255, 255, 255)
C_CINZA = (150, 150, 150)                # pessoa fora da area calibrada: risco NAO avaliado

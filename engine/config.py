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
GANCHO_RESIDUO_MAX_PX = 80.0            # gancho previsto x observado: o balanco (S*tan 20 graus ~ 100 px) desloca na horizontal sem enviesar a altura; acima disto = rastreador perdido
ALTURA_MAX_GANCHO_M = 8.0               # busca de altura ate aqui
# Zona CONSERVADORA (= faixa amarela): largura pela incerteza geometrica. NAO corrige o erro, so reduz a chance de deixar alguem de fora.
FOV_FAIXA_TIPICA = (70.0, 85.0)         # FOV horizontal tipico de celular (graus)
FOV_INCERTEZA_GRAUS = {"arquivo": 1.5, "geocalib": 3.0, "desconhecida": 4.0, "manual": 7.5}
FOV_M_POR_GRAU = 0.08                   # erro de posicao no chao por grau de FOV errado (medido: scripts/avalia_aproximacao.py)
FOCO_DIVERGE_MAX = 0.10                 # foco da lente x foco pela homografia dos ArUco: acima disto avisa e sobe a incerteza
FOV_INCERTEZA_FOCO_GRAUS = 5.0          # incerteza assumida quando o foco diverge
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

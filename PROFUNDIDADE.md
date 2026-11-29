# V.I.G.I.A. — profundidade da carga: diagnóstico e caminhos

Documento dos experimentos feitos em 29/11/2026 para reduzir a distorção na projeção da carga suspensa no chão.
Todos os números abaixo vêm do vídeo sintético (`sintetico(1).mp4` + `sintetico_gt(1).json`) e do benchmark
`avalia_pendulo_gt.py`. **Não foram testados em câmera real nem com YOLO real sobre cena real.**

---

## 1. O problema

Um pixel da carga define apenas uma **reta** no espaço. Para saber onde a carga está no chão é preciso a
**altura Z**. Com câmera monocular e sem sensor, a altura tem que ser inferida, e qualquer erro nela é
amplificado pela geometria: em `geo3d.py`, `e = erro_h / tan_el`. Se a câmera está alta e a carga perto dela
em altura, `tan_el` é pequeno e **0,3 m de erro de altura viram 1 m ou mais no chão**. O mecanismo existente
para representar isso é alargar a zona ao longo do raio da câmera — que é justamente a distorção visível.

Hoje a altura vem do **prumo** (`AlturaCarga`): o pixel da carga é comparado com a reta vertical 3D que sai do
chão calibrado. Quando o pixel sai dessa reta — carga andando de lado ou balançando — a altura **congela**.

---

## 2. Experimentos e resultados

Referência: GT do sintético, 960 quadros (706 com carga suspensa), 168 amostras "pessoa sob carga".

| Configuração | Erro médio da altura | Erro p95 | Alertas | Observação |
|---|---|---|---|---|
| **Prumo (baseline, estado atual)** | **0,214 m** | 0,606 m | **2** | 2 alertas corretos no evento real (≈15 s) |
| Escala do CSRT com peso 0,75 assumindo quando o prumo congela | 0,516 m | 0,805 m | 3 | Falso alerta em 24,2 s |
| Escala do CSRT em modo consenso + zona ampliada pela divergência | 0,214 m | 0,606 m | 2 | Zona com `erro_h` médio 0,366 m (larga demais) |
| `AlturaCarga` seguindo a altura com ganho reduzido no balanço lateral | — | — | **4** | Ângulo 21,3° (limite 20°), cobertura 97,7%, centro e zona distorcidos |

Benchmark offline (`python avalia_pendulo_gt.py "sintetico_gt(1).json" --sementes 3`):

| Estimador | Erro da carga | Acertos | Perdidos | Falsos |
|---|---|---|---|---|
| antigo (homografia 2D) | 0,46 m | 167/168 | 1 | 268 |
| prumo + pêndulo (atual) | 0,28 m | **168/168** | 0 | 44 (ponte 5,5 m) |

### Por que a escala do CSRT falhou

O rastreador CSRT **não acompanha a aproximação**. Série medida (altura real → largura da bbox):

```
t(s)   real(m)   bbox(px)   escala estimada(m)
0,0     0,25        90           n/d
6,0     2,45        94           1,82
12,0    2,45        74           1,60
22,0    2,45        72           1,39
26,0    0,59        78           0,02
```

A caixa fica entre 71 e 94 px enquanto a altura vai de 0,25 m a 2,45 m. O que sobra é perspectiva e rotação
da caixa, não distância. Erro médio da escala: **0,852 m** (contra 0,214 m do prumo). Ela foi descartada por
divergência em **71,2%** dos quadros.

### Por que seguir a altura no balanço lateral falhou

Quando a carga balança, o pixel sai da linha do prumo. A "altura do ponto da linha mais próximo do pixel"
muda por perspectiva mesmo com altura constante. Seguir esse valor com ganho reduzido fez o benchmark cair de
168/168 para 25/168 acertos (erro 1,23 m) e gerou a pior rodada no vídeo: 4 alertas, ângulo 21,3°, zona absurda.
**Congelar era uma proteção correta contra o balanço**, não um bug — mas é também a origem do erro nos raros
casos em que a carga desce *e* anda de lado ao mesmo tempo (erro de ~0,9 m observado por volta de 26 s).

---

## 3. Estado atual do código

Baseline restaurado, com apenas instrumentação e correções inofensivas:

- `geo3d.py`: `Pendulo3D.estado()` aceita `erro_h` opcional; corrigido `t_prev`, que era gravado antes do cálculo
  do passo de suavização.
- `demo_integrada_v3.py`: escala do CSRT suavizada por EMA, mas usada **somente por consenso** (peso 0,15 quando
  o prumo está são, 0 quando ele congela, e descartada se divergir mais de 0,35 m). Na prática peso médio ~0,001.
- Zona **não** é mais ampliada artificialmente por congelamento/divergência — mantém `erro_altura` fixo.
- `frames.jsonl` (`--dump`) registra `depth: {prumo_m, escala_m, final_m, peso_escala, erro_h_m, prumo_ok, largura_px, metodo}`.
- `resumo.json` registra `profundidade: {metodo, pct_fusao_escala, pct_prumo_congelado, pct_escala_descartada, erro_altura_medio_m}`.
- `risk_assessment` nos alertas agora reflete o modo real (`geo3d_pendulum`, `geo3d_pendulum+scale`,
  `geo3d_altura_medida`, `homography_2d`, `unavailable`) em vez de estar fixo em `homography_2d`.
- Removidos imports mortos e 4 `.pyc` que estavam versionados apesar do `.gitignore`.

Commits: `198a638` (backup do estado original) e `cb8b6ad` (instrumentação + reversões).

### Como reproduzir

```
python demo_integrada_v3.py --video "sintetico(1).mp4" --reusar-calib --grade --dump \
  --saida saida --modelo yolo26n.pt --imgsz 480 --device cpu --largura-carga 0.6

python avalia_pendulo_gt.py "sintetico_gt(1).json" --sementes 3
```

Esperado: 2 alertas, ângulo ≈10,8°, cobertura 100%, erro médio de altura ≈0,20 m, 168/168 no benchmark.

---

## 4. Caminhos propostos (não implementados)

Nenhum deles foi executado. A ordem reflete custo de implementação aqui, não garantia de resultado.

### A. Detector de carga treinado — a ideia de "modelo menor"

Treinar um YOLO-nano com **uma classe** (a carga) que reestime a bbox **do zero a cada quadro**, em vez de
usar o CSRT. Isso fornece escala real e elimina o travamento da caixa. O `Geo3D` já tem o cálculo necessário
(`calibrar_tamanho` / `zc_por_tamanho`), e o demo já tem o ponto de fusão por confiança — só falta a fonte de escala.

- **Prós:** implementável com os dados que já existem; o GT do sintético tem `bbox_px` da carga por quadro,
  então o dataset YOLO pode ser gerado automaticamente para validar o pipeline.
- **Contras:** modelo treinado no sintético **não generaliza** para câmera real; serão necessários alguns
  quadros reais rotulados. Erro de 5% na bbox ainda vira 5% na profundidade.

### B. Sensor de altura (a solução mais robusta)

Encoder do carrinho, trena laser ou altura medida por arame. O demo já aceita `--altura-carga` e `--altura-ponte`,
mas como valor fixo; para uso real a altura teria que entrar **dinamicamente** por quadro.

- **Prós:** elimina a ambiguidade na origem. No sintético, altura exata deu erro de ~0,03 m.
- **Contras:** depende de hardware/integração no local; errar 0,4 m na altura derruba os acertos a quase zero.

### C. Filtro de Kalman / partículas com dinâmica de pêndulo

Estado `(X, Y, Z, Vx, Vy, Vz)` com modelo físico do pêndulo (comprimento `L`, gravidade, pivo no carrinho),
usando o pixel do centro da carga e do gancho como observações. A física prevê, a imagem corrige — sem depender
da escala da caixa e sem confundir balanço com descida.

- **Prós:** é a formulação correta para "acompanhar em profundidade"; resolve o caso descida + balanço que o
  congelamento do prumo não cobre.
- **Contras:** é a mudança mais complexa; exige sintonia de ruído de processo/medida e validação extensa.

### D. GeoCalib — descartado como remédio

GeoCalib estima intrínsecos de **um quadro** (FOV, `k1`, gravidade). É calibração estática: mantê-lo sempre ativo
só adiciona jitter e custo. A calibração atual (`fx≈1020`) difere de `lente_camera.json` (`fx≈1027`) em 0,7%, o
que dá centímetros no chão — não explica a distorção observada. Ele continua útil para gerar a lente uma vez e,
 eventualmente, para a gravidade do prumo.

---

## 5. Limites

Tudo foi validado apenas no vídeo sintético, com GT perfeito e câmera sem ruído real. A decisão de parar foi
tomada porque, dentro da arquitetura atual (câmera monocular + CSRT), as três tentativas de extrair mais
informação pioraram o resultado. Avançar exige **informação nova** (detector, sensor ou modelo dinâmico), não
ajuste de parâmetro.

resumo
O que descobrimos
A descoberta central é meio amarga: o rastreador CSRT não mede aproximação. Ele recebe uma bbox no quadro de calibração e a mantém. Mesmo depois de eu ter mudado o código para usar a largura que ele reporta, a caixa ficou entre 71 e 94 px enquanto a carga subia de 0,25 m para 2,45 m. O que parecia "variação de tamanho" era perspectiva e rotação da caixa balançando, não distância. Medi: erro médio de 0,852 m pela escala contra 0,214 m pelo prumo.
A segunda descoberta é que balanço e mudança de altura são indistinguíveis para esse sensor. Quando tentei seguir a altura com ganho reduzido no momento em que o pixel saía da linha do prumo, o algoritmo passou a interpretar o balanço lateral como descida. Foi exatamente a sua rodada distorcida: 4 alertas, 21,3° (acima do limite de 20°), zona absurda. No benchmark com ruído de 3 px, os acertos caíram de 168/168 para 25/168. O congelamento do AlturaCarga não era um bug — era a proteção que impedia isso. O preço é que, nos raros casos em que a carga desce e anda de lado juntas (por volta de 26 s no sintético), a altura fica travada em 1,31 m quando o real é 0,36 m.
A terceira: a zona que "esticia" não é um erro de cálculo separado. É o mecanismo pelo qual o sistema admite incerteza — e = erro_h / tan_el. Quando aumentei esse erro_h para refletir a divergência entre estimativas, a zona cresceu desproporcionalmente. Voltei ao valor fixo.
No fim, a tabela ficou assim:
 	Erro	Alertas
Prumo (onde paramos)	0,214 m	2 corretos
Escala assumindo	0,516 m	3 (1 falso)
Escala + zona ampliada	0,214 m	2, mas zona larga demais
Seguir altura no balanço	1,23 m no GT	4, distorcido
Os caminhos que anotei
A. Detector de carga treinado — é a sua ideia do "modelo menor", e ela é a que faz sentido. Um YOLO-nano de uma classe que reestime a bbox do zero a cada quadro daria escala de verdade. O Geo3D já tem calibrar_tamanho/zc_por_tamanho e o demo já tem o ponto de fusão; falta a fonte. O GT do sintético tem bbox_px por quadro, então eu conseguiria gerar o dataset automaticamente para validar o pipeline. O limite: modelo treinado no sintético não generaliza para câmera real — você precisaria rotular alguns frames reais. E 5% de erro na bbox ainda viram 5% na profundidade.
B. Sensor de altura — o mais robusto. Encoder do carrinho ou trena laser elimina a ambiguidade na origem: no sintético, altura exata deu erro de 0,03 m. O demo já aceita --altura-carga, mas fixo; para o ao vivo a altura teria que entrar dinamicamente. Depende de hardware.
C. Filtro de Kalman com dinâmica de pêndulo — a formulação correta para "acompanhar em profundidade". Estado (X, Y, Z, Vx, Vy, Vz), a física do pêndulo prevê, o pixel do centro/gancho corrige. Resolve o caso descida + balanço que o congelamento não cobre, sem depender da caixa. É a mudança mais complexa e exigiria sintonia cuidadosa.
D. GeoCalib sempre ativo — descartado com número: a lente atual (fx≈1020) e lente_camera.json (fx≈1027) diferem 0,7%, isso dá centímetros no chão. Ele estima intrínsecos de um quadro; ficar reestimando só adiciona jitter. Serve para calibrar uma vez, não para acompanhar a carga.
O que ficou de bom apesar de tudo: o frames.jsonl agora permite medir prumo, escala e resultado final lado a lado; o risk_assessment dos alertas não mente mais dizendo homography_2d; e o bug do t_prev foi corrigido. Se você quiser retomar, aqui tem os comandos exatos para reproduzir cada número.

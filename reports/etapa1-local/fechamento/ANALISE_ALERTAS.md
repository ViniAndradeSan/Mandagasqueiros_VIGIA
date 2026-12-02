# Análise dos alertas da execução original

Referência: communication @ b89d3a6b83a3b992ea499a6f34692dc943515baa, run 7b10cb8a-255a-48fd-9c8d-629e9caddac7. Inferência YOLO real em CUDA sobre vídeo sintético gravado. Motor, parâmetros, calibração e GT preservados.

## Fontes e semântica

inspect_evidence.py leu integralmente os 960 registros de frames.jsonl, os 960 registros de sintetico_gt(1).json, api-evidence.json, engine-real.log, alertas.json e resumo.json. Manifesto de leitura e SHA-256 em read-manifest.json; dados completos das janelas em analysis-windows.json. Os avisos idênticos do log foram contabilizados, não ignorados: 321 depreciações de half.

O GT contém meta e frames. Cada quadro tem frame (índice base zero), t (segundos arredondados), carga (XY em metros, z_base_m e z_cg_m, suspensa, bbox/gancho em pixels, estado do pêndulo) e pessoas, dicionário nomeado trabalhador_A/B com XY, bbox_px, andando, dist_carga_m e sob_carga_suspensa. O gerador define sob_carga_suspensa como distância horizontal centro-pessoa/centro-carga <0,9 m E z_base_m>0,10 m. Os intervalos em meta agregam essa flag por pessoa, sem impor o dwell/cooldown do motor.

GT não usa IDs ByteTrack. A correspondência abaixo foi inferida pela interseção sobre união (IoU) das bboxes e confirmada visualmente pela roupa: A azul, B vermelho. Há diferenças de coordenadas pela correção de lente e recorte do detector; IoU é evidência de associação, não prova de identidade biométrica.

O motor tem outro critério: disco do pé com raio 0,35 m em homografia intersectando zona vermelha dinâmica, com antecipação, raio de balanço e incerteza de altura. Permanência >=1 s, tolerância de ausência <=0,4 s e cooldown de 10 s por ID. Movimento não é obrigatório no comando usado. Logo, estar fora da flag GT não basta, isoladamente, para classificar um alerta do motor.

## Terceiro alerta: FALSE_POSITIVE

- Quadro 877, 29,233 s; evento ID 5, raio 0,59 m, load_moving=false, geo3d_pendulum, approximate=false.
- GT: carga (1,400;4,200) m, base 0,000 m, centro 0,250 m, suspensa=false, ângulo 0°. A em (0,698;3,249) m, distância 1,182 m, sob_carga_suspensa=false. B a 2,657 m, também false.
- Intervalo antecedente: nos 61 quadros 817–877 (27,233–29,233 s), nenhuma carga suspensa ou pessoa sob carga no GT. O replay diagnóstico das zonas registradas reproduziu exposição vermelha do ID 5 nos 31 quadros 847–877, de 28,233 a 29,233 s, duração 1 s. Reproduziu exatamente os três disparos originais.
- Frame 877 do motor: carga tracking bbox [842,720,923,815], velocidade [0,-0] px/s; gancho tracking [874,574]; pessoa ID 5 bbox [756,535,834,728], pé [795,728], dentro do polígono vermelho registrado. IoU com A=0,893. Estado intrusion_detected, IDs ativos [5], nenhum não avaliado.
- Profundidade: prumo=final=0,594 m, escala=-0,173 m descartada (peso 0), prumo_ok=false. O modelo não reconheceu o apoio. A diferença GT centro 0,250 versus modelo 0,594 não deve ser confundida com erro de altura da base; o código também assume meia largura de 0,30 m, enquanto o GT usa meia altura de 0,25 m.
- Evidência visual: source_frame877.png e clip_alert877_local090.png. Na imagem original a caixa está no piso; no overlay ela aparece incorretamente como SUSPENSA e há zona ativa envolvendo o pé de A. As imagens locais 0,60,90,172 do clipe confirmam a sequência. O vídeo e GT concordam quanto ao apoio: não é classificação baseada somente no horário.
- Associação/tracking: na janela há 60 detecções ID 5 associadas a A, mais duas sem ID (-1) de A. Não há evidência de troca entre A/B no disparo. O mesmo ID 5 já alertara em 14,1 s; 15,133 s depois, seu cooldown venceu. Isto explica a elegibilidade temporal, não a exposição real.

### Causa provável, com suporte no código

A histerese de carga apoiada em engine/pipeline.py exige simultaneamente elev<0,05*lh e desloc<0,30*lh em relação à bbox INICIAL. No frame 877, usando as bboxes arredondadas: elev=-19 px satisfaz a primeira condição, mas desloc=36,78 px excede 28,50 px (0,30*95). A caixa retornou ao piso em outra posição; o estado içada permanece ligado. O prumo congelado também conserva altura residual. Esta combinação permite a zona e o temporizador emitirem falso alerta apesar do apoio real. A inferência de causa é apoiada nos dados e nas condições do código; não houve experimento alterando a histerese.

Encaminhamento: caso de regressão QA com frames 817–877 e GT de apoio, investigando reconhecimento de apoio após translação e consistência da altura. Não ajustar limiares/cooldown/GT para ocultar o evento. Nenhuma correção do motor foi feita neste fechamento.

## Alertas 1 e 2: pessoas distintas, sem duplicação do mesmo evento/ID

| Alerta | ID e associação | Evidência | Interpretação |
|---|---|---|---|
| 423 / 14,100 s | 5 → A, IoU 0,907 no disparo | A a 0,762 m; base da carga 2,2 m; GT true; clip_alert423_local090.png | TRUE_POSITIVE no instante do disparo; o início do dwell do motor precede o início da flag GT devido ao critério mais amplo |
| 519 / 17,300 s | 12 → B, IoU 0,744; A continua ID 5 | B a 1,156 m e GT false; base 2,2 m; zona/pegada do motor vermelha por 1 s; clip_alert519_local000.png e local060.png | ANNOTATION_MISMATCH de critério: exposição plausível à zona dinâmica, mas sem evento B na anotação estreita de 0,9 m. Não validado como TP pelo GT |

Na janela do primeiro alerta, 52 detecções ID 5 associam-se a A; no segundo há 76 de A/5 e 46 de B/12. A não foi renumerada como 12: as duas bboxes coexistem. No quadro 519, ativos=[5,12], mas o novo evento contém somente [12]; a API também preserva [12]. O cooldown não foi violado. Há três event_id distintos e três clipes originais. O sinal people_grouped corresponde à presença das duas pessoas, sem provar duas exposições anotadas.

O replay de GestorEvidencias.exposicao a partir dos polígonos/pés arredondados reproduziu 423 (ID5, 1,1 s com tolerância de ausências), 519 (ID12, 1 s), 877 (ID5, 1 s). No primeiro, a ausência 414–422 dura 0,333 s e permanece dentro da graça; isso explica por que o gatilho acontece ao reaparecer. No segundo, ID12 permaneceu em vermelho nos quadros 489–519. O centro do pé pode estar fora da borda e ainda ser classificado red porque o motor usa disco de 0,35 m; verificar apenas pixel-in-polygon subestima a regra.

## Limites

Não há validação global de precisão/recall. A classificação do segundo alerta depende da incompatibilidade semântica entre flag de proximidade e zona de alcance; não se afirma que o GT esteja errado. A calibração incluída tem lente/distorção e a cena é sintética, portanto geometria física continua não aprovada. Imagens dos clipes preservam o overlay original, inclusive textos de HUD parcialmente sobrepostos. Não há câmera ao vivo, reconhecimento de identidade ou prova de segurança industrial.

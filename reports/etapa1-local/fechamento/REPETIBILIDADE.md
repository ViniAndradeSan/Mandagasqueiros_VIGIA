# Repetibilidade mínima — três execuções

Inferência YOLO real em CUDA sobre o mesmo vídeo sintético gravado, sem câmera ao vivo. Vídeo, yolo26n.pt, calibração e parâmetros do motor preservados. Apenas pasta de saída e camera_id diferem, para isolamento das evidências. Calibração SHA-256 idêntica nas quatro cópias (origem, original e duas repetições): e9248cbf5e937729d018fb39ecab7983dc3fdbc586a2e1cadc90fb786a3ac1da.

Antes de executar: mais de 565 GB livres; API existente em localhost:8000; processo e comando confirmados; nenhum motor em execução. As duas repetições foram sequenciais. repeat_runs.py aborta em falha e não repete automaticamente. Nenhuma instalação ou mudança de dependência neste fechamento.

| Execução | run_id | Frames | Alertas (quadro / ms / ID) | FPS do resumo | Estado final |
|---|---|---:|---|---:|---|
| Original | 7b10cb8a-255a-48fd-9c8d-629e9caddac7 | 960 | 423/14100/5; 519/17300/12; 877/29233/5 | 11,0 | finished, métricas disponíveis |
| Repetição 1 | 167507b4-d1e2-434d-95ad-b0c22882088d | 960 | 423/14100/5; 519/17300/12; 877/29233/5 | 9,6 | finished, métricas disponíveis |
| Repetição 2 | e8e60c39-175a-4f2d-9c8f-b9cb69f93ebe | 960 | 423/14100/5; 519/17300/12; 877/29233/5 | 10,2 | finished, métricas disponíveis |

CUDA foi comprovada no início do harness: Torch 2.11.0+cu128, CUDA 12.8, RTX 5050, tensor cuda:0. Cada log real registrou GPU NVIDIA: NVIDIA GeForce RTX 5050 | FP16. Não foi aplicado stub/monkeypatch às repetições. Os comandos completos constam em verification.json e repetitions.log.

Nas três execuções: três alertas entregues, zero frames substituídos, zero erros HTTP. Novas runs confirmadas finished, latest_frame_id=959 e metrics_available=true. Resumos coincidem nos demais indicadores: 0% indeterminado/aproximado, ângulo máximo 11,2°, cobertura de balanço reportada 100%, escala 120,1 px/m, imgsz=928, largura=0,6 m, prumo congelado 70,6%, escala descartada 87,8%, peso de fusão aplicado em 0,3%. São métricas internas do motor, não métricas de precisão do detector.

Cada repetição tem três clipes, HTTP Content-Type video/mp4, assinatura MP4 ftyp, leitura de primeiro frame e frame count pelo OpenCV aprovados; hash do download HTTP igual ao arquivo local. Bytes por clipe: repetição 1 = 3.613.865 / 2.487.818 / 3.128.669; repetição 2 = 3.613.282 / 2.487.300 / 3.128.944. Hashes individuais, contagem de frames, métricas completas e respostas API em repeat-1/verification.json e repeat-2/verification.json. Os tamanhos podem variar por FPS/texto do HUD; não exigimos hashes idênticos entre vídeos de execuções diferentes.

Os payloads de alerta, excluído apenas o caminho de clipe, são comparados automaticamente com a original em comparison.json. O falso positivo de apoio após translação foi repetido nas duas novas execuções; é uma limitação reproduzível, não ruído a esconder. O resultado não estabelece taxa global de falsos positivos.

Desempenho: faixa observada de 9,6–11,0 FPS, amplitude de 1,4 FPS (12,7% da original). O resumo calcula média de FPS suavizado por quadro; não equivale a 960 dividido pelo tempo total do processo. O harness mediu 127,465 s e 112,728 s para os subprocessos completos (incluindo inicialização/fechamento), frente a 32 s de vídeo. A execução esteve abaixo dos 30 FPS da fonte em todas as amostras; não há comprovação de processamento em tempo real. Medições ocorreram na máquina de uso corrente, sem controle experimental de carga concorrente.

Repetibilidade mínima de integração: PASS. Qualidade geométrica/precisão: permanece não aprovada. Sem calibração física, cena real ou garantia de entrega móvel.

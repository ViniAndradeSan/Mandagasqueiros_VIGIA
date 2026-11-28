# V.I.G.I.A. — API REST | Etapa 1

Fundação da camada de comunicação. O motor original não foi alterado e a API não importa YOLO, OpenCV, PyTorch ou Tkinter. Ainda não existe integração com a câmera, alertas ou telemetria.

## Windows (PowerShell)

Na raiz do Projector, com Python 3.12 instalado:

```powershell
py -3.12 -m venv .venv-api
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
.\.venv-api\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

A versão 3.12 é a recomendada, em conformidade com o instalador existente; os testes desta entrega foram executados em Python 3.13.5 no Linux, com as versões diretas fixadas nos arquivos de dependências. O ambiente Windows e uma instalação limpa de dependências não foram testados aqui. Não é necessário ativar o ambiente virtual ao usar seu executável diretamente. Para execução sem testes, instale `requirements-api.txt`.

- Health: http://127.0.0.1:8000/api/v1/health
- Swagger: http://127.0.0.1:8000/docs
- OpenAPI: http://127.0.0.1:8000/openapi.json
- ReDoc: http://127.0.0.1:8000/redoc

Em outro terminal:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
.\.venv-api\Scripts\python.exe -m pytest -q
```

O retorno esperado é `{"status":"ok","service":"vigia-api"}` (HTTP 200). O endpoint comprova somente a disponibilidade HTTP, não a capacidade de avaliar riscos. Use Ctrl+C para parar o servidor. `--reload` serve apenas ao desenvolvimento local. Nenhum endpoint de escrita, autenticação, CORS ou exposição de rede externa foi introduzido nesta etapa.

## Organização

- `app/main.py`: instancia FastAPI, configura metadados e registra o roteador com prefixo `/api/v1`.
- `app/api/routes/health.py`: define o endpoint de disponibilidade.
- `__init__.py`: declara os pacotes Python explicitamente.
- `tests/test_api.py`: testes de contrato HTTP e OpenAPI, sem abrir uma porta real.
- `requirements-api*.txt`: dependências diretas fixadas; não constituem lockfile transitivo completo.

## Git

Se estiver usando o repositório original, aplique os arquivos novos do ZIP incremental na raiz do repositório, preservando seu `.git` e as alterações dos colegas. Caso já exista um `.gitignore` na sua versão atual, mescle as regras em vez de sobrescrevê-lo. Não inclua o ambiente virtual nem os arquivos de cache no commit.

```powershell
git status --short
git add app tests/test_api.py requirements-api.txt requirements-api-dev.txt README-API.md .gitignore
git commit -m "feat(api): initialize FastAPI and health endpoint"
```

Próxima etapa: mapear os contratos reais do motor (frames, alertas e métricas) antes de implementar os schemas Pydantic e a integração.

@echo off
cd /d "%~dp0"
echo Estamos iniciando as coisas por aqui, aguarde so um pouquinho...

:: 1. Verifica se o Python esta instalado
python --version >nul 2>&1
if errorlevel 1 (
    echo Python nao encontrado. Iniciando instalacao automatica...
    winget install -e --id Python.Python.3.12 --scope machine --accept-package-agreements --accept-source-agreements
    
    if errorlevel 1 (
        echo.
        echo Falha ao instalar o Python automaticamente. Instale manualmente em python.org e marque "Add to PATH".
        pause
        exit /b 1
    )
    
    echo.
    echo Python instalado com sucesso! 
    echo IMPORTANTE: Feche esta janela e abra o script novamente para reconhecer o Python no sistema.
    pause
    exit /b 0
)

:: 2. Atualiza o pip (o --upgrade so baixa se houver versao mais nova)
echo Verificando e atualizando o pip...
python -m pip install --upgrade pip --quiet

:: 3. PyTorch com GPU NVIDIA (se houver placa)
::    O "pip install ultralytics" sozinho instala o PyTorch so de CPU no Windows,
::    entao a versao com CUDA precisa ser instalada ANTES.
nvidia-smi >nul 2>&1
if errorlevel 1 goto sem_gpu

call :checar_cuda
if not errorlevel 1 goto gpu_ok

echo Placa NVIDIA detectada, mas o PyTorch atual nao usa a GPU.
echo Instalando a versao com CUDA. O download e grande, pode demorar varios minutos...
python -m pip uninstall -y torch torchvision torchaudio >nul 2>&1
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
call :checar_cuda
if not errorlevel 1 goto gpu_ok

echo CUDA 12.8 nao funcionou. Tentando CUDA 13.0...
python -m pip uninstall -y torch torchvision >nul 2>&1
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu130
call :checar_cuda
if not errorlevel 1 goto gpu_ok

echo.
echo AVISO: nao consegui ativar a GPU NVIDIA. O programa vai funcionar na CPU, bem mais lento.
echo Se quiser tentar depois, escolha o comando em pytorch.org/get-started/locally
goto deps

:gpu_ok
echo GPU NVIDIA pronta para uso.
goto deps

:sem_gpu
echo Nenhuma placa NVIDIA detectada. O programa vai rodar na CPU.

:: 4. Instala as bibliotecas necessarias
:deps
echo Instalando dependencias...
python -m pip install --quiet ultralytics opencv-contrib-python shapely numpy
if errorlevel 1 (
    echo.
    echo Falhou ao instalar as bibliotecas. Verifique sua conexao com a internet.
    pause
    exit /b 1
)

:: 4b. GeoCalib (opcional): estima FOV e distorcao da camera a partir de 1 quadro.
::     --no-deps evita instalar opencv-python, que conflita com opencv-contrib-python.
::     Se falhar, a calibracao por marcadores ArUco continua funcionando sem ele.
python -c "import geocalib" >nul 2>&1
if not errorlevel 1 goto geocalib_ok
echo Instalando GeoCalib opcional...
python -m pip install --quiet --no-deps https://github.com/cvg/GeoCalib/archive/refs/heads/main.zip
if errorlevel 1 goto geocalib_falhou
python -m pip install --quiet kornia matplotlib
if errorlevel 1 goto geocalib_falhou
goto geocalib_ok
:geocalib_falhou
echo Aviso: nao consegui instalar o GeoCalib. A calibracao por ArUco funciona sem ele.
:geocalib_ok

:: 5. Executa a aplicacao
echo Iniciando o app_demo.py...
python app_demo.py
if errorlevel 1 pause
exit /b 0

:: Sub-rotina: errorlevel 0 se o PyTorch enxerga a GPU, 1 se nao
:checar_cuda
python -c "import sys, torch; sys.exit(0 if torch.cuda.is_available() else 1)" >nul 2>&1
exit /b %errorlevel%

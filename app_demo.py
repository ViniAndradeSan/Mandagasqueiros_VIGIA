#!/usr/bin/env python3
"""Launcher do Desafio 06 - abre a demo sem VS Code.
Coloque na MESMA pasta do demo_integrada_v3.py.
Uso: python app_demo.py   (ou dois cliques em iniciar.bat)

Visual moderno (opcional):  pip install sv-ttk
Sem o pacote, o launcher funciona com um tema ttk padrão.
"""
import json
import os
import queue
import subprocess
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import threading

from engine.source import nome_calibracao

try:  # tema moderno, opcional
    import sv_ttk
except ImportError:
    sv_ttk = None

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI / "demo_integrada_v3.py"
SAIDA = AQUI / "saida"
CONFIG = AQUI / "app_demo_config.json"

FONTES = ("Arquivo", "Câmera ou URL")

# Paleta
COR_OK = "#4ade80"
COR_ERRO = "#f87171"
COR_ALERTA = "#fbbf24"
COR_INFO = "#60a5fa"
COR_NEUTRO = "#9ca3af"
COR_LOG_BG = "#0f1115"
COR_LOG_FG = "#d4d4d8"

OPCOES = (
    ("aruco", "--calib-auto", "Calibração automática (marcadores ArUco)",
     "Acha o chão em metros pelos 4 marcadores impressos (gerar_marcadores.py), sem clicar nos 4 cantos. "
     "Use as medidas do retângulo acima: distância total entre as bordas externas dos marcadores."),
    ("grade", "--grade", "Mostrar grade de 2 m",
     "Desenha uma grade de 2 metros sobre o convés."),
    ("mov", "--alerta-so-em-movimento", "Alertar só com carga em movimento",
     "Evita alertas enquanto a carga está parada."),
    ("icada", "--ja-icada", "Assumir carga já içada",
     "Considera a carga suspensa desde o primeiro frame."),
    ("dump", "--dump", "Gravar frames.jsonl",
     "Salva os dados de cada frame em saida/frames.jsonl."),
    ("cliente", "--cliente", "Modo cliente (sem info técnica)",
     "Inicia ocultando as informações técnicas; use H para alternar."),
)


def abrir(caminho):
    caminho = str(caminho)
    try:
        if sys.platform.startswith("win"):
            os.startfile(caminho)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", caminho])
        else:
            subprocess.Popen(["xdg-open", caminho])
    except Exception as e:
        messagebox.showerror("Erro ao abrir", str(e))


def para_float(txt):
    return float(str(txt).strip().replace(",", "."))


class Tooltip:
    def __init__(self, widget, texto):
        self.widget, self.texto, self.tip = widget, texto, None
        widget.bind("<Enter>", self.mostrar, add="+")
        widget.bind("<Leave>", self.esconder, add="+")

    def mostrar(self, _=None):
        if self.tip:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.texto, bg="#27272a", fg="#fafafa", padx=8, pady=4,
                 relief="solid", borderwidth=1, wraplength=320, justify="left").pack()

    def esconder(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Hack IA++ | Desafio 06 - Zonas de risco em convés")
        self.geometry("980x820")
        self.minsize(860, 720)
        self.proc = None
        self.fila = queue.Queue()

        self.estilo = ttk.Style(self)
        self.aplicar_tema()

        cfg = self.carregar_config()
        self.video = tk.StringVar(value=cfg.get("video", ""))
        self.fonte_modo = tk.StringVar(value=cfg.get("fonte_modo", FONTES[0]))
        self.calib_nome = tk.StringVar(value=cfg.get("calib_nome", ""))
        self.resolucao = tk.StringVar(value=cfg.get("resolucao", ""))
        self.fps_alvo = tk.StringVar(value=cfg.get("fps_alvo", ""))
        self.backend_camera = tk.StringVar(value=cfg.get("backend_camera", "auto"))
        self.modelo = tk.StringVar(value=cfg.get("modelo", "yolo26n.pt"))
        self.imgsz = tk.StringVar(value=cfg.get("imgsz", "640"))
        self.device = tk.StringVar(value=cfg.get("device", "auto"))
        self.ref_w = tk.StringVar(value=cfg.get("ref_w", "4.0"))
        self.ref_h = tk.StringVar(value=cfg.get("ref_h", "6.0"))
        self.larg = tk.StringVar(value=cfg.get("larg", "0.6"))
        self.aruco_lado = tk.StringVar(value=cfg.get("aruco_lado", "0.30"))
        self.altura_ponte = tk.StringVar(value=cfg.get("altura_ponte", ""))
        lente_salva = AQUI / "lente_camera.json"
        lente_cfg = str(cfg.get("lente", "nenhuma")).strip()
        if lente_cfg.lower() in ("geocalib", "auto"):
            lente_cfg = str(lente_salva) if lente_salva.exists() else "nenhuma"
        if lente_cfg != "nenhuma" and lente_cfg:
            # if it's the saved file or any path, treat as arquivo
            if Path(lente_cfg).is_file() or lente_cfg == str(lente_salva):
                self.lente_modo = tk.StringVar(value="arquivo" if lente_cfg != "nenhuma" else "nenhuma")
                self.lente_arquivo = tk.StringVar(value=lente_cfg if lente_cfg != "nenhuma" else str(lente_salva))
            else:
                self.lente_modo = tk.StringVar(value="nenhuma")
                self.lente_arquivo = tk.StringVar(value=str(lente_salva))
        else:
            self.lente_modo = tk.StringVar(value="nenhuma")
            self.lente_arquivo = tk.StringVar(value=str(lente_salva))
        opt_cfg = cfg.get("opt", {})
        self.reusar_calib_cena = tk.BooleanVar(value=bool(cfg.get("reusar_calib_cena", opt_cfg.get("reusar", False))))
        self.calibrando = False
        self.opt = {k: tk.BooleanVar(value=opt_cfg.get(k, False)) for k, *_ in OPCOES if k != "reusar"}

        self.montar_interface()
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.after(50, self.processar_fila)
        self.definir_status("Pronto", COR_OK)

    # ------------------------------------------------------------------ tema
    def aplicar_tema(self):
        if sv_ttk:
            sv_ttk.set_theme("dark")
        else:
            try:
                self.estilo.theme_use("clam")
            except tk.TclError:
                pass
            self.estilo.configure("Accent.TButton", background="#16a34a", foreground="white")
            self.estilo.map("Accent.TButton", background=[("active", "#15803d"), ("disabled", "#555")])
        self.estilo.configure("Titulo.TLabel", font=("Segoe UI", 17, "bold"))
        self.estilo.configure("Sub.TLabel", foreground=COR_NEUTRO)
        self.estilo.configure("Parar.TButton", foreground=COR_ERRO)
        self.estilo.configure("Atalhos.TLabel", foreground=COR_NEUTRO, font=("Segoe UI", 9))
        self.estilo.configure("TFrame", padding=2)
        self.estilo.configure("TLabelframe", padding=8)
        self.estilo.configure("TButton", padding=(8, 5))
        self.estilo.configure("TEntry", padding=(6, 5))
        self.estilo.configure("TCombobox", padding=(6, 5))
        self.estilo.configure("TCheckbutton", padding=(2, 4))

    # ------------------------------------------------------------- interface
    def montar_interface(self):
        raiz = ttk.Frame(self, padding=10)
        raiz.pack(fill="both", expand=True)
        raiz.columnconfigure(0, weight=1)
        raiz.rowconfigure(0, weight=1)

        abas = ttk.Notebook(raiz)
        abas.grid(row=0, column=0, sticky="nsew")

        # Aba 1: operação, vídeo, ações, resultados e log
        principal = ttk.Frame(abas, padding=12)
        principal.columnconfigure(0, weight=1)
        principal.rowconfigure(5, weight=1)
        abas.add(principal, text="  Operação  ")

        cab = ttk.Frame(principal)
        cab.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(cab, text="Zonas de risco em convés", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(cab, text="Hack IA++ · Desafio 06 · Detecção de pessoas sob carga suspensa",
                  style="Sub.TLabel").pack(anchor="w")

        f = ttk.LabelFrame(principal, text="Vídeo, câmera e execução", padding=10)
        f.grid(row=1, column=0, sticky="ew", pady=4)
        f.columnconfigure(1, weight=1)
        f.columnconfigure(3, weight=2)

        ttk.Label(f, text="Fonte").grid(row=0, column=0, sticky="e", padx=(0, 8), pady=4)
        cb_fonte = ttk.Combobox(f, textvariable=self.fonte_modo, width=16, state="readonly",
                                values=list(FONTES))
        cb_fonte.grid(row=0, column=1, sticky="w", pady=4)
        ttk.Label(f, text="Vídeo / índice / URL").grid(row=0, column=2, sticky="e", padx=(16, 8), pady=4)
        ttk.Entry(f, textvariable=self.video).grid(row=0, column=3, sticky="ew", pady=4)
        ttk.Button(f, text="Escolher…", command=self.escolher).grid(row=0, column=4, padx=(8, 0), pady=4)
        Tooltip(cb_fonte, "Arquivo mantém o modo de vídeo atual. Câmera ou URL lê ao vivo: índice 0/1, rtsp://... ou http://...")

        ttk.Label(f, text="Calibração").grid(row=1, column=0, sticky="e", padx=(0, 8), pady=4)
        e_calib = ttk.Entry(f, textvariable=self.calib_nome)
        e_calib.grid(row=1, column=1, sticky="ew", pady=4)
        Tooltip(e_calib, "Nome base do arquivo <nome>_calib.json. Em câmera evita 0_calib.json; ex.: celular-hotel.")
        ttk.Label(f, text="Resolução").grid(row=1, column=2, sticky="e", padx=(16, 8), pady=4)
        e_res = ttk.Entry(f, textvariable=self.resolucao, width=12)
        e_res.grid(row=1, column=3, sticky="w", pady=4)
        Tooltip(e_res, "Opcional, só câmera: LxA, ex.: 1280x720. Vazio mantém o padrão do dispositivo.")

        ttk.Label(f, text="fps alvo").grid(row=2, column=0, sticky="e", padx=(0, 8), pady=4)
        e_fps = ttk.Entry(f, textvariable=self.fps_alvo, width=8)
        e_fps.grid(row=2, column=1, sticky="w", pady=4)
        Tooltip(e_fps, "Opcional, só câmera: fps pedido ao dispositivo. O fps real é medido em execução.")
        ttk.Label(f, text="Backend").grid(row=2, column=2, sticky="e", padx=(16, 8), pady=4)
        cb_backend = ttk.Combobox(f, textvariable=self.backend_camera, width=10, state="readonly",
                                  values=["auto", "dshow", "msmf", "v4l2"])
        cb_backend.grid(row=2, column=3, sticky="w", pady=4)
        Tooltip(cb_backend, "Backend do OpenCV para câmera local. No Windows, dshow costuma ser mais estável; v4l2 no Linux.")

        ttk.Label(f, text="Modelo").grid(row=3, column=0, sticky="e", padx=(0, 8), pady=4)
        ttk.Combobox(f, textvariable=self.modelo, width=16, state="readonly",
                     values=["yolo26n.pt", "yolo26s.pt", "yolo26m.pt", "yolo26x.pt"]
                     ).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Label(f, text="imgsz").grid(row=3, column=2, sticky="e", padx=(16, 8), pady=4)
        ttk.Combobox(f, textvariable=self.imgsz, width=8, state="readonly",
                     values=["480", "640", "928"]).grid(row=3, column=3, sticky="w", pady=4)
        ttk.Label(f, text="Processamento").grid(row=4, column=0, sticky="e", padx=(0, 8), pady=4)
        ttk.Combobox(f, textvariable=self.device, width=16, state="readonly",
                     values=["auto", "cuda", "cpu"]).grid(row=4, column=1, sticky="w", pady=4)
        ttk.Label(f, text="auto = GPU NVIDIA se houver, senão CPU",
                  style="Sub.TLabel").grid(row=4, column=2, columnspan=3, sticky="w", padx=(16, 0), pady=4)

        b = ttk.Frame(principal)
        b.grid(row=2, column=0, sticky="ew", pady=(10, 6))
        self.btn_iniciar = ttk.Button(b, text="▶  INICIAR", style="Accent.TButton", command=self.iniciar)
        self.btn_iniciar.pack(side="left", ipadx=14, ipady=4)
        self.btn_parar = ttk.Button(b, text="■  Parar", style="Parar.TButton",
                                    command=self.parar, state="disabled")
        self.btn_parar.pack(side="left", padx=(8, 0), ipady=4)
        ttk.Button(b, text="Pasta de saída",
                   command=lambda: (SAIDA.mkdir(exist_ok=True), abrir(SAIDA))).pack(side="right", ipady=4)
        ttk.Button(b, text="Resultados / clipes", command=self.resultados).pack(side="right", padx=8, ipady=4)

        lf = ttk.LabelFrame(principal, text="Log da execução", padding=6)
        lf.grid(row=5, column=0, sticky="nsew", pady=4)
        lf.columnconfigure(0, weight=1)
        lf.rowconfigure(0, weight=1)
        self.log = tk.Text(lf, height=10, bg=COR_LOG_BG, fg=COR_LOG_FG, insertbackground="white",
                           font=("Consolas", 9), wrap="word", relief="flat", padx=8, pady=6)
        self.log.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(lf, command=self.log.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=sb.set)
        for tag, cor in (("erro", COR_ERRO), ("ok", COR_OK), ("alerta", COR_ALERTA), ("info", COR_INFO)):
            self.log.tag_config(tag, foreground=cor)
        ttk.Button(lf, text="Limpar", command=self.limpar_log).grid(row=1, column=0, sticky="e", pady=(6, 0))

        ttk.Label(principal, style="Atalhos.TLabel",
                  text="No vídeo:  Q sai · ESPAÇO pausa · R remarca · 1/2/3 altura · G grade · H info · F tela cheia"
                  ).grid(row=6, column=0, sticky="w", pady=(6, 0))

        barra = ttk.Frame(principal)
        barra.grid(row=7, column=0, sticky="ew", pady=(8, 0))
        self.lbl_ponto = ttk.Label(barra, text="●", font=("Segoe UI", 12))
        self.lbl_ponto.pack(side="left")
        self.lbl_status = ttk.Label(barra, text="")
        self.lbl_status.pack(side="left", padx=6)

        # Aba 2: somente configurações
        configuracoes = ttk.Frame(abas, padding=12)
        configuracoes.columnconfigure(0, weight=1)
        abas.add(configuracoes, text="  Configurações  ")

        presets = ttk.LabelFrame(configuracoes, text="Presets rápidos", padding=10)
        presets.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Button(presets, text="Sintético (lente nenhuma)", command=self.preset_sintetico).pack(side="left", padx=(0, 8))
        ttk.Button(presets, text="Câmera real (lente arquivo, reusar calib)", command=self.preset_camera_real).pack(side="left")
        Tooltip(presets.winfo_children()[0] if presets.winfo_children() else presets, "Define lente=nenhuma e reusar calibração desligado como ponto de partida.")
        c = ttk.LabelFrame(configuracoes, text="Calibração (medidas reais)", padding=10)
        c.grid(row=1, column=0, sticky="ew", pady=4)
        c.columnconfigure(1, weight=1)
        campos = (("Retângulo no chão: largura (m)", self.ref_w),
                  ("comprimento (m)", self.ref_h),
                  ("Largura da carga (m)", self.larg))
        for i, (rot, var) in enumerate(campos):
            ttk.Label(c, text=rot).grid(row=i, column=0, sticky="e", padx=(0, 8), pady=4)
            ttk.Entry(c, textvariable=var, width=10, justify="center").grid(row=i, column=1, sticky="w", pady=4)

        ttk.Label(c, text="Lado do marcador (m)").grid(row=3, column=0, sticky="e", padx=(0, 8), pady=4)
        e_lado = ttk.Entry(c, textvariable=self.aruco_lado, width=10, justify="center")
        e_lado.grid(row=3, column=1, sticky="w", pady=4)
        Tooltip(e_lado, "Lado do quadrado PRETO impresso, medido com régua (ex.: 0.15).")

        ttk.Label(c, text="Lente (GeoCalib/lente_camera.json)").grid(row=4, column=0, sticky="e", padx=(0, 8), pady=4)
        self.cb_lente_modo = ttk.Combobox(c, textvariable=self.lente_modo, width=28, state="readonly",
                                          values=["nenhuma", "arquivo"])
        self.cb_lente_modo.grid(row=4, column=1, sticky="w", pady=4)
        Tooltip(self.cb_lente_modo, "Em vídeo sintético sem distorção, 'nenhuma' costuma ser melhor. Em câmera real com distorção, usar arquivo calibrado pode ajudar.")

        btn_lente = ttk.Frame(c)
        btn_lente.grid(row=5, column=1, sticky="w", pady=(2, 4))
        ttk.Button(btn_lente, text="Escolher lente_camera.json…", command=self.escolher_lente).pack(side="left")
        self.btn_calibrar = ttk.Button(btn_lente, text="Calibrar lente agora (GeoCalib)", command=self.calibrar_camera)
        self.btn_calibrar.pack(side="left", padx=(8, 0))
        ttk.Label(c, text=f"Arquivo: {Path(self.lente_arquivo.get()).name if self.lente_arquivo.get() else '(nenhum)'}",
                  style="Sub.TLabel").grid(row=6, column=1, sticky="w")

        ttk.Checkbutton(c, text="Reusar calibração de cena salva (*_calib.json) — se desligado, recalibra no primeiro frame",
                        variable=self.reusar_calib_cena).grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(c, text="Altura da ponte/carrinho (m) — vazio = cabo 4 m", style="Sub.TLabel").grid(row=8, column=0, columnspan=2, sticky="w", pady=(8, 2))
        e_ponte = ttk.Entry(c, textvariable=self.altura_ponte, width=10, justify="center")
        e_ponte.grid(row=9, column=1, sticky="w", pady=4)
        Tooltip(e_ponte, "Altura do ponto de fixacao do cabo (carrinho), medida com trena. Vazio = cabo de 4 m.")

        o = ttk.LabelFrame(configuracoes, text="Opções", padding=10)
        o.grid(row=2, column=0, sticky="ew", pady=(12, 4))
        o.columnconfigure(0, weight=1)
        o.columnconfigure(1, weight=1)
        for i, (chave, _flag, rot, dica) in enumerate(OPCOES):
            cb = ttk.Checkbutton(o, text=rot, variable=self.opt[chave])
            cb.grid(row=i // 2, column=i % 2, sticky="w", padx=4, pady=3)
            Tooltip(cb, dica)

        ttk.Label(configuracoes,
                  text="Alterações são gravadas automaticamente ao iniciar ou fechar o programa.",
                  style="Sub.TLabel").grid(row=3, column=0, sticky="w", pady=(12, 0))

    # ---------------------------------------------------------------- estado
    def definir_status(self, texto, cor):
        self.lbl_status.config(text=texto)
        self.lbl_ponto.config(foreground=cor)

    def limpar_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def escreve(self, s):
        baixo = s.lower()
        if any(p in baixo for p in ("traceback", "error", "erro", "exception", "falha")):
            tag = "erro"
        elif any(p in baixo for p in ("alerta", "alert", "perigo", "risco")):
            tag = "alerta"
        elif any(p in baixo for p in ("salvo", "ok", "conclu", "finaliz", "sucesso")):
            tag = "ok"
        elif s.startswith("["):
            tag = "info"
        else:
            tag = None

        self.log.configure(state="normal")
        self.log.insert("end", s, tag)
        linhas = int(self.log.index("end-1c").split(".")[0])
        if linhas > 1200:
            self.log.delete("1.0", f"{linhas - 1200}.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def em_execucao(self):
        return self.proc is not None and self.proc.poll() is None

    def calibrar_camera(self):
        """Executa GeoCalib uma vez no primeiro quadro e salva a lente para uso posterior."""
        if getattr(self, "calibrando", False):
            return
        if self.fonte_modo.get() != FONTES[0] or not Path(self.video.get()).is_file():
            messagebox.showwarning(
                "Vídeo",
                "GeoCalib no launcher usa um arquivo de vídeo. Em câmera, o motor calibra no primeiro quadro ao iniciar.")
            return

        self.calibrando = True
        self.btn_calibrar.config(state="disabled")
        self.definir_status("Calibrando câmera…", COR_ALERTA)
        self.escreve("[calibração] Executando GeoCalib no primeiro quadro; aguarde…\n")

        def executar():
            try:
                import cv2
                import calib_auto

                cap = cv2.VideoCapture(self.video.get())
                ok, frame = cap.read()
                cap.release()
                if not ok:
                    raise RuntimeError("Não foi possível ler o primeiro quadro do vídeo.")

                lente, info = calib_auto.preparar_lente("geocalib", frame)
                destino = AQUI / "lente_camera.json"
                destino.write_text(json.dumps(lente.para_dict(), indent=2, ensure_ascii=False), encoding="utf-8")

                def concluir():
                    self.calibrando = False
                    self.btn_calibrar.config(state="normal")
                    self.lente_arquivo.set(str(destino))
                    self.lente_modo.set("arquivo")
                    self.salvar_config()
                    hfov = info.get("hfov_graus")
                    extra = f" | FOV {hfov:.1f} graus" if hfov is not None else ""
                    self.escreve(f"[ok] Lente calibrada salva em {destino.name}{extra}.\n")
                    self.definir_status("Lente calibrada e pronta", COR_OK)
                    messagebox.showinfo("Lente calibrada", "Calibração concluída e salva em lente_camera.json.")

                self.after(0, concluir)
            except Exception as exc:
                def falhar():
                    self.calibrando = False
                    self.btn_calibrar.config(state="normal")
                    self.escreve(f"[erro] Falha na calibração: {exc}\n")
                    self.definir_status("Falha ao calibrar câmera", COR_ERRO)
                    messagebox.showerror("Calibração da câmera", str(exc))

                self.after(0, falhar)

        threading.Thread(target=executar, daemon=True).start()

    def alternar_botoes(self, rodando):
        self.btn_iniciar.config(state="disabled" if rodando else "normal")
        self.btn_parar.config(state="normal" if rodando else "disabled")

    # ---------------------------------------------------------------- config
    def carregar_config(self):
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def salvar_config(self):
        lente_val = "nenhuma"
        if self.lente_modo.get() == "arquivo":
            lente_val = self.lente_arquivo.get().strip() or "nenhuma"
        cfg = {"video": self.video.get(), "modelo": self.modelo.get(), "imgsz": self.imgsz.get(),
               "device": self.device.get(),
               "fonte_modo": self.fonte_modo.get(), "calib_nome": self.calib_nome.get(),
               "resolucao": self.resolucao.get(), "fps_alvo": self.fps_alvo.get(),
               "backend_camera": self.backend_camera.get(),
               "ref_w": self.ref_w.get(), "ref_h": self.ref_h.get(), "larg": self.larg.get(),
               "aruco_lado": self.aruco_lado.get(), "lente": lente_val, "altura_ponte": self.altura_ponte.get(),
               "reusar_calib_cena": self.reusar_calib_cena.get(),
               "opt": {k: v.get() for k, v in self.opt.items()}}
        try:
            CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def preset_sintetico(self):
        self.fonte_modo.set(FONTES[0])
        self.lente_modo.set("nenhuma")
        self.reusar_calib_cena.set(False)
        self.escreve("[preset] Sintético: fonte=arquivo, lente=nenhuma, reusar calib cena=OFF (ajuste --fov no CLI se precisar, padrão 70°).\n")

    def preset_camera_real(self):
        lente_salva = AQUI / "lente_camera.json"
        if lente_salva.exists():
            self.lente_arquivo.set(str(lente_salva))
            self.lente_modo.set("arquivo")
        else:
            self.lente_modo.set("nenhuma")
        self.reusar_calib_cena.set(True)
        self.escreve("[preset] Câmera real: lente=arquivo se existir, reusar calib cena=ON.\n")

    # ------------------------------------------------------------------ ações
    def escolher(self):
        p = filedialog.askopenfilename(
            filetypes=[("Vídeos", "*.mp4 *.avi *.mov *.mkv"), ("Todos", "*.*")])
        if p:
            self.video.set(p)
            self.fonte_modo.set(FONTES[0])

    def escolher_lente(self):
        p = filedialog.askopenfilename(
            title="Escolher lente_camera.json",
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")], initialdir=str(AQUI))
        if p:
            self.lente_arquivo.set(p)
            self.lente_modo.set("arquivo")

    def validar(self):
        if not SCRIPT.exists():
            messagebox.showerror("Faltando", f"Não achei {SCRIPT.name} nesta pasta.")
            return None
        camera = self.fonte_modo.get() == FONTES[1]
        if camera:
            if not self.video.get().strip():
                messagebox.showerror("Câmera", "Informe o índice (ex.: 0) ou a URL (ex.: rtsp://192.168.0.20:8554/live).")
                return None
        elif not Path(self.video.get()).is_file():
            messagebox.showerror("Vídeo", "Escolha um vídeo (botão 'Escolher…').")
            return None
        try:
            medidas = [para_float(v.get()) for v in (self.ref_w, self.ref_h, self.larg)]
            if any(m <= 0 for m in medidas):
                raise ValueError
            if self.opt["aruco"].get() and para_float(self.aruco_lado.get()) <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Calibração", "As medidas devem ser números positivos (ex.: 4.0 ou 4,0).")
            return None
        return medidas, ("camera" if camera else "arquivo")

    def iniciar(self):
        if self.em_execucao():
            return messagebox.showinfo("Em execução", "A demo já está rodando.")
        dados = self.validar()
        if dados is None:
            return
        (ref_w, ref_h, larg), fonte = dados
        camera = fonte == "camera"
        self.salvar_config()

        cmd = [sys.executable, "-u", str(SCRIPT), "--video", self.video.get(),
               "--fonte", fonte,
               "--modelo", self.modelo.get(), "--imgsz", self.imgsz.get(),
               "--device", self.device.get(),
               "--saida", str(SAIDA), "--largura-carga", str(larg)]
        if camera:
            nome = self.calib_nome.get().strip()
            if nome:
                cmd += ["--calib-nome", nome]
            if self.resolucao.get().strip():
                cmd += ["--resolucao", self.resolucao.get().strip()]
            if self.fps_alvo.get().strip():
                try:
                    fps = para_float(self.fps_alvo.get())
                except ValueError:
                    fps = 0.0
                if fps > 0:
                    cmd += ["--fps-alvo", str(fps)]
            if self.backend_camera.get() != "auto":
                cmd += ["--backend-camera", self.backend_camera.get()]
        try:
            hp = para_float(self.altura_ponte.get()) if self.altura_ponte.get().strip() else 0.0
        except ValueError:
            hp = 0.0
        if hp > 0:
            cmd += ["--altura-ponte", str(hp)]
        if self.reusar_calib_cena.get():
            cmd.append("--reusar-calib")
        for chave, flag, *_ in OPCOES:
            if self.opt[chave].get():
                cmd.append(flag)
        usa_aruco = self.opt["aruco"].get()
        if usa_aruco:
            cmd += ["--aruco-larg", str(ref_w), "--aruco-comp", str(ref_h),
                    "--aruco-lado", str(para_float(self.aruco_lado.get()))]
        if self.lente_modo.get() == "arquivo":
            lente = self.lente_arquivo.get().strip()
            if lente and Path(lente).is_file():
                cmd += ["--lente", lente]
        # aviso sintético + lente (passo 5)
        nome_vid = Path(self.video.get()).name.lower()
        if (not camera and self.lente_modo.get() == "arquivo"
                and ("sintetico" in nome_vid or "synthetic" in nome_vid)):
            if not messagebox.askyesno("Aviso (vídeo sintético)", "Vídeo parece sintético e lente está ativa. Em sintéticos sem distorção, isso costuma piorar 3D. Continuar assim?"):
                return

        self.log.delete("1.0", "end")
        self.escreve("[início] Siga as janelas de calibração: carga > gancho > prumo > "
                     + ("convés (o chão vem dos marcadores ArUco).\n" if usa_aruco else "4 cantos > convés.\n"))
        self.escreve(f"[config] fonte = {'câmera/URL' if camera else 'arquivo'}\n")
        if camera:
            extras = []
            if self.calib_nome.get().strip():
                extras.append(f"calibração = {self.calib_nome.get().strip()}")
            if self.resolucao.get().strip():
                extras.append(f"resolução = {self.resolucao.get().strip()}")
            if self.fps_alvo.get().strip():
                extras.append(f"fps alvo = {self.fps_alvo.get().strip()}")
            if self.backend_camera.get() != "auto":
                extras.append(f"backend = {self.backend_camera.get()}")
            if extras:
                self.escreve("[config] " + " | ".join(extras) + "\n")
        if self.lente_modo.get() == "arquivo":
            self.escreve(f"[config] lente = {self.lente_arquivo.get()}\n")
        else:
            self.escreve("[config] lente = nenhuma\n")
        self.escreve(f"[config] reusar calibração de cena = {self.reusar_calib_cena.get()}\n")
        try:
            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            self.proc = subprocess.Popen(cmd, cwd=AQUI, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                         errors="replace", env=env, bufsize=1)
        except Exception as e:
            self.escreve(f"Erro ao iniciar: {e}\n")
            self.definir_status("Falha ao iniciar", COR_ERRO)
            return

        nome_calib = nome_calibracao(self.video.get(), self.calib_nome.get().strip() or None,
                                     ao_vivo=camera)
        calib = SAIDA / f"{nome_calib}_calib.json"
        calibrando = not (self.reusar_calib_cena.get() and calib.exists())
        if calibrando and not usa_aruco:
            try:
                self.proc.stdin.write(f"{ref_w}\n{ref_h}\n")
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError):
                pass
        self.definir_status("Calibrando / em execução…" if calibrando else "Em execução…", COR_ALERTA)
        self.alternar_botoes(True)
        threading.Thread(target=self.ler, args=(self.proc,), daemon=True).start()

    def ler(self, proc):
        """Thread: lê a saída e entrega via fila (a UI só é tocada na thread principal)."""
        for linha in proc.stdout:
            self.fila.put(("linha", linha))
        self.fila.put(("fim", proc.wait()))

    def processar_fila(self):
        try:
            while True:
                tipo, dado = self.fila.get_nowait()
                if tipo == "linha":
                    self.escreve(dado)
                else:
                    self.finalizou(dado)
        except queue.Empty:
            pass
        self.after(50, self.processar_fila)

    def finalizou(self, codigo):
        self.alternar_botoes(False)
        if codigo == 0:
            self.escreve("\n[finalizado com sucesso]\n")
            self.definir_status("Finalizado", COR_OK)
        else:
            self.escreve(f"\n[encerrado, código {codigo}]\n")
            self.definir_status(f"Encerrado (código {codigo})", COR_ERRO if codigo > 0 else COR_NEUTRO)

    def parar(self):
        if self.em_execucao():
            self.proc.terminate()
            self.definir_status("Parando…", COR_ALERTA)

    def fechar(self):
        if self.em_execucao():
            if not messagebox.askyesno("Sair", "A demo ainda está rodando. Encerrar e sair?"):
                return
            self.proc.terminate()
        self.salvar_config()
        self.destroy()

    # ------------------------------------------------------------- resultados
    def resultados(self):
        w = tk.Toplevel(self)
        w.title("Resultados")
        w.geometry("680x600")
        w.minsize(560, 480)
        corpo = ttk.Frame(w, padding=14)
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(2, weight=1)
        corpo.rowconfigure(4, weight=2)

        # Resumo
        ttk.Label(corpo, text="Resumo da execução", style="Titulo.TLabel").grid(row=0, column=0, sticky="w")
        cards = ttk.Frame(corpo)
        cards.grid(row=1, column=0, sticky="ew", pady=8)
        detalhe = tk.Text(corpo, height=6, bg=COR_LOG_BG, fg=COR_LOG_FG, font=("Consolas", 9),
                          relief="flat", padx=8, pady=6)
        detalhe.grid(row=2, column=0, sticky="nsew")

        rj = SAIDA / "resumo.json"
        dados = None
        if rj.exists():
            try:
                dados = json.loads(rj.read_text(encoding="utf-8"))
            except Exception as e:
                detalhe.insert("end", f"Não consegui ler resumo.json: {e}")
        else:
            detalhe.insert("end", "Ainda sem resumo.json (rode a demo primeiro).")

        if isinstance(dados, dict):
            escalares = [(k, v) for k, v in dados.items() if isinstance(v, (int, float, str, bool))][:4]
            for i, (k, v) in enumerate(escalares):
                cards.columnconfigure(i, weight=1)
                card = ttk.Frame(cards, padding=8, relief="groove")
                card.grid(row=0, column=i, sticky="ew", padx=4)
                val = f"{v:.2f}" if isinstance(v, float) else str(v)
                ttk.Label(card, text=val, font=("Segoe UI", 16, "bold")).pack()
                ttk.Label(card, text=k.replace("_", " "), style="Sub.TLabel").pack()
            detalhe.insert("end", json.dumps(dados, indent=2, ensure_ascii=False))
        elif dados is not None:
            detalhe.insert("end", json.dumps(dados, indent=2, ensure_ascii=False))
        detalhe.config(state="disabled")

        # Clipes
        ttk.Label(corpo, text="Clipes de evidência (duplo clique abre)").grid(
            row=3, column=0, sticky="w", pady=(10, 4))
        pasta = SAIDA / "clipes"
        clipes = sorted(pasta.glob("*.mp4")) if pasta.exists() else []

        tree = ttk.Treeview(corpo, columns=("tam", "data"), show="tree headings", height=8)
        tree.heading("#0", text="Clipe")
        tree.heading("tam", text="Tamanho")
        tree.heading("data", text="Gerado em")
        tree.column("#0", width=300)
        tree.column("tam", width=90, anchor="e")
        tree.column("data", width=140, anchor="center")
        tree.grid(row=4, column=0, sticky="nsew")
        for cp in clipes:
            st = cp.stat()
            tree.insert("", "end", iid=str(cp), text=cp.name,
                        values=(f"{st.st_size / 1_048_576:.1f} MB",
                                datetime.fromtimestamp(st.st_mtime).strftime("%d/%m %H:%M")))
        if not clipes:
            tree.insert("", "end", text="(nenhum clipe encontrado)")

        def abrir_sel(_=None):
            sel = tree.selection()
            if sel and Path(sel[0]).is_file():
                abrir(sel[0])

        tree.bind("<Double-Button-1>", abrir_sel)

        bt = ttk.Frame(corpo)
        bt.grid(row=5, column=0, sticky="e", pady=(10, 0))
        ttk.Button(bt, text="Abrir clipe", command=abrir_sel).pack(side="left", padx=4)
        ttk.Button(bt, text="Abrir pasta", command=lambda: abrir(pasta if pasta.exists() else SAIDA)
                   ).pack(side="left", padx=4)
        ttk.Button(bt, text="Fechar", command=w.destroy).pack(side="left", padx=4)


if __name__ == "__main__":
    mutex = None
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

        # Mutex impede que iniciar.bat ou dois atalhos criem duas instâncias do launcher.
        try:
            import ctypes
            mutex = ctypes.windll.kernel32.CreateMutexW(None, True, "Local\\VIGIA_Projector_Launcher")
            if ctypes.windll.kernel32.GetLastError() == 183:
                mutex = None
                raise SystemExit(0)
        except SystemExit:
            raise
        except Exception:
            mutex = None

    app = App()
    if sys.platform.startswith("win"):
        try:
            app.tk.call("tk", "scaling", 1.18)
        except tk.TclError:
            pass
    app.mainloop()

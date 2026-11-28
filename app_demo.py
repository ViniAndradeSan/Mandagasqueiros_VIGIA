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

try:  # tema moderno, opcional
    import sv_ttk
except ImportError:
    sv_ttk = None

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI / "demo_integrada_v3.py"
SAIDA = AQUI / "saida"
CONFIG = AQUI / "app_demo_config.json"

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
    ("reusar", "--reusar-calib", "Reusar calibração salva",
     "Pula a calibração se já existir um arquivo _calib.json para este vídeo."),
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
        self.geometry("820x760")
        self.minsize(720, 640)
        self.proc = None
        self.fila = queue.Queue()

        self.estilo = ttk.Style(self)
        self.aplicar_tema()

        cfg = self.carregar_config()
        self.video = tk.StringVar(value=cfg.get("video", ""))
        self.modelo = tk.StringVar(value=cfg.get("modelo", "yolo26s.pt"))
        self.imgsz = tk.StringVar(value=cfg.get("imgsz", "640"))
        self.device = tk.StringVar(value=cfg.get("device", "auto"))
        self.ref_w = tk.StringVar(value=cfg.get("ref_w", "4.0"))
        self.ref_h = tk.StringVar(value=cfg.get("ref_h", "6.0"))
        self.larg = tk.StringVar(value=cfg.get("larg", "1.5"))
        self.aruco_lado = tk.StringVar(value=cfg.get("aruco_lado", "0.15"))
        self.lente = tk.StringVar(value=cfg.get("lente", "nenhuma"))
        self.opt = {k: tk.BooleanVar(value=cfg.get("opt", {}).get(k, False)) for k, *_ in OPCOES}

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

    # ------------------------------------------------------------- interface
    def montar_interface(self):
        raiz = ttk.Frame(self, padding=16)
        raiz.pack(fill="both", expand=True)
        raiz.columnconfigure(0, weight=1)
        raiz.rowconfigure(5, weight=1)

        # Cabeçalho
        cab = ttk.Frame(raiz)
        cab.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ttk.Label(cab, text="Zonas de risco em convés", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(cab, text="Hack IA++ · Desafio 06 · Detecção de pessoas sob carga suspensa",
                  style="Sub.TLabel").pack(anchor="w")

        # Vídeo e modelo
        f = ttk.LabelFrame(raiz, text="Vídeo e modelo", padding=10)
        f.grid(row=1, column=0, sticky="ew", pady=4)
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="Vídeo").grid(row=0, column=0, sticky="e", padx=(0, 8), pady=4)
        ttk.Entry(f, textvariable=self.video).grid(row=0, column=1, columnspan=3, sticky="ew", pady=4)
        ttk.Button(f, text="Escolher…", command=self.escolher).grid(row=0, column=4, padx=(8, 0), pady=4)

        ttk.Label(f, text="Modelo").grid(row=1, column=0, sticky="e", padx=(0, 8), pady=4)
        ttk.Combobox(f, textvariable=self.modelo, width=16, state="readonly",
                     values=["yolo26n.pt", "yolo26s.pt", "yolo26m.pt", "yolo26x.pt"]
                     ).grid(row=1, column=1, sticky="w", pady=4)
        ttk.Label(f, text="imgsz").grid(row=1, column=2, sticky="e", padx=(16, 8), pady=4)
        ttk.Combobox(f, textvariable=self.imgsz, width=8, state="readonly",
                     values=["480", "640", "928"]).grid(row=1, column=3, sticky="w", pady=4)
        ttk.Label(f, text="Processamento").grid(row=2, column=0, sticky="e", padx=(0, 8), pady=4)
        ttk.Combobox(f, textvariable=self.device, width=16, state="readonly",
                     values=["auto", "cuda", "cpu"]).grid(row=2, column=1, sticky="w", pady=4)
        ttk.Label(f, text="auto = GPU NVIDIA se houver, senão CPU",
                  style="Sub.TLabel").grid(row=2, column=2, columnspan=3, sticky="w", padx=(16, 0), pady=4)

        # Calibração
        c = ttk.LabelFrame(raiz, text="Calibração (medidas reais)", padding=10)
        c.grid(row=2, column=0, sticky="ew", pady=4)
        campos = (("Retângulo no chão: largura (m)", self.ref_w),
                  ("comprimento (m)", self.ref_h),
                  ("Largura da carga (m)", self.larg))
        for i, (rot, var) in enumerate(campos):
            ttk.Label(c, text=rot).grid(row=0, column=2 * i, sticky="e", padx=(0 if i == 0 else 14, 6))
            ttk.Entry(c, textvariable=var, width=7, justify="center").grid(row=0, column=2 * i + 1)
        ttk.Label(c, text="Lado do marcador (m)").grid(row=1, column=0, sticky="e", padx=(0, 6), pady=(8, 0))
        e_lado = ttk.Entry(c, textvariable=self.aruco_lado, width=7, justify="center")
        e_lado.grid(row=1, column=1, pady=(8, 0))
        Tooltip(e_lado, "Lado do quadrado PRETO impresso, medido com régua (ex.: 0.15). Só vale com ArUco.")
        ttk.Label(c, text="Lente").grid(row=1, column=2, sticky="e", padx=(14, 6), pady=(8, 0))
        cb_lente = ttk.Combobox(c, textvariable=self.lente, width=22,
                                values=["nenhuma", "geocalib"])
        cb_lente.grid(row=1, column=3, columnspan=3, sticky="w", pady=(8, 0))
        Tooltip(cb_lente, "Corrige a distorção da câmera. 'geocalib' estima de 1 quadro (precisa do GeoCalib "
                          "instalado e de internet na 1ª vez). Ou digite o caminho de um lente.json.")

        # Opções
        o = ttk.LabelFrame(raiz, text="Opções", padding=10)
        o.grid(row=3, column=0, sticky="ew", pady=4)
        o.columnconfigure(0, weight=1)
        o.columnconfigure(1, weight=1)
        for i, (chave, _flag, rot, dica) in enumerate(OPCOES):
            cb = ttk.Checkbutton(o, text=rot, variable=self.opt[chave])
            cb.grid(row=i // 2, column=i % 2, sticky="w", padx=4, pady=3)
            Tooltip(cb, dica)

        # Botões
        b = ttk.Frame(raiz)
        b.grid(row=4, column=0, sticky="ew", pady=(10, 6))
        self.btn_iniciar = ttk.Button(b, text="▶  INICIAR", style="Accent.TButton", command=self.iniciar)
        self.btn_iniciar.pack(side="left", ipadx=14, ipady=4)
        self.btn_parar = ttk.Button(b, text="■  Parar", style="Parar.TButton",
                                    command=self.parar, state="disabled")
        self.btn_parar.pack(side="left", padx=(8, 0), ipady=4)
        ttk.Button(b, text="Pasta de saída",
                   command=lambda: (SAIDA.mkdir(exist_ok=True), abrir(SAIDA))).pack(side="right", ipady=4)
        ttk.Button(b, text="Resultados / clipes", command=self.resultados).pack(side="right", padx=8, ipady=4)

        # Log
        lf = ttk.LabelFrame(raiz, text="Log", padding=6)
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
        ttk.Button(lf, text="Limpar", command=lambda: self.log.delete("1.0", "end")
                   ).grid(row=1, column=0, sticky="e", pady=(6, 0))

        # Atalhos + status
        ttk.Label(raiz, style="Atalhos.TLabel",
                  text="Na janela do vídeo:  Q sai · ESPAÇO pausa · R remarca · 1/2/3 altura · "
                       "G grade · H info técnica · F tela cheia"
                  ).grid(row=6, column=0, sticky="w", pady=(6, 0))

        barra = ttk.Frame(raiz)
        barra.grid(row=7, column=0, sticky="ew", pady=(8, 0))
        self.lbl_ponto = ttk.Label(barra, text="●", font=("Segoe UI", 12))
        self.lbl_ponto.pack(side="left")
        self.lbl_status = ttk.Label(barra, text="")
        self.lbl_status.pack(side="left", padx=6)

    # ---------------------------------------------------------------- estado
    def definir_status(self, texto, cor):
        self.lbl_status.config(text=texto)
        self.lbl_ponto.config(foreground=cor)

    def escreve(self, s):
        baixo = s.lower()
        if any(p in baixo for p in ("traceback", "error", "erro", "exception")):
            tag = "erro"
        elif any(p in baixo for p in ("alerta", "alert", "perigo", "risco")):
            tag = "alerta"
        elif any(p in baixo for p in ("salvo", "ok", "conclu", "finaliz")):
            tag = "ok"
        elif s.startswith("["):
            tag = "info"
        else:
            tag = None
        self.log.insert("end", s, tag)
        self.log.see("end")

    def em_execucao(self):
        return self.proc is not None and self.proc.poll() is None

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
        cfg = {"video": self.video.get(), "modelo": self.modelo.get(), "imgsz": self.imgsz.get(),
               "device": self.device.get(),
               "ref_w": self.ref_w.get(), "ref_h": self.ref_h.get(), "larg": self.larg.get(),
               "aruco_lado": self.aruco_lado.get(), "lente": self.lente.get(),
               "opt": {k: v.get() for k, v in self.opt.items()}}
        try:
            CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    # ------------------------------------------------------------------ ações
    def escolher(self):
        p = filedialog.askopenfilename(
            filetypes=[("Vídeos", "*.mp4 *.avi *.mov *.mkv"), ("Todos", "*.*")])
        if p:
            self.video.set(p)

    def validar(self):
        if not SCRIPT.exists():
            messagebox.showerror("Faltando", f"Não achei {SCRIPT.name} nesta pasta.")
            return None
        if not Path(self.video.get()).is_file():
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
        return medidas

    def iniciar(self):
        if self.em_execucao():
            return messagebox.showinfo("Em execução", "A demo já está rodando.")
        medidas = self.validar()
        if medidas is None:
            return
        ref_w, ref_h, larg = medidas
        self.salvar_config()

        cmd = [sys.executable, "-u", str(SCRIPT), "--video", self.video.get(),
               "--modelo", self.modelo.get(), "--imgsz", self.imgsz.get(),
               "--device", self.device.get(),
               "--saida", str(SAIDA), "--largura-carga", str(larg)]
        for chave, flag, *_ in OPCOES:
            if self.opt[chave].get():
                cmd.append(flag)
        usa_aruco = self.opt["aruco"].get()
        if usa_aruco:
            cmd += ["--aruco-larg", str(ref_w), "--aruco-comp", str(ref_h),
                    "--aruco-lado", str(para_float(self.aruco_lado.get()))]
        lente = self.lente.get().strip()
        if lente and lente.lower() != "nenhuma":
            cmd += ["--lente", lente]

        self.log.delete("1.0", "end")
        self.escreve("[início] Siga as janelas de calibração: carga > gancho > prumo > "
                     + ("convés (o chão vem dos marcadores ArUco).\n" if usa_aruco else "4 cantos > convés.\n"))
        try:
            self.proc = subprocess.Popen(cmd, cwd=AQUI, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, bufsize=1)
        except Exception as e:
            self.escreve(f"Erro ao iniciar: {e}\n")
            self.definir_status("Falha ao iniciar", COR_ERRO)
            return

        calib = SAIDA / f"{Path(self.video.get()).stem}_calib.json"
        calibrando = not (self.opt["reusar"].get() and calib.exists())
        if calibrando and not usa_aruco:  # o script pede as medidas via input()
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
    if sys.platform.startswith("win"):  # evita interface borrada em telas de alta resolução
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().mainloop()

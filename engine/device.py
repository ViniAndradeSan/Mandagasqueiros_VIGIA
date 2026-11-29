

def resolver_dispositivo(pref):
    """Escolhe onde o YOLO roda. pref: 'auto' | 'cuda' | 'cpu' (ou indice/'cuda:N').
    Retorna (device_para_ultralytics, descricao_legivel)."""
    pref = str(pref).strip().lower()
    try:
        import torch
        tem_cuda = torch.cuda.is_available()
        nome = torch.cuda.get_device_name(0) if tem_cuda else None
        torch_cpu_only = torch.version.cuda is None
    except Exception:
        tem_cuda, nome, torch_cpu_only = False, None, True

    if pref == "cpu":
        return "cpu", "CPU (forcado)"
    if tem_cuda:
        dev = "0" if pref in ("auto", "cuda", "gpu") else pref.replace("cuda:", "")
        return dev, f"GPU NVIDIA: {nome}"
    if pref in ("cuda", "gpu") or pref.replace("cuda:", "").isdigit():
        motivo = ("o PyTorch instalado e a versao so-CPU (instale a build CUDA em pytorch.org/get-started/locally)"
                  if torch_cpu_only else "nenhuma GPU NVIDIA/driver detectado")
        print(f"AVISO: GPU pedida, mas {motivo}. Usando CPU.")
    return "cpu", "CPU"

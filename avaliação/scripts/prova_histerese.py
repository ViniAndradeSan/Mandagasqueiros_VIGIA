# -*- coding: utf-8 -*-
"""Os 5 testes de histerese/rejeicao do gancho (FusaoAltura) e a plausibilidade de S. Sem video.  python scripts/prova_histerese.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import geo3d
def novo(): return geo3d.FusaoAltura(0.30, 1.0, 0.5, 5, 1.5)
def passo(f,n,t0,zp,pok,zg,gok):
    r=None
    for i in range(n): r=f.atualizar(t0+0.1*i,zp,pok,zg,gok); 
    return r
print("T0 numerico do texto: z_prumo=1.0, z_gancho=2.1, prumo_ok -> ",end=""); f=novo(); z,d,fo,rej=f.atualizar(0,1.0,True,2.1,True); print(f"z={z:.2f} div={d:.2f} fonte={fo} rejeitado={rej}")
f=novo(); fontes=[f.atualizar(0.1*i,1.0,True,1.05,True)[2] for i in range(5)]
print("T1 quatro quadros validos continuam no prumo; no quinto o gancho pode ser usado ->",fontes, "OK" if fontes[:4]==["prumo"]*4 and fontes[4]!="prumo" else "FALHA")
f=novo(); [f.atualizar(0.1*i,1.0,True,1.05,True) for i in range(6)]
z,d,fo,rej=f.atualizar(0.7,1.0,True,2.1,True)
print(f"T2 apos 5 validos, divergencia 1,1 m -> retorno IMEDIATO ao prumo, divergencia registrada: z={z:.2f} div={d:.2f} fonte={fo} rejeitado={rej}", "OK" if fo=="prumo" and abs(d-1.1)<1e-6 and rej else "FALHA (fonte=%s)"%fo)
z2,d2,fo2,rej2=f.atualizar(0.8,1.0,True,1.05,True)
print(f"T3 apos a rejeicao, UM quadro valido isolado nao reativa o gancho: fonte={fo2}", "OK" if fo2=="prumo" else "FALHA")
from engine.geo3d import AlturaGancho, s_plausivel
print("T4 S fora dos limites -> gancho rejeitado:", [s_plausivel(s,None,0.3) for s in (0.2,0.31,4.0,4.2,6.01)], "(esperado F,T,T,F,F)")
f=novo(); [f.atualizar(0.1*i,1.0,True,1.05,True) for i in range(6)]
z,d,fo,rej=f.atualizar(0.7,1.0,False,2.1,True)
print(f"T5 prumo indisponivel (congelado): comparacao NAO e juiz; fonte={fo} rejeitado={rej} divergencia={d:.2f} (informativa; prumo_ok=False vai no JSON)")

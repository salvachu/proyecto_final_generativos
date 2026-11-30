"""Entrena el planificador autoregresivo V4 con planes sintéticos de dos pisos."""

import argparse
import json
import random
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from plan_mision import PASOS, opciones
from salas import RAIZ


def corpus(n, seed):
    rng = random.Random(seed)
    planes, sectores, permitidos = [], [], []
    for i in range(n):
        sector, plan, mascaras = i % 4, [], []
        for t in range(PASOS):
            opts = opciones(plan, sector)
            mascaras.append([j in opts for j in range(7)])
            if t == 1:
                pesos = [1 + 2 * (abs(j - plan[0]) >= 2) for j in opts]
            elif t == 2:
                pesos = [1 + 4 * (abs(j - plan[1]) >= 3) for j in opts]
            elif t == 3:
                pesos = [1 + 3 * (abs(j - plan[2]) <= 1) for j in opts]
            elif t > 5:
                pesos = [1 / (1 + abs(j - plan[-1])) ** 2 for j in opts]
            else:
                pesos = [1] * len(opts)
            plan.append(rng.choices(opts, weights=pesos)[0])
        planes.append(plan)
        sectores.append(sector)
        permitidos.append(mascaras)
    return torch.tensor(planes), torch.tensor(sectores), torch.tensor(permitidos)


class Red(nn.Module):
    def __init__(self):
        super().__init__()
        self.sector = nn.Embedding(4, 96)
        self.pos = nn.Parameter(torch.zeros(PASOS, 96))
        self.token = nn.Parameter(torch.randn(PASOS, 7, 96) * 0.08)
        self.salida = nn.Linear(96, 7)

    def forward(self, p, sector, mascara):
        z = self.token[torch.arange(PASOS, device=p.device), p].cumsum(1)
        prev = F.pad(z[:, :-1], (0, 0, 1, 0))
        h = torch.tanh(self.sector(sector)[:, None] + self.pos + prev)
        return self.salida(h).masked_fill(~mascara, -1e9)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=RAIZ / "resultados")
    args = parser.parse_args()
    args.salida.mkdir(exist_ok=True, parents=True)
    torch.set_num_threads(3)
    torch.manual_seed(4361)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    train, val, test = [
        tuple(t.to(device) for t in corpus(n, s))
        for n, s in ((65536, 43200), (4096, 43201), (8192, 43202))
    ]
    print("Entrenando planificador en", device, flush=True)
    red = Red().to(device)
    opt = torch.optim.AdamW(red.parameters(), lr=0.003)
    pasos = 12000
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, pasos, eta_min=0.0001)

    @torch.no_grad()
    def medir(datos):
        p, s, m = datos
        return float(F.cross_entropy(red(p, s, m).flatten(0, 1), p.flatten()).item())

    mejor, historial = float("inf"), []
    for paso in range(1, pasos + 1):
        idx = torch.randint(len(train[0]), (256,), device=device)
        p, s, m = (t[idx] for t in train)
        loss = F.cross_entropy(red(p, s, m).flatten(0, 1), p.flatten())
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        sched.step()
        if paso % 500 == 0:
            error = medir(val)
            historial.append([paso, error])
            if error < mejor:
                mejor, elegido = error, paso
                estado = {
                    k: v.detach().cpu().clone() for k, v in red.state_dict().items()
                }
    red.load_state_dict(estado)
    informe = {
        "planes_entrenamiento": 65536,
        "planes_validacion": 4096,
        "planes_prueba": 8192,
        "pasos": pasos,
        "paso_elegido": elegido,
        "historial_validacion": historial,
        "entropia_prueba": medir(test),
        "entropia_uniforme": float(test[2].sum(-1).float().log().mean().item()),
    }
    np.savez_compressed(
        args.salida / "plan_mision.npz",
        sector=estado["sector.weight"].numpy(),
        pos=estado["pos"].numpy(),
        token=estado["token"].numpy(),
        w=estado["salida.weight"].numpy(),
        b=estado["salida.bias"].numpy(),
    )
    (args.salida / "ajuste_mision.json").write_text(
        json.dumps(informe, indent=2), "utf8"
    )
    print(informe, flush=True)


if __name__ == "__main__":
    main()

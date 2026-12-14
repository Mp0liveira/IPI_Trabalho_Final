"""Avalia o SLP em uma base com referência (O-HAZE) usando PSNR e SSIM.

Uso:
    python3 avaliar.py caminho/do/O-HAZE
    python3 avaliar.py caminho/do/O-HAZE --gamma 0.8 --salvar resultados_ohaze

A pasta indicada deve conter, em qualquer nível, uma subpasta "hazy" e uma
subpasta "GT". Os pares são reconhecidos pelo nome, por exemplo
01_outdoor_hazy.jpg e 01_outdoor_GT.jpg.

Base utilizada: O-HAZE (NTIRE 2018), 45 pares de imagens ao ar livre.
Download: https://data.vision.ee.ethz.ch/cvl/ntire18/o-haze/O-HAZE.zip
Referência: C. O. Ancuti, C. Ancuti, R. Timofte e C. De Vleeschouwer,
"O-HAZE: a dehazing benchmark with real hazy and haze-free outdoor images",
CVPR Workshops, 2018.
"""

import argparse
import csv
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from slp import EXTENSOES, remover_nevoa, salvar_imagem


def psnr(referencia, imagem):
    """Pico da relação sinal-ruído, em dB, para imagens em [0, 1]."""
    mse = np.mean((referencia - imagem) ** 2)
    return np.inf if mse == 0 else -10 * np.log10(mse)


def ssim_canal(x, y):
    """SSIM de Wang et al. (2004): janela gaussiana 11x11 com sigma 1,5."""
    c1, c2 = 0.01 ** 2, 0.03 ** 2

    def media(m):
        return gaussian_filter(m, sigma=1.5, truncate=3.5)

    mx, my = media(x), media(y)
    vx = media(x * x) - mx ** 2
    vy = media(y * y) - my ** 2
    cov = media(x * y) - mx * my
    mapa = ((2 * mx * my + c1) * (2 * cov + c2)
            / ((mx ** 2 + my ** 2 + c1) * (vx + vy + c2)))
    return mapa[5:-5, 5:-5].mean()       # descarta janelas que saem da imagem


def ssim(referencia, imagem, modo="rgb"):
    """SSIM médio dos três canais ou SSIM da luminância."""
    if modo == "cinza":
        pesos = np.array([0.2989, 0.5870, 0.1140])
        return ssim_canal(referencia @ pesos, imagem @ pesos)
    return np.mean([ssim_canal(referencia[..., c], imagem[..., c])
                    for c in range(3)])


def carregar(caminho, lado_maximo):
    """Lê a imagem e, se preciso, reduz o maior lado para `lado_maximo`."""
    img = Image.open(caminho).convert("RGB")
    if lado_maximo and max(img.size) > lado_maximo:
        escala = lado_maximo / max(img.size)
        novo = (round(img.width * escala), round(img.height * escala))
        img = img.resize(novo, Image.BICUBIC)
    return np.asarray(img, dtype=float) / 255


def achar_pasta(raiz, nome):
    achadas = [p for p in [raiz, *raiz.rglob("*")]
               if p.is_dir() and p.name.lower() == nome]
    if len(achadas) != 1:
        raise SystemExit(f'esperava uma pasta "{nome}" dentro de {raiz}, '
                         f"encontrei {len(achadas)}: {[str(p) for p in achadas]}")
    return achadas[0]


def indexar(pasta):
    """Associa cada imagem ao nome sem o sufixo _hazy ou _GT."""
    indice = {}
    for arquivo in sorted(pasta.iterdir()):
        if arquivo.suffix.lower() in EXTENSOES and not arquivo.name.startswith("."):
            chave = re.sub(r"_(hazy|gt)$", "", arquivo.stem, flags=re.IGNORECASE)
            indice[chave.lower()] = arquivo
    return indice


def listar_pares(raiz):
    nevoa = indexar(achar_pasta(raiz, "hazy"))
    limpa = indexar(achar_pasta(raiz, "gt"))
    sem_par = sorted(nevoa.keys() ^ limpa.keys())
    if sem_par:
        print(f"aviso: imagens sem par, ignoradas: {', '.join(sem_par)}")
    pares = [(k, nevoa[k], limpa[k]) for k in sorted(nevoa.keys() & limpa.keys())]
    if not pares:
        raise SystemExit("nenhum par de imagens encontrado")
    return pares


def main():
    parser = argparse.ArgumentParser(description="PSNR e SSIM do SLP.")
    parser.add_argument("base", type=Path, help='pasta com "hazy" e "GT"')
    parser.add_argument("--lado-maximo", type=int, default=800,
                        help="maior lado após redimensionar (0 mantém o original)")
    parser.add_argument("--gamma", type=float, default=1.0)
    parser.add_argument("--ssim", choices=["rgb", "cinza"], default="rgb")
    parser.add_argument("--csv", type=Path, default=Path("metricas.csv"))
    parser.add_argument("--salvar", type=Path, help="pasta para as imagens restauradas")
    args = parser.parse_args()

    pares = listar_pares(args.base)
    if args.salvar:
        args.salvar.mkdir(parents=True, exist_ok=True)

    colunas = ["imagem", "psnr_entrada", "ssim_entrada",
               "psnr_slp", "ssim_slp", "tempo_s"]
    linhas = []
    for numero, (nome, caminho_nevoa, caminho_gt) in enumerate(pares, 1):
        entrada = carregar(caminho_nevoa, args.lado_maximo)
        referencia = carregar(caminho_gt, args.lado_maximo)
        if entrada.shape != referencia.shape:
            raise SystemExit(f"{nome}: tamanhos diferentes "
                             f"{entrada.shape} e {referencia.shape}")

        inicio = time.perf_counter()
        saida, _ = remover_nevoa(entrada)
        tempo = time.perf_counter() - inicio
        # Quantiza em 8 bits, como em uma imagem salva.
        saida = np.round(saida ** args.gamma * 255) / 255
        if args.salvar:
            salvar_imagem(args.salvar / f"{nome}_slp.png", saida)

        linhas.append([nome,
                       psnr(referencia, entrada), ssim(referencia, entrada, args.ssim),
                       psnr(referencia, saida), ssim(referencia, saida, args.ssim),
                       tempo])
        print(f"[{numero:2d}/{len(pares)}] {nome}: "
              f"PSNR {linhas[-1][3]:.2f} dB, SSIM {linhas[-1][4]:.4f}")

    medias = np.mean([linha[1:] for linha in linhas], axis=0)
    with open(args.csv, "w", newline="") as f:
        escritor = csv.writer(f)
        escritor.writerow(colunas)
        for linha in [*linhas, ["media", *medias]]:
            escritor.writerow([linha[0], *(f"{v:.4f}" for v in linha[1:])])

    print(f"\nMédia de {len(linhas)} imagens")
    print(f"  com névoa: PSNR {medias[0]:.2f} dB, SSIM {medias[1]:.4f}")
    print(f"  SLP:       PSNR {medias[2]:.2f} dB, SSIM {medias[3]:.4f}")
    print(f"  tempo médio por imagem: {medias[4]:.2f} s")
    print(f"Tabela salva em {args.csv}")


if __name__ == "__main__":
    main()

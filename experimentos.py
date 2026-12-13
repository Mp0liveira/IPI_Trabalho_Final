"""Gera os experimentos complementares e as figuras do relatório.

Uso:
    python3 experimentos.py dados/O-HAZE [--exemplos pasta_com_fotos_reais]
"""

import argparse
import csv
import time
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import slp
from avaliar import carregar, listar_pares, psnr, ssim

AZUL, CINZA, LARANJA = "#2a78d6", "#a8a7a1", "#eb6834"


def variante(img, nome, p):
    """SLP com um componente removido ou alterado."""
    a = slp.luz_atmosferica(img, p)
    s, v = slp.saturacao_e_brilho_inverso(img / a)
    if nome == "uma_grade":
        t = slp.transmissao_por_grade(s, v, 0, p)
        ok = t > 0
    else:
        q = slp.Parametros(proporcao=0.0) if nome == "sem_selecao" else p
        t, ok = slp.transmissao_slp(s, v, q)
    if nome == "so_contorno":
        ok = np.zeros_like(ok)
    tf = np.where(ok, t, slp.transmissao_contorno(img, a, p))
    if nome == "so_contorno":
        tmin = 0.1
    elif nome == "tmin_fixo":
        tmin = 0.1
    else:
        tmin = slp.limite_inferior(t[ok], p)
    tr = np.clip(tf, tmin, 1)
    if nome != "sem_guiado":
        tr = np.maximum(slp.filtro_guiado(img.min(axis=2), tr, p.raio_guiado,
                                          p.eps_guiado), 1e-6)
    saida = np.clip((img - a) / tr[..., None] + a, 0, 1)
    if nome == "gama":
        saida = saida ** 0.8
    return np.round(saida * 255) / 255


def ablacao(pares, destino):
    nomes = ["completo", "so_contorno", "sem_selecao", "uma_grade",
             "tmin_fixo", "sem_guiado", "gama"]
    valores = {n: [] for n in nomes}
    for _, h, g in pares:
        img, ref = carregar(h, 800), carregar(g, 800)
        for n in nomes:
            o = variante(img, n, slp.Parametros())
            valores[n].append((psnr(ref, o), ssim(ref, o)))
    with open(destino, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["variante", "psnr", "ssim"])
        for n in nomes:
            m = np.mean(valores[n], axis=0)
            w.writerow([n, f"{m[0]:.2f}", f"{m[1]:.4f}"])
            print(f"{n:12s} PSNR {m[0]:.2f}  SSIM {m[1]:.4f}")


def grade(linhas, titulos, destino, rotulos=None, largura=7.16):
    """Monta uma grade de imagens com um título por coluna."""
    nl, nc = len(linhas), len(linhas[0])
    h, w = linhas[0][0].shape[:2]
    razoes = [l[0].shape[0] / l[0].shape[1] for l in linhas]
    fig, eixos = plt.subplots(nl, nc, squeeze=False,
                              figsize=(largura, largura / nc * sum(razoes) + 0.25),
                              gridspec_kw={"height_ratios": razoes})
    for i, linha in enumerate(linhas):
        for j, img in enumerate(linha):
            ax = eixos[i][j]
            ax.imshow(img, cmap="gray", vmin=0, vmax=1)
            ax.set_xticks([])
            ax.set_yticks([])
            for borda in ax.spines.values():
                borda.set_visible(False)
            if i == 0:
                ax.set_title(titulos[j], fontsize=8)
        if rotulos:
            eixos[i][0].set_ylabel(rotulos[i], fontsize=7)
    fig.tight_layout(pad=0.2, w_pad=0.3, h_pad=0.3)
    fig.savefig(destino, dpi=250)
    plt.close(fig)


def figura_etapas(par, destino):
    _, h, g = par
    img = carregar(h, 800)
    saida, d = slp.remover_nevoa(img)
    fig, eixos = plt.subplots(2, 3, figsize=(7.16, 3.9))
    itens = [(img, "(a) Entrada com névoa"), (d["t_sl"], "(b) $t_{sl}$ (preto: sem reta válida)"),
             (d["t_b"], r"(c) Restrição de contorno $\hat{t}_b$"),
             (d["t_final"], r"(d) Transmissão refinada $\hat{t}_r$"),
             (saida, "(e) Resultado do SLP"), (carregar(g, 800), "(f) Referência")]
    for ax, (m, titulo) in zip(eixos.flat, itens):
        ax.imshow(np.clip(m, 0, 1), cmap="gray", vmin=0, vmax=1)
        ax.set_title(titulo, fontsize=8)
        ax.axis("off")
    fig.tight_layout(pad=0.2, w_pad=0.3, h_pad=0.6)
    fig.savefig(destino, dpi=250)
    plt.close(fig)


def figura_reta(par, destino):
    """Reta de saturação de um bloco com muitos pixels rejeitados."""
    p = slp.Parametros()
    img = carregar(par[1], 800)
    a = slp.luz_atmosferica(img, p)
    s, v = slp.saturacao_e_brilho_inverso(img / a)
    melhor = None
    for i in range(0, s.shape[0] - 15, 15):
        for j in range(0, s.shape[1] - 15, 15):
            x, y = v[i:i + 15, j:j + 15].ravel(), s[i:i + 15, j:j + 15].ravel()
            with np.errstate(divide="ignore", invalid="ignore"):
                m = (y[:, None] - y[None, :]) / (x[:, None] - x[None, :])
            sel = ((m > -1) & (m < 0)).sum(1) >= p.proporcao * x.size
            t = slp.transmissao_do_bloco(s[i:i + 15, j:j + 15], v[i:i + 15, j:j + 15], p)
            if not (0.2 < t < 0.9 and 130 <= sel.sum() <= 190):
                continue
            nota = np.ptp(x[sel]) * abs(np.corrcoef(x[sel], y[sel])[0, 1]) ** 4
            if melhor is None or nota > melhor[0]:
                melhor = (nota, x, y, sel, t)
    _, x, y, sel, t = melhor
    k, b = np.polyfit(x[sel], y[sel], 1)
    fig, ax = plt.subplots(figsize=(3.4, 2.4))
    ax.scatter(x[~sel], y[~sel], s=9, c=CINZA, marker="x", linewidths=0.8,
               label="rejeitados")
    ax.scatter(x[sel], y[sel], s=9, c=AZUL, label="selecionados")
    xs = np.array([x.min(), x.max()])
    ax.plot(xs, k * xs + b, color=LARANJA, lw=1.8, label="reta de saturação")
    ax.set_xlabel(r"$V_{I_N}^{-1}$", fontsize=8)
    ax.set_ylabel(r"$S_{I_N}$", fontsize=8)
    ax.set_title(f"$k={k:.3f}$, $b={b:.3f}$, $t={1 + k / b:.3f}$", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(color="#e8e7e3", lw=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout(pad=0.3)
    fig.savefig(destino, dpi=300)
    plt.close(fig)


def figura_psnr(metricas, destino):
    with open(metricas) as f:
        linhas = [l for l in csv.DictReader(f) if l["imagem"] != "media"]
    linhas.sort(key=lambda l: float(l["psnr_slp"]) - float(l["psnr_entrada"]))
    antes = np.array([float(l["psnr_entrada"]) for l in linhas])
    depois = np.array([float(l["psnr_slp"]) for l in linhas])
    x = np.arange(len(linhas))
    fig, ax = plt.subplots(figsize=(3.4, 2.4))
    ax.vlines(x, antes, depois, color="#cfcec8", lw=1)
    ax.scatter(x, antes, s=10, c=CINZA, marker="x", linewidths=0.9, label="com névoa")
    ax.scatter(x, depois, s=10, c=AZUL, label="SLP")
    ax.set_xlabel("imagens ordenadas pelo ganho", fontsize=8)
    ax.set_ylabel("PSNR (dB)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(axis="y", color="#e8e7e3", lw=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(fontsize=7, frameon=False, ncol=2, loc="lower center",
              bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(pad=0.3)
    fig.savefig(destino, dpi=300)
    plt.close(fig)
    ganho = depois - antes
    print(f"ganho: {np.sum(ganho > 0)}/{len(ganho)} imagens melhoraram; "
          f"min {ganho.min():.2f} ({linhas[0]['imagem']}), "
          f"max {ganho.max():.2f} ({linhas[-1]['imagem']})")
    return [linhas[-1]["imagem"], linhas[len(linhas) // 2]["imagem"], linhas[0]["imagem"]]


def figura_comparacao(pares, escolhidas, destino):
    por_nome = {n: (h, g) for n, h, g in pares}
    linhas, rotulos = [], []
    for nome in escolhidas:
        img, ref = carregar(por_nome[nome][0], 800), carregar(por_nome[nome][1], 800)
        saida, _ = slp.remover_nevoa(img)
        # Recorte central em proporção 3:2 para alinhar as linhas.
        def cortar(m):
            h, w = m.shape[:2]
            alvo = min(h, int(w * 2 / 3))
            i = (h - alvo) // 2
            return m[i:i + alvo]
        linhas.append([cortar(img), cortar(saida), cortar(ref)])
        rotulos.append(f"{nome[:2]}: {psnr(ref, img):.1f}" + r"$\to$" + f"{psnr(ref, saida):.1f} dB")
    grade(linhas, ["Com névoa", "SLP", "Referência"], destino, rotulos)


def figura_reais(pasta, nomes, destino):
    linhas = []
    for nome in nomes:
        arquivo = next(pasta.glob(nome + ".*"))
        img = carregar(arquivo, 800)
        saida, d = slp.remover_nevoa(img)
        # Mesmo formato em todas as linhas.
        def cortar(m):
            im = Image.fromarray(np.round(np.clip(m, 0, 1) * 255).astype(np.uint8))
            alvo = min(im.height, int(im.width * 0.66))
            topo = (im.height - alvo) // 2
            return np.asarray(im.crop((0, topo, im.width, topo + alvo))) / 255
        linhas.append([cortar(img), cortar(d["t_final"]), cortar(saida ** 0.8)])
    grade(linhas, ["Entrada", r"Transmissão $\hat{t}_r$", r"SLP ($\gamma=0{,}8$)"], destino)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("--exemplos", type=Path)
    args = parser.parse_args()
    figs = Path("relatorio/figs")
    figs.mkdir(parents=True, exist_ok=True)
    pares = listar_pares(args.base)

    escolhidas = figura_psnr("metricas.csv", figs / "psnr.png")
    figura_comparacao(pares, escolhidas, figs / "comparacao.png")
    central = next(p for p in pares if p[0] == escolhidas[0])
    figura_etapas(central, figs / "etapas.png")
    figura_reta(central, figs / "reta.png")
    if args.exemplos:
        figura_reais(args.exemplos, ["cabin-fog", "ny17_input", "snow_input"],
                     figs / "reais.png")
    ablacao(pares, "ablacao.csv")

    # Tempo para a resolução usada na Tabela VI do artigo (400 x 600).
    img = np.asarray(Image.open(pares[0][1]).convert("RGB").resize((600, 400)),
                     dtype=float) / 255
    tempos = []
    for _ in range(5):
        t0 = time.perf_counter()
        slp.remover_nevoa(img)
        tempos.append(time.perf_counter() - t0)
    print(f"tempo 400x600: {np.median(tempos):.2f} s")


if __name__ == "__main__":
    main()

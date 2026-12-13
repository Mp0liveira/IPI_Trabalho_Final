"""Remoção de névoa em uma única imagem com o Saturation Line Prior (SLP).

Referência: P. Ling, H. Chen, X. Tan, Y. Jin e E. Chen, "Single Image Dehazing
Using Saturation Line Prior", IEEE TIP, vol. 32, p. 3238-3253, 2023.

Implementação em Python (NumPy/SciPy) baseada no artigo. Os parâmetros e os
detalhes que o texto não especifica seguem o código MATLAB dos autores:
https://github.com/LPengYang/Saturation-Line-Prior

Uso:
    python3 slp.py foto.png
    python3 slp.py pasta_de_imagens -o resultados --gamma 0.8 --intermediarios
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import maximum_filter, minimum_filter, uniform_filter

EPS = np.finfo(float).eps
EXTENSOES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


@dataclass
class Parametros:
    bloco: int = 15                  # lado do bloco local (r)
    min_pixels: int = 10             # a reta precisa de MAIS pixels que isso
    min_comprimento: float = 0.1     # a reta precisa ser MAIS longa que isso
    proporcao: float = 0.5           # limiar p da seleção de pixels, Eq. (24)
    b0: float = 20 / 255             # limite inferior da restrição de contorno
    b1: float = 300 / 255            # limite superior da restrição de contorno
    percentil: float = 5.0           # epsilon usado no cálculo de t_min
    raio_guiado: int = 30            # 2 * bloco
    eps_guiado: float = 0.01
    janela_luz: int = 55             # janela do canal escuro para estimar A
    fracao_luz: float = 0.001        # fração mais clara do canal escuro


def luz_atmosferica(img, p):
    """Mediana de cada canal nos pixels mais claros do canal escuro."""
    escuro = minimum_filter(img.min(axis=2), size=p.janela_luz, mode="nearest")
    posicao = max(int(escuro.size * p.fracao_luz), 1)
    limiar = np.sort(escuro, axis=None)[-posicao]
    return np.median(img[escuro >= limiar], axis=0)


def saturacao_e_brilho_inverso(normalizada):
    """Componentes S e 1/V (HSV) da imagem normalizada por A."""
    v = normalizada.max(axis=2)
    delta = v - normalizada.min(axis=2)
    s = np.divide(delta, v, out=np.zeros_like(v), where=v > 0)
    return s, 1.0 / (v + EPS)


def transmissao_do_bloco(s, v_inv, p):
    """Ajusta a reta de saturação S = k / V + b em um bloco.

    Retorna a transmissão 1 + k/b, ou 0 se a reta for rejeitada.
    """
    x = v_inv.ravel()
    y = s.ravel()
    n = x.size

    # Seleção de pixels, Eqs. (23)-(24): inclinação entre todos os pares.
    # O par de um pixel com ele mesmo gera 0/0 (NaN), que não é contado.
    with np.errstate(divide="ignore", invalid="ignore"):
        inclinacoes = (y[:, None] - y[None, :]) / (x[:, None] - x[None, :])
    validas = (inclinacoes > -1) & (inclinacoes < 0)
    selecionados = validas.sum(axis=1) >= p.proporcao * n

    if selecionados.sum() <= p.min_pixels:
        return 0.0
    x = x[selecionados]
    y = y[selecionados]

    # Mínimos quadrados, Eqs. (25)-(26).
    dx = x - x.mean()
    variancia = np.dot(dx, dx)
    if variancia == 0:
        return 0.0
    k = np.dot(dx, y - y.mean()) / variancia
    b = y.mean() - k * x.mean()

    # Critérios de aceitação: inclinação e comprimento, Eqs. (28) e (30).
    comprimento = np.sqrt(1 + k * k) * (x.max() - x.min())
    if not (-1 < k < 0 and comprimento > p.min_comprimento) or b == 0:
        return 0.0

    t = 1 + k / b                    # Eq. (27)
    return t if t > 0 else 0.0


def transmissao_por_grade(s, v_inv, deslocamento, p):
    """Aplica o ajuste em uma grade de blocos que começa em `deslocamento`.

    Os blocos incompletos nas bordas direita e inferior também são usados.
    Pixels sem reta válida ficam com zero.
    """
    altura, largura = s.shape
    t = np.zeros((altura, largura))
    for i in range(deslocamento, altura, p.bloco):
        for j in range(deslocamento, largura, p.bloco):
            janela = (slice(i, i + p.bloco), slice(j, j + p.bloco))
            t[janela] = transmissao_do_bloco(s[janela], v_inv[janela], p)
    return t


def transmissao_slp(s, v_inv, p):
    """Média das duas grades, considerando só as que tiveram sucesso.

    Retorna a transmissão e a máscara dos pixels com ao menos uma reta válida.
    """
    grades = np.stack([
        transmissao_por_grade(s, v_inv, 0, p),
        transmissao_por_grade(s, v_inv, p.bloco // 2 - 1, p),
    ])
    quantidade = (grades > 0).sum(axis=0)
    sucesso = quantidade > 0
    t = np.divide(grades.sum(axis=0), quantidade,
                  out=np.zeros(s.shape), where=sucesso)
    return t, sucesso


def transmissao_contorno(img, a, p):
    """Restrição de contorno, Eqs. (31)-(32)."""
    t = np.maximum((img - a) / (p.b1 - a + EPS), (img - a) / (p.b0 - a + EPS))
    return maximum_filter(t.max(axis=2), size=p.bloco, mode="nearest")


def limite_inferior(t_sl, p):
    """t_min: média dos valores de t_sl abaixo do percentil escolhido."""
    if t_sl.size == 0:
        return 0.1                   # nenhuma reta válida: valor usual do DCP
    # O método "hazen" equivale à função prctile do MATLAB.
    corte = np.percentile(t_sl, p.percentil, method="hazen")
    baixos = t_sl[t_sl < corte]
    return baixos.mean() if baixos.size else corte


def filtro_guiado(guia, entrada, raio, eps):
    """Filtro guiado de He et al.; nas bordas a janela é truncada."""
    lado = 2 * raio + 1

    def soma(m):
        return uniform_filter(m, size=lado, mode="constant")

    peso = soma(np.ones_like(guia))

    def media(m):
        return soma(m) / peso

    media_i = media(guia)
    media_p = media(entrada)
    covariancia = media(guia * entrada) - media_i * media_p
    variancia = media(guia * guia) - media_i ** 2
    a = covariancia / (variancia + eps)
    b = media_p - a * media_i
    return media(a) * guia + media(b)


def remover_nevoa(img, p=None):
    """Remove a névoa de uma imagem RGB em ponto flutuante no intervalo [0, 1].

    Retorna a imagem restaurada e um dicionário com os resultados parciais.
    """
    p = p or Parametros()

    a = luz_atmosferica(img, p)
    s, v_inv = saturacao_e_brilho_inverso(img / np.maximum(a, EPS))

    t_sl, sucesso = transmissao_slp(s, v_inv, p)
    t_b = transmissao_contorno(img, a, p)
    t_f = np.where(sucesso, t_sl, t_b)                      # Eq. (33)

    t_min = limite_inferior(t_sl[sucesso], p)
    t_r = np.minimum(np.maximum(t_f, t_min), 1.0)           # Eq. (34)

    t_final = filtro_guiado(img.min(axis=2), t_r,
                            p.raio_guiado, p.eps_guiado)    # Eq. (35)
    t_final = np.maximum(t_final, 1e-6)                     # evita divisão por 0

    restaurada = (img - a) / t_final[..., None] + a         # Eq. (36)
    parciais = {
        "A": a,
        "t_min": t_min,
        "t_sl": np.where(sucesso, t_sl, 0.0),
        "t_b": t_b,
        "t_final": t_final,
        "sucesso": sucesso,
    }
    return np.clip(restaurada, 0, 1), parciais


def ler_imagem(caminho):
    return np.asarray(Image.open(caminho).convert("RGB"), dtype=float) / 255


def salvar_imagem(caminho, img):
    Image.fromarray(np.round(np.clip(img, 0, 1) * 255).astype(np.uint8)).save(caminho)


def main():
    parser = argparse.ArgumentParser(description="Dehazing com Saturation Line Prior.")
    parser.add_argument("entrada", type=Path, help="imagem ou pasta de imagens")
    parser.add_argument("-o", "--saida", type=Path, default=Path("resultados"))
    parser.add_argument("--gamma", type=float, default=1.0,
                        help="correção gama na saída (o artigo usa 0.8 na Fig. 10)")
    parser.add_argument("--intermediarios", action="store_true",
                        help="salva também os mapas de transmissão")
    args = parser.parse_args()

    if args.entrada.is_dir():
        arquivos = sorted(f for f in args.entrada.iterdir()
                          if f.suffix.lower() in EXTENSOES)
    else:
        arquivos = [args.entrada]
    if not arquivos:
        parser.error(f"nenhuma imagem encontrada em {args.entrada}")

    args.saida.mkdir(parents=True, exist_ok=True)
    for arquivo in arquivos:
        restaurada, parciais = remover_nevoa(ler_imagem(arquivo))
        salvar_imagem(args.saida / f"{arquivo.stem}_slp.png", restaurada ** args.gamma)
        if args.intermediarios:
            for nome in ("t_sl", "t_b", "t_final"):
                salvar_imagem(args.saida / f"{arquivo.stem}_{nome}.png", parciais[nome])
        print(f"{arquivo.name}: A = {np.round(parciais['A'], 3)}, "
              f"t_min = {parciais['t_min']:.3f}, "
              f"retas válidas em {parciais['sucesso'].mean():.1%} dos pixels")


if __name__ == "__main__":
    main()

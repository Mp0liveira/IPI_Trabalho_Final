"""Gera slides.html e roteiro.html a partir de um único conteúdo.

Uso (a partir da pasta TrabalhoFinal):
    python3 apresentacao/gerar.py
"""

import base64
import csv
import io
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
FIGS = RAIZ / "relatorio" / "figs"
SAIDA = Path(__file__).resolve().parent


def imagem(nome, largura=None, jpeg=False):
    """Devolve a imagem como data URI, redimensionada se necessário."""
    img = Image.open(FIGS / nome).convert("RGB")
    if largura and img.width > largura:
        img = img.resize((largura, round(img.height * largura / img.width)),
                         Image.LANCZOS)
    buf = io.BytesIO()
    if jpeg:
        img.save(buf, "JPEG", quality=88, optimize=True)
        tipo = "jpeg"
    else:
        img.save(buf, "PNG", optimize=True)
        tipo = "png"
    return f"data:image/{tipo};base64," + base64.b64encode(buf.getvalue()).decode()


def ablacao():
    with open(RAIZ / "ablacao.csv") as f:
        linhas = {l["variante"]: (float(l["psnr"]), float(l["ssim"]))
                  for l in csv.DictReader(f)}
    return linhas


def metricas_medias():
    with open(RAIZ / "metricas.csv") as f:
        linhas = list(csv.DictReader(f))
    m = next(l for l in linhas if l["imagem"] == "media")
    return {k: float(v) for k, v in m.items() if k != "imagem"}


IMG = {
    "reta": imagem("reta.png"),
    "psnr": imagem("psnr.png"),
    "etapas": imagem("etapas.png", 1700, jpeg=True),
    "comparacao": imagem("comparacao.png", 1700, jpeg=True),
    "reais": imagem("reais.png", 1700, jpeg=True),
}

AB = ablacao()
M = metricas_medias()
assert abs(M["psnr_slp"] - 16.81) < 0.01 and abs(M["ssim_slp"] - 0.7415) < 0.001

NOMES_ABLACAO = [
    ("completo", "Método completo"),
    ("sem_guiado", "Sem filtro guiado"),
    ("tmin_fixo", "t<sub>min</sub> fixo em 0,1"),
    ("uma_grade", "Apenas uma grade de blocos"),
    ("so_contorno", "Só restrição de contorno (sem retas)"),
    ("sem_selecao", "Sem seleção de pixels"),
    ("gama", "Método completo + gama 0,8"),
]


def linhas_ablacao():
    base = AB["completo"][0]
    saida = []
    for chave, nome in NOMES_ABLACAO:
        psnr, ssim = AB[chave]
        delta = psnr - base
        if chave == "completo":
            d, cls = "—", "base"
        else:
            d = f"{delta:+.2f}".replace(".", ",").replace("-", "−")
            cls = "ganho" if delta > 0.05 else "perda" if delta < -0.05 else ""
        saida.append(
            f'<tr class="{cls}"><td>{nome}</td>'
            f'<td>{str(f"{psnr:.2f}").replace(".", ",")}</td>'
            f'<td>{str(f"{ssim:.4f}").replace(".", ",")}</td><td>{d}</td></tr>')
    return "\n".join(saida)


# --------------------------------------------------------------------------
# Conteúdo: cada slide tem título, corpo (HTML), tempo (min) e fala (roteiro).
# --------------------------------------------------------------------------
SLIDES = [
    {
        "classe": "capa",
        "titulo": "Remoção de névoa em uma única imagem",
        "corpo": f"""
          <p class="sub">com o <em>Saturation Line Prior</em> (SLP)</p>
          <p class="meta">Implementação em Python e avaliação no O-HAZE</p>
          <p class="autor">Marcos Paulo de Oliveira · 221020889<br>
          Andre de Oliveira Melo · 222008252<br>
          Processamento Digital de Imagens · Universidade de Brasília<br>
          Dezembro de 2026</p>""",
        "tempo": 0.5,
        "fala": """Olá. Meu trabalho foi implementar e avaliar um método de
        remoção de névoa em uma única imagem, o Saturation Line Prior, proposto
        por Ling e colegas em 2023. Eu implementei o método em Python e testei
        na base O-HAZE.""",
    },
    {
        "titulo": "O problema: a névoa esconde a cena",
        "corpo": """
          <div class="duas">
            <div>
              <ul>
                <li>Partículas no ar <b>espalham</b> a luz da cena e a misturam
                    com a luz ambiente.</li>
                <li>Resultado: menos contraste e cores desbotadas.</li>
                <li>Só temos <i>I</i>; precisamos recuperar <i>J</i> →
                    problema <b>mal posto</b>.</li>
                <li>Solução clássica: assumir um <b>prior</b> sobre as imagens
                    naturais (ex.: canal escuro).</li>
              </ul>
            </div>
            <div class="caixa">
              <div class="eq"><i>I</i>(x) = <i>J</i>(x)·<i>t</i>(x) + <i>A</i>·(1 − <i>t</i>(x))</div>
              <dl>
                <dt><i>I</i></dt><dd>imagem observada, com névoa</dd>
                <dt><i>J</i></dt><dd>cena sem névoa (o que queremos)</dd>
                <dt><i>t</i></dt><dd>transmissão, entre 0 e 1</dd>
                <dt><i>A</i></dt><dd>luz atmosférica (constante)</dd>
              </dl>
            </div>
          </div>""",
        "tempo": 1.0,
        "fala": """A névoa acontece porque partículas no ar espalham a luz que vem
        dos objetos e misturam com a luz ambiente. O efeito é perda de contraste
        e de cor. O modelo padrão é esta equação: a imagem observada I é a cena J
        multiplicada pela transmissão t, mais a luz atmosférica A vezes um menos t.
        O problema é que eu só conheço I. Preciso estimar t e A para chegar em J,
        e isso é mal posto, então os métodos assumem alguma propriedade das
        imagens naturais, chamada de prior. O mais conhecido é o canal escuro.""",
    },
    {
        "titulo": "A ideia do SLP: uma reta que entrega a transmissão",
        "corpo": f"""
          <div class="duas">
            <div>
              <p>Normalizando <i>I</i> pela luz atmosférica e passando para HSV
              (saturação <i>S</i>, brilho <i>V</i>), pixels de um bloco com a
              mesma refletância caem sobre uma <b>reta</b>:</p>
              <div class="eq">S = k · V<sup>−1</sup> + b</div>
              <div class="eq pequena">k = S<sub>J</sub>(t − 1) &nbsp;&nbsp; b = S<sub>J</sub></div>
              <div class="eq destaque">t = 1 + k / b</div>
              <p class="nota">S<sub>J</sub> é a saturação da cena sem névoa.</p>
            </div>
            <div class="fig"><img src="{IMG['reta']}" alt="Reta de saturação">
            <p class="legenda">Um bloco 15×15 da imagem 06 do O-HAZE</p></div>
          </div>""",
        "tempo": 1.25,
        "fala": """A ideia do artigo é esta. Eu normalizo a imagem pela luz
        atmosférica e olho para a saturação S e para o inverso do brilho V.
        Dentro de um bloco pequeno, onde a transmissão é aproximadamente constante
        e as superfícies têm a mesma refletância, os pontos formam uma reta:
        S igual a k vezes um sobre V mais b. O intercepto b é a saturação da cena
        sem névoa, e a inclinação k é b vezes t menos um. Então, ajustando a reta,
        a transmissão sai direto: t igual a um mais k sobre b. No gráfico, cada
        ponto é um pixel de um bloco real; os azuis foram selecionados para o
        ajuste e os cinzas foram rejeitados.""",
    },
    {
        "titulo": "O método em seis etapas",
        "corpo": """
          <ol class="fluxo">
            <li><b>Luz atmosférica <i>A</i></b><span>canal escuro 55×55, 0,1% mais claros, mediana</span></li>
            <li><b>Normalizar e converter</b><span><i>I</i>/<i>A</i> → saturação e 1/brilho</span></li>
            <li><b>Retas por bloco</b><span>blocos 15×15, duas grades → <i>t<sub>sl</sub></i></span></li>
            <li><b>Restrição de contorno</b><span>onde não há reta válida → <i>t<sub>b</sub></i></span></li>
            <li><b>Fusão e limite</b><span>[<i>t<sub>min</sub></i>, 1]</span></li>
            <li><b>Filtro guiado e recuperação</b><span><i>J</i> = (<i>I</i> − <i>A</i>)/<i>t</i> + <i>A</i></span></li>
          </ol>""",
        "tempo": 1.0,
        "fala": """O método completo tem seis etapas. Primeiro, estimo a luz
        atmosférica com o canal escuro. Segundo, normalizo a imagem e calculo a
        saturação e o inverso do brilho. Terceiro, divido a imagem em blocos de
        quinze por quinze e ajusto uma reta em cada um, em duas grades deslocadas,
        o que dá a transmissão t_sl. Quarto, nas regiões onde não existe reta
        válida, como o céu, uso uma restrição de contorno. Quinto, junto as duas
        transmissões e imponho um limite inferior para não amplificar ruído.
        E sexto, suavizo a transmissão com um filtro guiado e inverto o modelo
        para recuperar a cena.""",
    },
    {
        "titulo": "Detalhe: como a reta é construída",
        "corpo": """
          <div class="duas">
            <div>
              <h3>Seleção de pixels</h3>
              <ul>
                <li>Nem todo pixel obedece à hipótese (cor e profundidade
                    variam no bloco).</li>
                <li>Como −1 &lt; k &lt; 0, um pixel é <b>selecionado</b> se a
                    inclinação com pelo menos <b>50%</b> dos demais pixels do
                    bloco estiver em (−1, 0).</li>
                <li>Reta por mínimos quadrados nos selecionados.</li>
              </ul>
            </div>
            <div>
              <h3>Aceitação da reta</h3>
              <ul>
                <li>mais de <b>10</b> pixels selecionados</li>
                <li>−1 &lt; <i>k</i> &lt; 0</li>
                <li>comprimento <i>L</i> &gt; <b>0,1</b></li>
              </ul>
              <h3>Refinamento</h3>
              <ul>
                <li><i>t<sub>min</sub></i>: média abaixo do percentil 5</li>
                <li>Filtro guiado: raio 30, ε = 0,01</li>
              </ul>
            </div>
          </div>
          <p class="rodape-fonte">Parâmetros do artigo; detalhes não especificados no texto
          foram tomados do código MATLAB dos autores.</p>""",
        "tempo": 1.25,
        "fala": """Aqui está o detalhe mais importante. Nem todos os pixels de um
        bloco seguem a hipótese, porque a cor ou a profundidade podem variar.
        Então, para cada pixel, eu olho a inclinação do segmento que ele forma com
        todos os outros. Como a inclinação verdadeira da reta fica entre menos um
        e zero, o pixel só é selecionado se pelo menos metade dessas inclinações
        estiver nesse intervalo. A reta é ajustada por mínimos quadrados nos
        selecionados e só é aceita se tiver mais de dez pixels, inclinação
        válida e comprimento maior que 0,1. Os parâmetros que o artigo não
        detalha, como o raio do filtro guiado, eu tirei do código MATLAB dos
        autores, e deixo isso claro no relatório.""",
    },
    {
        "classe": "figura",
        "titulo": "As etapas em uma imagem do O-HAZE",
        "corpo": f"""
          <div class="fig grande"><img src="{IMG['etapas']}" alt="Etapas do método"></div>
          <p class="legenda">(b) preto = sem reta válida, onde a restrição de contorno (c) assume ·
          (d) transmissão refinada pelo filtro guiado · (e) resultado · (f) referência</p>""",
        "tempo": 0.75,
        "fala": """Aqui estão as etapas em uma imagem do O-HAZE. Em (b), a
        transmissão estimada pelas retas; as áreas pretas são blocos sem reta
        válida. Em (c), a restrição de contorno, que preenche essas áreas. Em (d),
        a transmissão final depois do filtro guiado, bem mais suave. Em (e), o
        resultado, que podemos comparar com a referência em (f). A névoa mais
        densa, onde a transmissão é menor, foi a que mais saiu.""",
    },
    {
        "titulo": "Como avaliei",
        "corpo": """
          <div class="duas">
            <div>
              <h3>Implementação</h3>
              <ul>
                <li>Python com NumPy, SciPy e Pillow</li>
                <li>Parâmetros do artigo + código MATLAB dos autores</li>
                <li>Teste inicial: blocos sintéticos com <i>t</i> conhecido
                    (0,2 · 0,5 · 0,8) → os três recuperados</li>
              </ul>
            </div>
            <div>
              <h3>Avaliação</h3>
              <ul>
                <li>Base <b>O-HAZE</b>: 45 pares com e sem névoa
                    (névoa real, de máquina)</li>
                <li>Maior lado reduzido a 800 px, como no artigo</li>
                <li><b>PSNR</b> e <b>SSIM</b> contra a referência</li>
                <li>Ablação: remover um componente por vez</li>
                <li>Fotos reais sem referência (inspeção visual)</li>
              </ul>
            </div>
          </div>""",
        "tempo": 0.75,
        "fala": """Para avaliar, primeiro validei o ajuste da reta com blocos
        sintéticos de transmissão conhecida, e ele recuperou os valores certos.
        Depois usei a base O-HAZE, com quarenta e cinco pares de fotografias com
        névoa real e as referências sem névoa. Reduzi as imagens para no máximo
        oitocentos pixels, como no artigo, e calculei PSNR e SSIM. Também fiz uma
        ablação, retirando um componente de cada vez, e olhei fotos reais que não
        têm referência.""",
    },
    {
        "classe": "numeros",
        "titulo": "Resultado: o PSNR reproduz o artigo",
        "corpo": f"""
          <div class="grandes">
            <div class="num"><span>{str(f"{M['psnr_entrada']:.2f}").replace(".", ",")}</span><small>dB · com névoa</small></div>
            <div class="seta">→</div>
            <div class="num destaque"><span>{str(f"{M['psnr_slp']:.2f}").replace(".", ",")}</span><small>dB · SLP (este trabalho)</small></div>
            <div class="num cinza"><span>16,84</span><small>dB · SLP no artigo</small></div>
          </div>
          <div class="duas baixo">
            <table class="tab">
              <tr><th>Médias no O-HAZE</th><th>PSNR (dB)</th><th>SSIM</th></tr>
              <tr><td>Com névoa</td><td>{str(f"{M['psnr_entrada']:.2f}").replace(".", ",")}</td><td>{str(f"{M['ssim_entrada']:.4f}").replace(".", ",")}</td></tr>
              <tr class="base"><td>SLP (este trabalho)</td><td>{str(f"{M['psnr_slp']:.2f}").replace(".", ",")}</td><td>{str(f"{M['ssim_slp']:.4f}").replace(".", ",")}</td></tr>
              <tr><td>SLP (artigo)</td><td>16,84</td><td>0,5540</td></tr>
            </table>
            <div class="aviso">
              <b>Atenção ao SSIM.</b> Ele não é comparável ao do artigo: a própria
              imagem com névoa já dá 0,62, acima de todos os métodos da tabela
              original. Provavelmente o cálculo difere; não consegui confirmar.
              Por isso comparo só o <b>PSNR</b> com o artigo.
            </div>
          </div>""",
        "tempo": 1.0,
        "fala": """O resultado principal: o PSNR médio subiu de 13,81 para 16,81
        decibéis, ganho de 3 dB, e o artigo reporta 16,84, uma diferença de
        0,03 dB. Isso me dá confiança de que a implementação se comporta como a
        original. Já o SSIM eu preciso ressalvar: o meu deu 0,74 e o artigo
        reporta 0,55, mas a imagem com névoa, sem nenhum tratamento, já dá 0,62
        no meu cálculo, mais do que qualquer método da tabela do artigo. Então
        provavelmente a métrica foi calculada de outra forma. Testei os
        parâmetros da versão em Python dos autores e isso não explica, então não
        sei a causa e, por isso, comparo diretamente só o PSNR. O SSIM eu uso
        apenas para mostrar que melhorou em relação à entrada.""",
    },
    {
        "titulo": "Resultado por imagem: melhorou em 38 de 45",
        "corpo": f"""
          <div class="duas">
            <div class="fig"><img src="{IMG['psnr']}" alt="PSNR por imagem"></div>
            <div>
              <ul>
                <li>PSNR aumentou em <b>38 das 45</b> imagens.</li>
                <li>Maior ganho: imagem 06, <b>+9,65 dB</b>.</li>
                <li>Pior caso: imagem 04, <b>−8,08 dB</b>.</li>
                <li>Imagens ordenadas pelo ganho; cada traço liga o valor antes
                    (×) e depois (●).</li>
              </ul>
            </div>
          </div>""",
        "tempo": 0.75,
        "fala": """Olhando imagem por imagem, o PSNR melhorou em 38 das 45. O
        maior ganho foi na imagem 06, quase dez decibéis. O pior caso foi a
        imagem 04, que piorou oito decibéis. No gráfico, cada traço vertical liga
        o valor antes, o xis cinza, ao valor depois, o ponto azul.""",
    },
    {
        "classe": "figura",
        "titulo": "Exemplos: melhor caso, caso intermediário e pior caso",
        "corpo": f"""
          <div class="fig grande"><img src="{IMG['comparacao']}" alt="Comparação visual"></div>
          <p class="legenda">Rótulos: número da imagem e PSNR antes → depois</p>""",
        "tempo": 0.75,
        "fala": """Visualmente: na imagem 06, a névoa sai em boa parte e o
        contraste dos troncos se aproxima da referência, embora reste névoa onde
        ela é irregular. Na 24, as cores e os detalhes aparecem, mas o resultado
        fica mais escuro e azulado que a referência. A 04 é o pior caso: a
        entrada já tinha PSNR alto, 21,6 dB, e o método escureceu demais a pista,
        caindo para 13,5.""",
    },
    {
        "titulo": "Ablação: o que realmente importa?",
        "corpo": f"""
          <div class="duas">
            <table class="tab">
              <tr><th>Configuração</th><th>PSNR</th><th>SSIM</th><th>Δ PSNR</th></tr>
              {linhas_ablacao()}
            </table>
            <div>
              <ul>
                <li><b>Sem filtro guiado</b> → maior perda (−0,83 dB).</li>
                <li><b>Surpresa:</b> sem seleção de pixels, ou até sem as retas,
                    a média no O-HAZE ficou <b>melhor</b> que a do método
                    completo.</li>
                <li>Teste limitado a uma base e duas métricas; a causa
                    <b>não foi investigada</b>.</li>
              </ul>
            </div>
          </div>""",
        "tempo": 1.25,
        "fala": """A ablação trouxe o resultado mais interessante e menos
        esperado. Retirar o filtro guiado causa a maior perda, cerca de 0,8 dB. O
        t mínimo adaptativo ajuda muito pouco. Mas, contrariando o esperado, ajustar
        a reta com todos os pixels, sem a seleção, deu 17,76 dB, melhor que o
        método completo, e usar só a restrição de contorno, sem nenhuma reta,
        também superou o completo. Isso não invalida o prior: o teste é em uma
        única base, com duas métricas, e média não diz tudo sobre a qualidade
        visual. Uma hipótese é que a névoa artificial e a iluminação do O-HAZE
        favoreçam estimativas mais conservadoras, mas eu não testei isso.""",
    },
    {
        "classe": "figura",
        "titulo": "Fotos reais e limitações",
        "corpo": f"""
          <div class="duas largo">
            <div class="fig"><img src="{IMG['reais']}" alt="Fotos reais"></div>
            <div>
              <ul>
                <li>Revela detalhes distantes e intensifica as cores.</li>
                <li>Artefatos em <b>céu</b> e regiões de cor uniforme (onde o
                    próprio artigo diz que o SLP falha).</li>
                <li><b>Escurecimento</b> do resultado.</li>
                <li>Névoa <b>irregular</b> ou fraca: o modelo assume névoa
                    homogênea.</li>
              </ul>
              <p class="legenda">Imagens do repositório dos autores</p>
            </div>
          </div>""",
        "tempo": 0.75,
        "fala": """Nas fotos reais, o método revela detalhes distantes e
        intensifica as cores. Mas há artefatos: o céu da cena urbana ficou com um
        tom amarronzado, e na montanha apareceram manchas tênues no céu, que já
        existiam na entrada e foram amplificadas. São regiões de pouca variação
        de cor, onde o próprio artigo diz que o SLP falha. Além disso, o
        resultado tende a escurecer, e o modelo assume névoa homogênea, o que nem
        sempre é verdade.""",
    },
    {
        "titulo": "Conclusões",
        "corpo": """
          <ul class="grande">
            <li>O SLP foi implementado e funciona: <b>PSNR de 16,81 dB</b> no
                O-HAZE, praticamente igual ao artigo (16,84 dB).</li>
            <li>PSNR melhorou em <b>38 de 45</b> imagens, com ganho visível de
                contraste e detalhes.</li>
            <li>Limitações: escurecimento, névoa fraca ou irregular, artefatos
                no céu.</li>
            <li>SSIM do artigo <b>não reproduzido</b>; na ablação, versões mais
                simples superaram a completa nesta base.</li>
            <li>Próximos passos: repetir em outras bases (ex.: SOTS) e testar
                ajuste de exposição após a recuperação.</li>
          </ul>""",
        "tempo": 0.75,
        "fala": """Concluindo: o SLP foi implementado e funciona. O PSNR médio no
        O-HAZE é praticamente o do artigo, e melhorou em 38 das 45 imagens, com
        ganho visível de contraste e detalhe. As limitações são o escurecimento,
        as falhas com névoa fraca ou irregular e os artefatos em regiões de céu.
        Duas coisas ficaram em aberto: não reproduzi o SSIM do artigo, e na
        ablação versões mais simples foram melhores que a completa nesta base.
        Como continuidade, repetiria os testes em outras bases, como o SOTS, e
        testaria um ajuste de exposição depois da recuperação.""",
    },
    {
        "classe": "capa fim",
        "titulo": "Obrigado!",
        "corpo": """
          <div class="refs">
            <p><b>[1]</b> P. Ling, H. Chen, X. Tan, Y. Jin e E. Chen, “Single image dehazing
            using saturation line prior,” <i>IEEE TIP</i>, v. 32, pp. 3238–3253, 2023.</p>
            <p><b>[2]</b> C. O. Ancuti <i>et al.</i>, “O-HAZE: a dehazing benchmark with real hazy
            and haze-free outdoor images,” <i>CVPRW</i>, 2018.</p>
            <p><b>[3]</b> K. He, J. Sun e X. Tang, “Single image haze removal using dark channel
            prior,” <i>IEEE TPAMI</i>, v. 33, n. 12, 2011.</p>
            <p><b>[4]</b> K. He, J. Sun e X. Tang, “Guided image filtering,” <i>IEEE TPAMI</i>, v. 35, n. 6, 2013.</p>
            <p class="codigo">Código: <code>slp.py</code> · <code>avaliar.py</code> · <code>experimentos.py</code></p>
          </div>""",
        "tempo": 0.25,
        "fala": """Era isso. Obrigado pela atenção.""",
    },
]

PERGUNTAS = [
    ("Por que o SSIM do seu trabalho é tão diferente do artigo?",
     """Não sei com certeza. O que verifiquei: a imagem com névoa, sem
     processamento, já tem SSIM de 0,62 no meu cálculo (janela gaussiana 11×11,
     σ = 1,5, média dos canais RGB), acima de todos os métodos da tabela do
     artigo, o que sugere que o cálculo deles é diferente. Também testei os
     parâmetros da versão em Python dos autores e a diferença não se explica por
     isso. Por isso comparo diretamente só o PSNR, que bateu (16,81 contra
     16,84 dB). A forma de resolver seria perguntar aos autores."""),
    ("Por que versões mais simples superaram o método completo na ablação?",
     """Não investiguei a causa. O teste usa uma única base e duas métricas, e a
     média não descreve a qualidade visual de cada imagem. Uma hipótese, que não
     testei, é que a névoa artificial e a iluminação do O-HAZE favoreçam
     transmissões mais conservadoras. Eu não concluo que o prior é inválido; eu
     diria que nesta base, com estas métricas, os componentes não trouxeram
     ganho."""),
    ("Você copiou o código dos autores?",
     """A estrutura e os nomes do código são meus, em Python com NumPy e SciPy.
     Eu li o código dos autores, em MATLAB e PyTorch, e usei os parâmetros do
     MATLAB para os detalhes que o artigo não especifica, como o raio do filtro
     guiado e a estimativa da luz atmosférica. Isso está dito no relatório e eles
     são citados."""),
    ("Quais as hipóteses do método e quando ele falha?",
     """Assume névoa homogênea (transmissão constante no bloco), luz atmosférica
     constante e superfícies de mesma refletância em cada bloco. Falha em regiões
     de pouca variação de cor, como o céu, onde não há reta válida; nesses casos
     usa a restrição de contorno. Também sofre com névoa irregular ou fraca,
     como na imagem 04 do O-HAZE, em que a entrada já era boa e o resultado
     escureceu."""),
    ("O tempo de execução é adequado?",
     """Para uma imagem de 400×600, levou 0,44 s (mediana de 5 execuções) em um
     AMD Ryzen 7 5700U. O artigo reporta 0,36 s em MATLAB com outro processador;
     como as máquinas e linguagens diferem, só dá para dizer que é a mesma ordem
     de grandeza."""),
    ("Por que usar PSNR e SSIM?",
     """Porque o O-HAZE tem a referência sem névoa para cada imagem. O PSNR mede
     o erro pixel a pixel e o SSIM mede a semelhança de estrutura, contraste e
     luminância. Nenhuma das duas captura tudo o que um observador percebe, por
     isso também mostro exemplos visuais."""),
]

# --------------------------------------------------------------------------
# Modelos HTML
# --------------------------------------------------------------------------
CSS_SLIDES = """
:root{--azul:#2a78d6;--laranja:#eb6834;--tinta:#1c2733;--suave:#5b6773;
--fundo:#ffffff;--linha:#dfe3e8;--painel:#f3f6fa}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:#10161d;overflow:hidden;
font-family:"Inter","Segoe UI","Helvetica Neue",Arial,sans-serif;color:var(--tinta)}
#deck{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
#stage{width:1280px;height:720px;position:relative;transform-origin:center center;
flex:none;background:var(--fundo);overflow:hidden;box-shadow:0 10px 40px #0008}
.slide{position:absolute;inset:0;padding:48px 64px 56px;display:none;flex-direction:column}
.slide.ativo{display:flex}
.slide h2{font-size:38px;line-height:1.15;font-weight:700;margin-bottom:26px;
padding-bottom:14px;border-bottom:3px solid var(--azul);letter-spacing:-.01em}
.slide h3{font-size:25px;color:var(--azul);margin:0 0 10px}
.corpo{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center}
ul{list-style:none}
li{font-size:26px;line-height:1.35;margin:0 0 14px;padding-left:28px;position:relative}
li::before{content:"";position:absolute;left:0;top:.55em;width:10px;height:10px;
border-radius:2px;background:var(--azul)}
ul.grande li{font-size:30px;margin-bottom:20px}
p{font-size:25px;line-height:1.4;margin-bottom:12px}
b{font-weight:700}
.duas{display:grid;grid-template-columns:1fr 1fr;gap:40px;align-items:center}
.duas.largo{grid-template-columns:1.35fr 1fr}
.duas.baixo{margin-top:18px;align-items:start}
.caixa{background:var(--painel);border:1px solid var(--linha);border-radius:14px;padding:26px 28px}
.eq{font-family:"Cambria","Times New Roman",serif;font-size:36px;text-align:center;
margin:12px 0}
.eq.pequena{font-size:28px;color:var(--suave)}
.eq.destaque{font-size:44px;color:var(--azul);font-weight:700;margin:16px 0 6px}
.eq sup,.eq sub,li sub,li sup,th sub,td sub{font-size:.65em}
dl{display:grid;grid-template-columns:44px 1fr;gap:8px 8px;margin-top:20px;font-size:22px}
dt{font-family:"Cambria",serif;font-size:26px;text-align:center}
.nota{font-size:20px;color:var(--suave);text-align:center}
.fig img{width:100%;display:block;border:1px solid var(--linha);border-radius:8px;background:#fff}
.fig.grande{max-height:470px;display:flex;justify-content:center}
.fig.grande img{width:auto;max-width:100%;max-height:470px}
.legenda{font-size:19px;color:var(--suave);text-align:center;margin:10px 0 0}
.rodape-fonte{font-size:19px;color:var(--suave);margin-top:18px}
.fluxo{list-style:none;display:grid;grid-template-columns:1fr 1fr;gap:18px 26px;counter-reset:p}
.fluxo li{counter-increment:p;background:var(--painel);border:1px solid var(--linha);
border-radius:12px;padding:18px 20px 18px 74px;margin:0;font-size:25px;min-height:112px}
.fluxo li::before{content:counter(p);position:absolute;left:18px;top:50%;
transform:translateY(-50%);width:42px;height:42px;border-radius:50%;background:var(--azul);
color:#fff;font-weight:700;font-size:24px;display:flex;align-items:center;justify-content:center}
.fluxo li span{display:block;font-size:20px;color:var(--suave);margin-top:6px}
.tab{border-collapse:collapse;width:100%;font-size:23px}
.tab th{text-align:left;font-weight:700;padding:9px 12px;border-bottom:2px solid var(--tinta);
font-size:20px;color:var(--suave)}
.tab td{padding:9px 12px;border-bottom:1px solid var(--linha)}
.tab th:not(:first-child),.tab td:not(:first-child){text-align:right;font-variant-numeric:tabular-nums}
.tab tr.base td{font-weight:700;background:#eaf2fc}
.tab tr.ganho td:last-child{color:#1a7f4b;font-weight:700}
.tab tr.perda td:last-child{color:#b3261e;font-weight:700}
.aviso{background:#fff6ef;border:1px solid #f4c9ad;border-left:6px solid var(--laranja);
border-radius:10px;padding:16px 20px;font-size:21px;line-height:1.4}
.grandes{display:flex;align-items:center;justify-content:center;gap:28px;margin-top:6px}
.num{text-align:center}
.num span{display:block;font-size:84px;font-weight:800;line-height:1;color:var(--suave)}
.num small{display:block;font-size:21px;color:var(--suave);margin-top:6px}
.num.destaque span{color:var(--azul)}
.num.cinza span{color:#9aa4ae;font-size:64px}
.seta{font-size:56px;color:var(--suave)}
.capa{justify-content:center;background:linear-gradient(135deg,#ffffff 55%,#eaf2fc)}
.capa h2{font-size:56px;border:0;margin-bottom:12px;padding:0;max-width:980px}
.capa:not(.fim){padding-bottom:140px}
.capa .corpo{flex:none;justify-content:flex-start}
.capa .sub{font-size:36px;color:var(--azul);margin-bottom:8px}
.capa .meta{font-size:26px;color:var(--suave);margin-bottom:56px}
.capa .autor{font-size:24px;line-height:1.6;border-left:5px solid var(--laranja);padding-left:18px}
.fim .refs p{font-size:19px;line-height:1.35;margin-bottom:8px;color:var(--suave)}
.fim .refs .codigo{margin-top:14px;color:var(--tinta)}
code{font-family:"Cascadia Mono","Consolas",monospace;background:var(--painel);
padding:1px 6px;border-radius:4px;font-size:.9em}
.pe{position:absolute;left:64px;right:64px;bottom:16px;display:flex;
justify-content:space-between;font-size:16px;color:#8a95a1}
#barra{position:fixed;left:0;top:0;height:4px;background:var(--laranja);width:0;z-index:5}
#notas{position:fixed;left:0;right:0;bottom:0;max-height:38vh;overflow:auto;z-index:9;
background:#10161dee;color:#e8edf2;padding:16px 28px;font-size:19px;line-height:1.5;display:none}
#notas.ligado{display:block}
#notas small{display:block;color:#9fb3c8;margin-bottom:6px}
#ajuda{position:fixed;right:14px;top:12px;color:#7e8b99;font-size:13px;z-index:6;
background:#0006;padding:4px 10px;border-radius:6px;transition:opacity .6s}
@page{size:1280px 720px;margin:0}
@media print{
html,body{overflow:visible;background:#fff;height:auto}
#deck{position:static;display:block}
#stage{transform:none!important;box-shadow:none;height:auto;width:1280px;overflow:visible}
.slide{position:relative;display:flex!important;width:1280px;height:720px;
page-break-after:always;break-after:page}
#barra,#notas,#ajuda{display:none!important}}
"""

JS_SLIDES = """
const slides=[...document.querySelectorAll('.slide')];
const notas=JSON.parse(document.getElementById('dados-notas').textContent);
let i=0;
function ir(n){i=Math.max(0,Math.min(slides.length-1,n));
slides.forEach((s,k)=>s.classList.toggle('ativo',k===i));
document.getElementById('barra').style.width=((i+1)/slides.length*100)+'%';
document.getElementById('notas').innerHTML='<small>Slide '+(i+1)+' de '+slides.length+
' · tempo sugerido: '+notas[i].tempo+'</small>'+notas[i].fala;
history.replaceState(null,'','#'+(i+1));}
function ajustar(){const s=Math.min(innerWidth/1280,innerHeight/720);
document.getElementById('stage').style.transform='scale('+s+')';}
addEventListener('resize',ajustar);
addEventListener('keydown',e=>{
if(['ArrowRight','PageDown',' ','Enter'].includes(e.key)){e.preventDefault();ir(i+1)}
else if(['ArrowLeft','PageUp','Backspace'].includes(e.key)){e.preventDefault();ir(i-1)}
else if(e.key==='Home')ir(0);else if(e.key==='End')ir(slides.length-1);
else if(e.key==='n'||e.key==='N')document.getElementById('notas').classList.toggle('ligado');
else if(e.key==='f'||e.key==='F'){document.fullscreenElement?document.exitFullscreen():
document.documentElement.requestFullscreen()}});
document.getElementById('deck').addEventListener('click',e=>{
if(e.clientX<innerWidth*0.25)ir(i-1);else ir(i+1)});
ajustar();ir((parseInt(location.hash.slice(1))||1)-1);
setTimeout(()=>document.getElementById('ajuda').style.opacity=0,6000);
"""


def fmt_tempo(minutos):
    seg = round(minutos * 60)
    return f"{seg // 60}:{seg % 60:02d}"


def montar_slides():
    import json
    partes, notas = [], []
    for n, s in enumerate(SLIDES, 1):
        cls = "slide " + s.get("classe", "")
        pe = "" if "capa" in s.get("classe", "") else \
            f'<div class="pe"><span>Remoção de névoa com o SLP</span><span>{n} / {len(SLIDES)}</span></div>'
        partes.append(f'<section class="{cls}"><h2>{s["titulo"]}</h2>'
                      f'<div class="corpo">{s["corpo"]}</div>{pe}</section>')
        notas.append({"tempo": fmt_tempo(s["tempo"]),
                      "fala": " ".join(s["fala"].split())})
    dados = json.dumps(notas, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Remoção de névoa com o Saturation Line Prior</title>
<style>{CSS_SLIDES}</style></head><body>
<div id="barra"></div>
<div id="ajuda">← → navegar · F tela cheia · N notas do roteiro</div>
<div id="deck"><div id="stage">{"".join(partes)}</div></div>
<div id="notas"></div>
<script id="dados-notas" type="application/json">{dados}</script>
<script>{JS_SLIDES}</script></body></html>"""


def montar_roteiro():
    total = sum(s["tempo"] for s in SLIDES)
    blocos, acumulado = [], 0.0
    for n, s in enumerate(SLIDES, 1):
        ini = fmt_tempo(acumulado)
        acumulado += s["tempo"]
        fala = " ".join(s["fala"].split())
        blocos.append(f"""<section><h2><span class="n">{n}</span> {s["titulo"]}
        <span class="t">{ini} · {fmt_tempo(s["tempo"])}</span></h2><p>{fala}</p></section>""")
    perguntas = "".join(
        f'<div class="q"><h3>{q}</h3><p>{" ".join(r.split())}</p></div>'
        for q, r in PERGUNTAS)
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Roteiro da apresentação</title>
<style>
body{{font-family:"Inter","Segoe UI",Arial,sans-serif;color:#1c2733;max-width:820px;
margin:32px auto;padding:0 20px;line-height:1.55}}
h1{{font-size:28px;margin-bottom:4px}}
.info{{color:#5b6773;margin-bottom:28px}}
section{{margin:0 0 20px;padding:14px 18px;border:1px solid #dfe3e8;border-radius:10px;
break-inside:avoid}}
h2{{font-size:19px;margin:0 0 8px;display:flex;align-items:baseline;gap:10px}}
.n{{background:#2a78d6;color:#fff;border-radius:50%;min-width:28px;height:28px;
display:inline-flex;align-items:center;justify-content:center;font-size:15px}}
.t{{margin-left:auto;font-size:14px;color:#5b6773;font-weight:400;font-variant-numeric:tabular-nums}}
p{{margin:0;font-size:17px}}
.perguntas{{margin-top:40px}}
.perguntas>h2{{font-size:24px;border-bottom:3px solid #eb6834;padding-bottom:6px;display:block}}
.q{{margin:18px 0;break-inside:avoid}}
.q h3{{font-size:18px;color:#2a78d6;margin:0 0 4px}}
.dica{{background:#fff6ef;border-left:5px solid #eb6834;padding:10px 16px;
border-radius:6px;margin-bottom:24px;font-size:16px}}
@media print{{body{{margin:0;max-width:none}}}}
</style></head><body>
<h1>Roteiro da apresentação</h1>
<p class="info">Remoção de névoa em uma única imagem com o Saturation Line Prior ·
{len(SLIDES)} slides · duração sugerida: cerca de {fmt_tempo(total)} (ajuste conforme o tempo
disponível). A coluna da direita mostra o instante de início e a duração de cada slide.</p>
<div class="dica"><b>Dica:</b> no arquivo <code>slides.html</code>, a tecla <b>N</b> mostra
esta fala embaixo do slide, e <b>F</b> coloca em tela cheia. Leia a fala como guia,
não decorada: o importante está em cada slide em poucas palavras.</div>
{"".join(blocos)}
<div class="perguntas"><h2>Possíveis perguntas</h2>{perguntas}</div>
</body></html>"""


if __name__ == "__main__":
    (SAIDA / "slides.html").write_text(montar_slides(), encoding="utf-8")
    (SAIDA / "roteiro.html").write_text(montar_roteiro(), encoding="utf-8")
    total = sum(s["tempo"] for s in SLIDES)
    print(f"{len(SLIDES)} slides, duração sugerida {fmt_tempo(total)}")
    for nome in ("slides.html", "roteiro.html"):
        print(nome, f"{(SAIDA / nome).stat().st_size / 1e6:.1f} MB")

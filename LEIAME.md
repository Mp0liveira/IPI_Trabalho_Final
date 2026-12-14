# Remoção de névoa com o Saturation Line Prior (SLP)

Trabalho final de Processamento Digital de Imagens (UnB).
Integrantes: Marcos Paulo de Oliveira (221020889) e Andre de Oliveira Melo (222008252).

## Conteúdo

- `slp.py` – implementação do SLP (parâmetros do código MATLAB dos autores).
- `avaliar.py` – calcula PSNR e SSIM no O-HAZE.
- `experimentos.py` – gera as figuras do relatório e a ablação.
- `dados/O-HAZE/` – base O-HAZE (45 pares com névoa e referência).
- `metricas.csv`, `metricas_ssim_cinza.csv`, `ablacao.csv` – resultados já calculados.
- `relatorio/relatorio.pdf` – relatório final (IEEE).
- `apresentacao/` – slides e roteiro em HTML (`gerar.py` regenera os dois).
- `apresentacao_cortada.mkv` – vídeo da apresentação.

## Base de dados

O código usa a base O-HAZE (NTIRE 2018), com 45 pares de imagens ao ar livre.
No pacote de entrega ela não está incluída por causa do tamanho (cerca de 550 MB).

- Download: https://data.vision.ee.ethz.ch/cvl/ntire18/o-haze/O-HAZE.zip
- Referência: C. O. Ancuti et al., "O-HAZE: a dehazing benchmark with real hazy
  and haze-free outdoor images", CVPR Workshops, 2018.

Extraia o arquivo dentro de `dados/O-HAZE/`, de modo que existam as subpastas
`hazy` e `GT` (em qualquer nível abaixo dela).

## Instalação

Python 3 com as dependências de `requirements.txt`:

    pip install -r requirements.txt

## Como rodar

Remover a névoa de uma foto:

    python3 slp.py foto.png -o resultados --intermediarios

Avaliar no O-HAZE (gera `metricas.csv` e as imagens restauradas):

    python3 avaliar.py dados/O-HAZE --csv metricas.csv --salvar resultados_ohaze

Gerar figuras e ablação do relatório:

    python3 experimentos.py dados/O-HAZE

Regenerar slides e roteiro (a partir desta pasta):

    python3 apresentacao/gerar.py


Observação: a figura `reais.png` usa fotos do repositório dos autores
(https://github.com/LPengYang/Saturation-Line-Prior), passadas com `--exemplos <pasta>`;
sem esse argumento, essa figura não é regenerada.

"""Imagem do ECOM (produto sozinho, cortado no contorno) e montagem do NE.

Regras do NE (tiradas dos exemplos da Nova Era):
- O código principal fica sempre NA FRENTE.
- Família de 3 ou mais: principal + 2 vizinhos fixos (anterior e próximo na lista, em anel).
- Família de 2: os 2.
- Sem família: o produto se repete (3x se for garrafa ou muito largo, 2x nos demais),
  a não ser que o modo seja 'sozinho' (produto grande, eletro, etc.).
- A imagem nunca fica larga (proporção final até ~1:1).
- O arranjo depende do formato (r = largura/altura do produto):
    r <= 0.45  fileira   : principal no meio, laterais atrás em 95%   (Limpol, Pérgola)
    r <= 0.80  lado a lado: de trás à esquerda, principal à direita    (Pipicat, Veja)
    r <= 1.25  diagonal  : de trás em cima à esquerda                  (Bertin)
    r <= 1.80  cascata   : empilhados para baixo, ~15% para a direita  (Seara, Nivea, Bebê Love)
    r >  1.80  empilhado : um em cima do outro, alinhados              (Huggies, Econômico)
"""
import numpy as np
from PIL import Image

from . import config

PROP_ALVO = 0.9


def aparar(im):
    im = im.convert('RGBA')
    a = np.array(im)[:, :, 3]
    ys, xs = np.where(a > 40)
    if not len(xs):
        return im
    return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


def garantir_minimo(im, minimo=None):
    """Amplia se o lado maior for menor que o mínimo. Devolve (imagem, fator)."""
    minimo = minimo or config.MIN_LADO
    lado = max(im.size)
    if lado >= minimo:
        return im, 1.0
    f = minimo / lado
    return im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS), f


def imagem_ecom(recorte):
    im, fator = garantir_minimo(aparar(recorte))
    alertas = ['foto pequena: ampliada %.1fx (pode ficar sem nitidez)' % fator] if fator > 2 else []
    return im, alertas


def proporcao(im):
    return im.width / im.height


def arranjo_de(r, n):
    if n == 3 and r <= 0.45:
        return 'fileira'
    if r <= 0.80:
        return 'lado_a_lado'
    if r <= 1.25:
        return 'diagonal'
    if r <= 1.80:
        return 'cascata'
    return 'empilhado'


def selecao(principal, familia, modo):
    """Quais códigos entram e em que ordem (o principal é marcado pelo arranjo)."""
    if len(familia) >= 3:
        i = familia.index(principal)
        return [familia[i - 1], principal, familia[(i + 1) % len(familia)]]
    if len(familia) == 2:
        return [c for c in familia if c != principal] + [principal]
    if modo == 'sozinho':
        return [principal]
    return None   # repetir: a quantidade depende do formato, definida em montar_ne


ESCALA_ATRAS = 0.90   # no lado a lado, o produto de trás fica com 90% do tamanho do da frente
SUBIDA_ATRAS = 0.04   # ... e a base dele fica 4% da altura acima da base do da frente


def _cola(pecas, posicoes, ordem):
    W = max(x + p.width for p, (x, y) in zip(pecas, posicoes))
    H = max(y + p.height for p, (x, y) in zip(pecas, posicoes))
    can = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    for k in ordem:
        can.alpha_composite(pecas[k], posicoes[k])
    return can


def montar(imgs, altura=None):
    """imgs: imagens recortadas na ordem de `selecao`. Devolve (imagem, arranjo)."""
    altura = altura or config.ALTURA_NE
    imgs = [aparar(i) for i in imgs]
    n = len(imgs)
    if n == 1:
        return imgs[0], 'sozinho'
    principal = imgs[1] if n == 3 else imgs[-1]
    r = proporcao(principal)
    arr = arranjo_de(r, n)

    if arr == 'fileira':   # principal no meio, na frente
        pecas = []
        for i, im in enumerate(imgs):
            h = int(altura * (1.0 if i == 1 else 0.95))
            pecas.append(im.resize((max(1, int(im.width * h / im.height)), h), Image.LANCZOS))
        w = pecas[1].width
        passo = int(w * 0.85)
        while (w + 2 * passo) / altura > PROP_ALVO and passo > w * 0.55:
            passo -= 1
        ys = [(altura - p.height) // 2 for p in pecas]
        ys[1] = 0
        return _cola(pecas, list(zip([0, passo, 2 * passo], ys)), [0, 2, 1]), arr

    # nos outros arranjos o principal é o último (fica na frente)
    imgs = [i for i in imgs if i is not principal] + [principal] if n == 3 else imgs
    h = altura if r <= 1.25 else int(altura / (r * PROP_ALVO))
    pecas = [im.resize((max(1, int(im.width * h / im.height)), h), Image.LANCZOS) for im in imgs]
    w = pecas[-1].width
    if arr == 'lado_a_lado':
        # quem fica atrás sai um pouco menor (cada passo para trás: ESCALA_ATRAS), alinhado pela base
        pecas = [pecas[k].resize((max(1, int(pecas[k].width * ESCALA_ATRAS ** (n - 1 - k))),
                                  max(1, int(h * ESCALA_ATRAS ** (n - 1 - k)))), Image.LANCZOS)
                 if k < n - 1 else pecas[k] for k in range(n)]
        dx = max(0.30 * w, (PROP_ALVO * h - w) / (n - 1)) if r > 0.45 else 0.75 * w
        dx = min(dx, 0.92 * pecas[-2].width)   # o principal sempre cobre um pouco o de trás
        xs = [0]
        for k in range(1, n):
            xs.append(xs[-1] + min(dx, 0.92 * pecas[k - 1].width))
        # e sobe um pouquinho (SUBIDA_ATRAS da altura por passo), dando a ideia de profundidade
        pos = [(int(x), h - pc.height - int(SUBIDA_ATRAS * h * (n - 1 - k))) for k, (x, pc) in enumerate(zip(xs, pecas))]
        return _cola(pecas, pos, list(range(n))), arr
    elif arr in ('diagonal', 'cascata'):
        # desloca para a direita um tanto fixo e desce o suficiente para a imagem ficar ~quadrada
        dx = (0.30 if arr == 'diagonal' else 0.15) * w
        largura = w + (n - 1) * dx
        dy = min(0.98 * h, max(0.20 * h, (largura - h) / (n - 1)))
    else:  # empilhado
        dx, dy = 0, 0.97 * h
    pos = [(int(k * dx), int(k * dy)) for k in range(n)]
    return _cola(pecas, pos, list(range(n))), arr


def montar_ne(principal, familia, modo, carregar):
    """principal: código; familia: lista de códigos com recorte aprovado (inclui o principal);
    modo: 'repetir' ou 'sozinho'; carregar(cod) -> imagem recortada.
    Devolve (imagem, composicao, arranjo)."""
    sel = selecao(principal, familia, modo)
    r = proporcao(aparar(carregar(principal)))
    if sel is None:
        sel = [principal] * (3 if r <= 0.45 or r > 1.80 else 2)   # garrafa e barra larga: 3
    elif len(sel) == 2 and r <= 0.45:
        # lata/garrafa fina com família de 2: fileira de 3 como os repetidos (outro, principal, outro)
        sel = [sel[0], principal, sel[0]]
    imgs = {c: carregar(c) for c in set(sel)}
    # `montar` apara cada imagem (gera objetos novos), então repetir o mesmo código é seguro.
    im, arr = montar([imgs[c] for c in sel])
    im, _ = garantir_minimo(im)
    return im, sel, arr

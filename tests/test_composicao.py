import numpy as np
import pytest
from PIL import Image

from app import composicao


def produto(cor, w, h):
    im = Image.new('RGBA', (w, h), (*cor, 255))
    return im


VERMELHO, VERDE, AZUL = (220, 30, 30), (30, 180, 60), (30, 60, 220)


def cor_em(im, x, y):
    return tuple(np.array(im)[int(y), int(x)][:3])


@pytest.mark.parametrize('w,h,arranjo', [
    (120, 450, 'fileira'),       # garrafa
    (300, 500, 'lado_a_lado'),   # pacote em pé
    (400, 400, 'diagonal'),      # lata quadrada
    (600, 400, 'cascata'),       # caixa deitada
    (900, 400, 'empilhado'),     # fralda / sabão em barra
])
def test_arranjo_nunca_fica_largo_e_principal_na_frente(w, h, arranjo):
    imgs = {'a': produto(VERMELHO, w, h), 'p': produto(VERDE, w, h), 'b': produto(AZUL, w, h)}
    im, sel, arr = composicao.montar_ne('p', ['a', 'p', 'b'], 'repetir', imgs.__getitem__)
    assert arr == arranjo
    assert sorted(sel) == ['a', 'b', 'p']
    assert im.width / im.height <= 1.05
    assert max(im.size) >= 1000
    # o principal (verde) aparece no ponto onde ele fica na frente
    if arr == 'fileira':
        assert cor_em(im, im.width / 2, im.height / 2) == VERDE
    else:  # na frente = canto de baixo à direita
        assert cor_em(im, im.width - 5, im.height - 5) == VERDE


def test_familia_de_dois():
    imgs = {'a': produto(VERMELHO, 300, 500), 'p': produto(VERDE, 300, 500)}
    im, sel, _ = composicao.montar_ne('p', ['a', 'p'], 'repetir', imgs.__getitem__)
    assert sel == ['a', 'p']


def test_sem_familia_repete_ou_fica_sozinho():
    garrafa = {'p': produto(VERDE, 120, 450)}
    _, sel, _ = composicao.montar_ne('p', ['p'], 'repetir', garrafa.__getitem__)
    assert sel == ['p', 'p', 'p']
    pacote = {'p': produto(VERDE, 300, 500)}
    _, sel, _ = composicao.montar_ne('p', ['p'], 'repetir', pacote.__getitem__)
    assert sel == ['p', 'p']
    im, sel, arr = composicao.montar_ne('p', ['p'], 'sozinho', pacote.__getitem__)
    assert sel == ['p'] and arr == 'sozinho'


def test_laterais_fixas_por_codigo():
    fam = ['1', '2', '3', '4', '5']
    assert composicao.selecao('1', fam, 'repetir') == ['5', '1', '2']
    assert composicao.selecao('3', fam, 'repetir') == ['2', '3', '4']


def test_ecom_amplia_foto_pequena_e_avisa():
    im, alertas = composicao.imagem_ecom(produto(VERDE, 200, 400))
    assert max(im.size) == 1000
    assert alertas and 'pequena' in alertas[0]


def test_lado_a_lado_reduz_o_de_tras():
    from PIL import Image
    from app import composicao
    tras = Image.new('RGBA', (300, 500), (0, 0, 255, 255))
    frente = Image.new('RGBA', (300, 500), (255, 0, 0, 255))
    im, arr = composicao.montar([tras, frente], altura=1000)
    assert arr == 'lado_a_lado'
    a = im.getchannel('A')
    assert im.height == 1000
    # canto superior esquerdo vazio (o de trás é menor e apoiado na base), base esquerda preenchida
    assert a.getpixel((5, 50)) == 0 and a.getpixel((5, 930)) == 255
    # a base do de trás fica um pouco acima da base do da frente
    assert a.getpixel((5, 990)) == 0 and a.getpixel((im.width - 5, 990)) == 255
    # o da frente (vermelho) cobre parte do de trás: não há buraco entre eles na altura do meio
    linha = [a.getpixel((x, 700)) for x in range(im.width)]
    assert min(linha) == 255


def test_lata_fina_com_familia_de_2_vira_fileira_de_3():
    from PIL import Image
    from app import composicao
    latas = {'A': Image.new('RGBA', (100, 400), (255, 0, 0, 255)), 'B': Image.new('RGBA', (100, 400), (0, 0, 255, 255))}
    _, sel, arr = composicao.montar_ne('A', ['A', 'B'], 'repetir', latas.__getitem__)
    assert sel == ['B', 'A', 'B'] and arr == 'fileira'
    caixas = {'A': Image.new('RGBA', (300, 400), (255, 0, 0, 255)), 'B': Image.new('RGBA', (300, 400), (0, 0, 255, 255))}
    _, sel, _ = composicao.montar_ne('A', ['A', 'B'], 'repetir', caixas.__getitem__)
    assert sel == ['B', 'A']

"""Remoção de fundo: BiRefNet (grátis, roda na máquina) e Photoroom (pago, API).

No modo 'auto' o sistema recorta de graça primeiro; se a checagem achar o resultado
suspeito (vidro, transparência, borda) e ainda houver cota no mês, refaz na Photoroom.
"""
import io
import threading

import httpx
import numpy as np
from PIL import Image
from scipy import ndimage

from . import config, db


class SemCota(Exception):
    pass


# ---------------- BiRefNet ----------------
_sessao = None
_trava = threading.Lock()


def _birefnet():
    global _sessao
    if _sessao is None:
        import onnxruntime as ort
        if not config.MODELO_BIREFNET.exists():
            raise FileNotFoundError(
                f'Modelo não encontrado em {config.MODELO_BIREFNET}. Rode iniciar.bat (Windows), iniciar.sh ou python scripts/baixar_modelo.py')
        so = ort.SessionOptions()
        so.enable_cpu_mem_arena = False
        so.enable_mem_pattern = False
        _sessao = ort.InferenceSession(str(config.MODELO_BIREFNET), so, providers=['CPUExecutionProvider'])
    return _sessao


def cor_do_fundo(im):
    """Cor mediana da borda da foto e se ela é lisa (fundo de estúdio) ou variada (cenário)."""
    rgb = np.asarray(im.convert('RGB')).astype(int)
    borda = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    cor = np.median(borda, axis=0)
    return cor, np.abs(borda - cor).max(axis=1).mean() <= 25


def _mascara_birefnet(im):
    with _trava:
        s = _birefnet()
        x = np.asarray(im.resize((1024, 1024), Image.BICUBIC), dtype=np.float32) / 255.0
        x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        x = x.transpose(2, 0, 1)[None].astype(np.float32)
        y = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    y = 1 / (1 + np.exp(-y))
    return Image.fromarray((np.clip(y, 0, 1) * 255).astype(np.uint8)).resize(im.size, Image.LANCZOS)


def firmar_borda(im, cor_fundo):
    """Tira o véu da borda: endurece o alfa só na faixa do contorno (o miolo semitransparente de
    vidro fica como está) e devolve à borda a cor do produto, sem o fundo misturado (auréola)."""
    a = np.asarray(im).astype(float)
    al = a[..., 3] / 255
    solido = al > 0.5
    contorno = ndimage.binary_dilation(solido, iterations=3) & ~ndimage.binary_erosion(solido, iterations=3)
    al = np.where(contorno, np.clip((al - 0.45) / 0.3, 0, 1), al)
    k = np.clip(al, 1e-3, 1)[..., None]
    cor = np.clip((a[..., :3] - (1 - k) * np.asarray(cor_fundo, float)) / k, 0, 255)
    return Image.fromarray(np.dstack([cor, al * 255]).astype(np.uint8), 'RGBA')


def recortar_birefnet(im):
    """Em foto de fundo liso, o produto ganha margem antes de ir ao modelo: quando a embalagem
    ocupa a foto inteira, o BiRefNet toma o pacote por fundo e recorta só o desenho do biscoito
    (Marilan Leite/Coco/Maizena: 47% de acerto sem margem, 99,5% com margem)."""
    im = im.convert('RGB')
    cor, liso = cor_do_fundo(im)
    if not liso:
        out = im.convert('RGBA')
        out.putalpha(_mascara_birefnet(im))
        return out
    w, h = im.size
    lado = int(max(w, h) * 1.6)
    tela = Image.new('RGB', (lado, lado), tuple(int(c) for c in cor))
    x, y = (lado - w) // 2, (lado - h) // 2
    tela.paste(im, (x, y))
    mascara = _mascara_birefnet(tela).crop((x, y, x + w, y + h))
    out = im.convert('RGBA')
    out.putalpha(mascara)
    return firmar_borda(out, cor)


# ---------------- Photoroom ----------------

def recortar_photoroom(dados_imagem, nome='imagem.png'):
    if not config.PHOTOROOM_API_KEY:
        raise RuntimeError('PHOTOROOM_API_KEY não configurada.')
    if db.cota_usada() >= config.COTA_PHOTOROOM_MES:
        raise SemCota('Cota da Photoroom do mês esgotada.')
    r = httpx.post(config.PHOTOROOM_URL, headers={'x-api-key': config.PHOTOROOM_API_KEY},
                   files={'image_file': (nome, dados_imagem)}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f'Photoroom respondeu {r.status_code}: {r.text[:200]}')
    db.gastar_cota()
    return Image.open(io.BytesIO(r.content)).convert('RGBA')


# ---------------- limpeza e checagens ----------------

def limpar(im):
    """Zera pixels quase transparentes e devolve (imagem, nº de objetos soltos relevantes)."""
    a = np.array(im)[:, :, 3].copy()
    a[a < 12] = 0
    lb, n = ndimage.label(a > 40)
    soltos = 0
    if n > 1:
        tam = ndimage.sum(np.ones_like(a), lb, range(1, n + 1))
        maior = tam.max()
        manter = [i + 1 for i, v in enumerate(tam) if v >= 0.02 * maior]
        soltos = len(manter) - 1
        mk = ndimage.binary_dilation(np.isin(lb, manter), iterations=6)
        a[~mk] = 0
    out = im.copy()
    out.putalpha(Image.fromarray(a))
    return out, soltos


def checar(im, soltos=0, rente=False):
    """Alertas automáticos do recorte. Lista vazia = sem suspeita.
    rente=True: imagem que já veio recortada justa no produto; ocupar a foto toda e encostar na
    borda é normal, então esses dois alertas não se aplicam."""
    a = np.array(im)[:, :, 3]
    solido = a > 128
    alertas = []
    if not solido.any():
        return ['recorte vazio (não achou o produto)']
    cobertura = solido.mean()
    semi = ((a > 20) & (a < 235)).sum() / max(1, (a > 20).sum())
    borda = np.concatenate([solido[0], solido[-1], solido[:, 0], solido[:, -1]]).mean()
    if cobertura > 0.85 and not rente:
        alertas.append('fundo pode não ter sido removido')
    if borda > 0.02 and not rente:
        alertas.append('produto encosta na borda da foto (pode estar cortado)')
    if semi > 0.12:
        alertas.append('muita transparência (vidro/plástico): conferir bordas')
    if soltos:
        alertas.append(f'{soltos} objeto(s) solto(s) além do produto (selo, bandeira, brinde?)')
    return alertas


SUSPEITOS_PARA_PAGO = ('transparência', 'fundo pode', 'recorte vazio', 'parte do produto')


def area_do_objeto_na_foto(original):
    """Caixa (x0, y0, x1, y1) do que não é fundo na foto original, olhando a cor da borda.
    None se a foto não tem fundo liso (aí não dá para comparar)."""
    rgb = np.asarray(original.convert('RGB')).astype(int)
    borda = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    cor = np.median(borda, axis=0)
    if np.abs(borda - cor).max(axis=1).mean() > 25:   # borda variada: foto com cenário
        return None
    obj = np.abs(rgb - cor).max(axis=2) > 30
    ys, xs = np.where(obj)
    if len(xs) < 100:
        return None
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def perdeu_parte(original, im):
    """True se o recorte ficou bem menor que o objeto da foto (ex.: pegou só o bebê do pacote)."""
    caixa = area_do_objeto_na_foto(original)
    a = np.asarray(im)[:, :, 3] > 128
    if caixa is None or not a.any():
        return False
    ys, xs = np.where(a)
    area_rec = (xs.max() + 1 - xs.min()) * (ys.max() + 1 - ys.min())
    area_obj = (caixa[2] - caixa[0]) * (caixa[3] - caixa[1])
    return area_rec < 0.6 * area_obj


ALERTA_PARTE = 'o recorte pode ter deixado parte do produto de fora (comparar com a original)'


def _checar_completo(original, im, soltos):
    alertas = checar(im, soltos)
    if perdeu_parte(original, im):
        alertas.append(ALERTA_PARTE)
    return alertas


def ja_recortada(im):
    """Imagem que já chegou sem fundo: tem canal alfa e a maior parte da borda é transparente."""
    if 'A' not in im.getbands() and 'transparency' not in im.info:
        return False
    a = np.asarray(im.convert('RGBA'))[..., 3]
    borda = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    return (borda < 10).mean() >= 0.30


def recortar(dados_imagem, nome='imagem.png', modo=None, dificil=False):
    """Devolve (imagem_rgba_limpa, quem_recortou, alertas). modo: birefnet | photoroom | auto.
    dificil=True (vidro/transparente pelo nome): no modo auto vai direto para o pago, se houver cota.
    Sem modo forçado, uma imagem que já veio recortada é usada como está (não gasta cota)."""
    forcado = modo is not None
    modo = modo or config.RECORTE
    original = Image.open(io.BytesIO(dados_imagem))
    if not forcado and ja_recortada(original):
        im, soltos = limpar(original.convert('RGBA'))
        return im, 'ja_recortada', checar(im, soltos, rente=True)
    if modo == 'auto' and dificil and config.PHOTOROOM_API_KEY and db.cota_usada() < config.COTA_PHOTOROOM_MES:
        modo = 'photoroom'
    if modo == 'photoroom':
        im, soltos = limpar(recortar_photoroom(dados_imagem, nome))
        return im, 'photoroom', _checar_completo(original, im, soltos)
    im, soltos = limpar(recortar_birefnet(original))
    alertas = _checar_completo(original, im, soltos)
    if modo == 'auto' and config.PHOTOROOM_API_KEY and any(
            s in a for a in alertas for s in SUSPEITOS_PARA_PAGO):
        try:
            im2, soltos2 = limpar(recortar_photoroom(dados_imagem, nome))
            return im2, 'photoroom', _checar_completo(original, im2, soltos2)
        except SemCota:
            alertas.append('cota da Photoroom esgotada: ficou o recorte grátis')
    return im, 'birefnet', alertas

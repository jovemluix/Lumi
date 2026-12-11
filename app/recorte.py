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


def recortar_birefnet(im):
    im = im.convert('RGB')
    with _trava:
        s = _birefnet()
        x = np.asarray(im.resize((1024, 1024), Image.BICUBIC), dtype=np.float32) / 255.0
        x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        x = x.transpose(2, 0, 1)[None].astype(np.float32)
        y = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    y = 1 / (1 + np.exp(-y))
    mascara = Image.fromarray((np.clip(y, 0, 1) * 255).astype(np.uint8)).resize(im.size, Image.LANCZOS)
    out = im.convert('RGBA')
    out.putalpha(mascara)
    return out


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


SUSPEITOS_PARA_PAGO = ('transparência', 'fundo pode', 'recorte vazio')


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
        return im, 'photoroom', checar(im, soltos)
    im, soltos = limpar(recortar_birefnet(original))
    alertas = checar(im, soltos)
    if modo == 'auto' and config.PHOTOROOM_API_KEY and any(
            s in a for a in alertas for s in SUSPEITOS_PARA_PAGO):
        try:
            im2, soltos2 = limpar(recortar_photoroom(dados_imagem, nome))
            return im2, 'photoroom', checar(im2, soltos2)
        except SemCota:
            alertas.append('cota da Photoroom esgotada: ficou o recorte grátis')
    return im, 'birefnet', alertas

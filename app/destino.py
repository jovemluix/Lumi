"""Para onde vão as imagens aprovadas.

Sempre grava em dados/saida/ECOM/{cod}.png e dados/saida/NE/{cod}.png.
Com DESTINO=novaerasync, também envia para a API "imagens" do Nova Era Sync
(pastas ECOM e NE no Cloudinary), sobrescrevendo a versão anterior.
"""
import httpx

from . import config


def caminho(pasta, cod):
    return config.PASTA_SAIDA / pasta / f'{cod}.png'


def publicar(pasta, cod, im):
    """pasta: 'ECOM' ou 'NE'. Devolve texto de erro ou ''."""
    arq = caminho(pasta, cod)
    arq.parent.mkdir(parents=True, exist_ok=True)
    im.save(arq, optimize=True)
    if config.DESTINO != 'novaerasync':
        return ''
    if not (config.NOVAERASYNC_URL and config.NOVAERASYNC_API_KEY):
        return 'DESTINO=novaerasync, mas NOVAERASYNC_URL/NOVAERASYNC_API_KEY não estão configurados'
    try:
        r = httpx.post(
            config.NOVAERASYNC_URL,
            headers={'X-API-Key': config.NOVAERASYNC_API_KEY},
            data={'sku': cod, 'pastas': pasta, 'sobrescrever': 'true'},
            files={'arquivo': (f'{cod}.png', arq.read_bytes(), 'image/png')},
            timeout=120,
        )
    except httpx.HTTPError as e:
        return f'falha ao enviar ao Nova Era Sync: {e}'
    if r.status_code >= 300:
        return f'Nova Era Sync respondeu {r.status_code}: {r.text[:200]}'
    return ''

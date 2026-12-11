"""Busca da foto original do produto nas lojas VTEX (pelo código interno = RefId)."""
import httpx

from . import config

CABECALHOS = {'User-Agent': 'banco-imagens/1.0'}


def buscar_vtex(cod, cliente=None):
    """Devolve (url_da_imagem, nome_no_site, loja) ou None se nenhuma loja tiver o produto."""
    cli = cliente or httpx.Client(timeout=30, headers=CABECALHOS, follow_redirects=True)
    try:
        for loja in config.LOJAS:
            url = f'https://{loja}/api/catalog_system/pub/products/search'
            r = cli.get(url, params={'fq': f'alternateIds_RefId:{cod}'})
            if r.status_code not in (200, 206):
                continue
            dados = r.json()
            if not dados:
                continue
            p = dados[0]
            for item in p.get('items', []):
                imgs = item.get('images') or []
                if imgs:
                    return imgs[0]['imageUrl'].split('?')[0], p.get('productName', ''), loja
        return None
    finally:
        if cliente is None:
            cli.close()


def baixar(url):
    with httpx.Client(timeout=60, headers=CABECALHOS, follow_redirects=True) as cli:
        r = cli.get(url)
        r.raise_for_status()
        return r.content

"""Checagem por IA (opcional): a foto bate com o nome do produto?

Só roda se ANTHROPIC_API_KEY estiver configurada. Pega o que a checagem automática
não vê: gramatura diferente, sabor/fragrância trocado, foto de outro produto,
selo/banner de e-commerce impresso na foto.
"""
import base64
import io
import json

from . import config

ESQUEMA = {
    'type': 'object',
    'properties': {
        'mesmo_produto': {'type': 'boolean'},
        'tamanho_confere': {'type': 'string', 'enum': ['sim', 'nao', 'nao_da_para_ver']},
        'variacao_confere': {'type': 'string', 'enum': ['sim', 'nao', 'nao_da_para_ver']},
        'elementos_estranhos': {'type': 'boolean'},
        'problemas': {'type': 'array', 'items': {'type': 'string'}},
    },
    'required': ['mesmo_produto', 'tamanho_confere', 'variacao_confere', 'elementos_estranhos', 'problemas'],
    'additionalProperties': False,
}

INSTRUCOES = (
    'Você confere fotos de produtos de supermercado antes de entrarem no banco de imagens. '
    'Compare a foto (já recortada, fundo transparente) com o nome do produto do cadastro. '
    'Os nomes usam abreviações de supermercado (DT=detergente, LIQ=líquido, SAB=sabão/sabonete, '
    'CER=cereja, LIM=limão, etc.). Responda se é o mesmo produto, se o tamanho/peso da embalagem '
    'confere e se a variação (sabor, fragrância, cor) confere. Marque elementos_estranhos se '
    'houver na imagem algo que não faz parte da embalagem: selo ou faixa de loja virtual, bandeira, '
    'texto de promoção, mão, outro produto. Em problemas, escreva frases curtas em português '
    'para quem vai aprovar a imagem; deixe vazio se estiver tudo certo.'
)


def disponivel():
    return bool(config.ANTHROPIC_API_KEY)


def _png_base64(im, lado=1024):
    im = im.copy()
    im.thumbnail((lado, lado))
    fundo = im.convert('RGBA')
    buf = io.BytesIO()
    fundo.save(buf, format='PNG')
    return base64.standard_b64encode(buf.getvalue()).decode()


def conferir(im, nome_produto):
    """Devolve lista de alertas (vazia se a IA não achou problema)."""
    if not disponivel():
        return []
    import anthropic

    cliente = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    try:
        resp = cliente.beta.messages.create(
            model=config.MODELO_IA,
            max_tokens=2000,
            betas=['server-side-fallback-2026-07-01'],
            fallbacks='default',
            output_config={'effort': 'low', 'format': {'type': 'json_schema', 'schema': ESQUEMA}},
            system=INSTRUCOES,
            messages=[{'role': 'user', 'content': [
                {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png',
                                             'data': _png_base64(im)}},
                {'type': 'text', 'text': f'Produto no cadastro: {nome_produto}'},
            ]}],
        )
    except anthropic.APIConnectionError:
        return ['checagem por IA indisponível (sem conexão)']
    except anthropic.RateLimitError:
        return ['checagem por IA indisponível (limite de uso atingido)']
    except anthropic.APIStatusError as e:
        return [f'checagem por IA falhou ({e.status_code})']

    if resp.stop_reason == 'refusal':
        return ['checagem por IA não respondeu para esta imagem: conferir manualmente']
    texto = next((b.text for b in resp.content if b.type == 'text'), '')
    try:
        r = json.loads(texto)
    except json.JSONDecodeError:
        return ['checagem por IA devolveu resposta inválida: conferir manualmente']

    alertas = []
    if not r['mesmo_produto']:
        alertas.append('IA: a foto parece ser de OUTRO produto')
    if r['tamanho_confere'] == 'nao':
        alertas.append('IA: tamanho/peso da embalagem não confere com o cadastro')
    if r['variacao_confere'] == 'nao':
        alertas.append('IA: sabor/fragrância não confere com o cadastro')
    if r['elementos_estranhos']:
        alertas.append('IA: há elementos que não são da embalagem (selo, faixa, bandeira...)')
    alertas += [f'IA: {p}' for p in r['problemas'] if p]
    return alertas

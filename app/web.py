"""Tela web: painel, fila de revisão, envio de fotos (portal) e detalhe do produto."""
import base64
import os
import re
import secrets
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import catalogo, checagem, config, db, destino, pipeline

AQUI = Path(__file__).parent
modelos = Jinja2Templates(directory=AQUI / 'templates')
trabalhador = None

STATUS = {
    'fila': 'Na fila', 'processando': 'Processando', 'revisar': 'Para revisar', 'aprovado': 'Aprovados',
    'rejeitado': 'Rejeitados', 'erro': 'Com erro', 'sem_foto': 'Sem foto nos sites',
}


@asynccontextmanager
async def ciclo(app):
    global trabalhador
    db.con()
    if os.getenv('TRABALHADOR', '1') != '0':
        trabalhador = pipeline.Trabalhador()
        trabalhador.start()
    yield
    if trabalhador:
        trabalhador.parar.set()


app = FastAPI(title='Lumi', lifespan=ciclo)
app.mount('/static', StaticFiles(directory=AQUI / 'static'), name='static')


def senha_confere(cabecalho):
    if not cabecalho.startswith('Basic '):
        return False
    try:
        usuario, _, senha = base64.b64decode(cabecalho[6:]).decode().partition(':')
    except Exception:
        return False
    return (secrets.compare_digest(usuario.encode(), config.LUMI_USUARIO.encode())
            & secrets.compare_digest(senha.encode(), config.LUMI_SENHA.encode()))


@app.middleware('http')
async def exigir_senha(request: Request, seguir):
    if config.LUMI_SENHA and not senha_confere(request.headers.get('authorization', '')):
        return Response('Senha necessária', status_code=401, headers={'WWW-Authenticate': 'Basic realm="Lumi"'})
    return await seguir(request)


def voltar(request, padrao='/'):
    return RedirectResponse(request.headers.get('referer') or padrao, status_code=303)


def codigos_do_texto(texto):
    return [c for c in re.split(r'[\s,;]+', texto or '') if c]


# ------------------------------------------------------------------ páginas

@app.get('/')
def painel(request: Request):
    return modelos.TemplateResponse(request, 'painel.html', {
        'contagem': db.contagem_por_status(), 'status': STATUS,
        'cota': db.cota_usada(), 'cota_total': config.COTA_PHOTOROOM_MES,
        'produtos': db.um('SELECT COUNT(*) n FROM produtos')['n'],
        'familias': db.um("SELECT COUNT(DISTINCT familia) n FROM produtos WHERE familia<>''")['n'],
        'atual': trabalhador.atual if trabalhador else None,
        'cfg': {'recorte': config.RECORTE, 'photoroom': bool(config.PHOTOROOM_API_KEY),
                'ia': checagem.disponivel(), 'destino': config.DESTINO},
    })


@app.get('/lista/{status}')
def lista(request: Request, status: str, pagina: int = 1):
    if status not in STATUS:
        raise HTTPException(404)
    por_pagina = 24
    itens = db.imagens_por_status(status, por_pagina, (pagina - 1) * por_pagina)
    total = db.contagem_por_status().get(status, 0)
    return modelos.TemplateResponse(request, 'lista.html', {
        'itens': itens, 'status': status, 'titulo': STATUS[status], 'pagina': pagina,
        'paginas': max(1, -(-total // por_pagina)), 'total': total,
    })


@app.get('/produto/{cod}')
def produto(request: Request, cod: str, erro: str = ''):
    prod = db.produto(cod)
    if not prod:
        raise HTTPException(404, 'Código não está no cadastro')
    familia = db.familia(prod['familia'])
    familia = familia if len(familia) > 1 else []
    return modelos.TemplateResponse(request, 'produto.html', {
        'p': prod, 'img': db.imagem(cod), 'ne': db.ne(cod),
        'familia': [(c, db.produto(c)['nome'], (db.imagem(c) or {}).get('status', '')) for c in familia],
        'modo_auto': catalogo.modo_ne_automatico(prod['nome']),
        'eventos': db.consulta('SELECT * FROM eventos WHERE cod=? ORDER BY id DESC LIMIT 20', cod),
        'status': STATUS, 'erro': erro,
    })


@app.get('/enviar')
def enviar_form(request: Request, ok: str = '', erro: str = ''):
    return modelos.TemplateResponse(request, 'enviar.html', {'ok': ok, 'erro': erro})


# ------------------------------------------------------------------ ações

@app.post('/enviar')
async def enviar(request: Request, arquivos: list[UploadFile] = File(...), codigos: str = Form(''),
                 mesma_familia: str = Form('')):
    """Cada arquivo vira a foto de um código. O código vem do campo (um por arquivo, na ordem)
    ou do nome do arquivo (ex.: 1770.png, 1770_coco.jpg)."""
    cods_campo = codigos_do_texto(codigos)
    recebidos, problemas = [], []
    for i, arq in enumerate(arquivos):
        if i < len(cods_campo):
            cod = cods_campo[i]
        else:
            m = re.match(r'\d+', Path(arq.filename or '').name)
            cod = m.group(0) if m else ''
        if not cod:
            problemas.append(f'{arq.filename}: não achei o código (dê o nome do arquivo como o código)')
            continue
        if not db.produto(cod):
            problemas.append(f'{arq.filename}: código {cod} não está no cadastro')
            continue
        try:
            pipeline.receber_envio(cod, await arq.read(), arq.filename or f'{cod}.png')
            recebidos.append(cod)
        except Exception:
            problemas.append(f'{arq.filename}: não é uma imagem válida')
    if mesma_familia and len(recebidos) >= 2:
        db.definir_familia(recebidos, 'MANUAL ' + '-'.join(sorted(recebidos)))
    q = f"ok={len(recebidos)} foto(s) na fila: {', '.join(recebidos)}" if recebidos else ''
    if problemas:
        q += ('&' if q else '') + 'erro=' + ' | '.join(problemas)
    return RedirectResponse(f'/enviar?{q}', status_code=303)


@app.post('/fila')
def adicionar_fila(request: Request, codigos: str = Form(...), prioridade: int = Form(0)):
    cods = [c for c in codigos_do_texto(codigos) if db.produto(c)]
    db.enfileirar(cods, prioridade=prioridade)
    return voltar(request)


@app.post('/importar')
async def importar(request: Request, arquivo: UploadFile = File(...)):
    with tempfile.NamedTemporaryFile(suffix='.csv', delete=False) as t:
        t.write(await arquivo.read())
    try:
        catalogo.importar(t.name)
    finally:
        os.unlink(t.name)
    return voltar(request)


@app.post('/acao/{cod}')
def acao(request: Request, cod: str, acao: str = Form(...), motivo: str = Form(''), codigos: str = Form('')):
    if not db.produto(cod):
        raise HTTPException(404)
    if acao == 'aprovar':
        pipeline.aprovar(cod)
    elif acao == 'rejeitar':
        pipeline.rejeitar(cod, motivo)
    elif acao in ('refazer_photoroom', 'refazer_gratis'):
        pipeline.refazer(cod, 'photoroom' if acao == 'refazer_photoroom' else 'birefnet')
    elif acao in ('repetir', 'sozinho', 'auto'):
        pipeline.trocar_modo_ne(cod, acao)
    elif acao == 'buscar_de_novo':
        db.enfileirar([cod], prioridade=5, refazer=True)
    elif acao == 'juntar':
        outros = codigos_do_texto(codigos)
        if not outros:
            return RedirectResponse(f'/produto/{cod}?erro=Digite os códigos para juntar', status_code=303)
        invalidos = pipeline.juntar_familia(cod, outros)
        if invalidos:
            return RedirectResponse(f"/produto/{cod}?erro=Fora do cadastro: {', '.join(invalidos)}", status_code=303)
        return RedirectResponse(f'/produto/{cod}', status_code=303)
    elif acao == 'separar':
        pipeline.separar_da_familia(cod)
    else:
        raise HTTPException(400, 'ação desconhecida')
    return voltar(request)


@app.post('/aprovar_sem_alertas')
def aprovar_sem_alertas(request: Request):
    n = 0
    for item in db.imagens_por_status('revisar', 10000):
        if not item['alertas']:
            pipeline.aprovar(item['cod'])
            n += 1
    db.evento('', 'aprovacao_em_lote', str(n))
    return voltar(request)


# ------------------------------------------------------------------ imagens

@app.get('/img/{tipo}/{cod}')
def img(tipo: str, cod: str):
    caminhos = {
        'original': pipeline.arq_original(cod),
        'recorte': pipeline.arq_recorte(cod),
        'previa': pipeline.arq_previa_ne(cod),
        'ecom': destino.caminho('ECOM', cod),
        'ne': destino.caminho('NE', cod),
    }
    p = caminhos.get(tipo)
    if not p or not Path(p).exists():
        raise HTTPException(404)
    return FileResponse(p, headers={'Cache-Control': 'no-cache'})

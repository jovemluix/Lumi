"""Fluxo de cada produto: foto -> recorte -> ECOM -> checagens -> revisão -> aprovado -> NE da família."""
import io
import logging
import threading
import time

from PIL import Image

from . import catalogo, checagem, composicao, config, db, destino, fontes, recorte

log = logging.getLogger('banco-imagens')
EXTENSOES = ('.png', '.jpg', '.jpeg', '.webp')


def arq_original(cod):
    for ext in EXTENSOES:
        p = config.PASTA_ORIGINAIS / f'{cod}{ext}'
        if p.exists():
            return p
    return None


def arq_recorte(cod):
    return config.PASTA_RECORTES / f'{cod}.png'


def arq_previa_ne(cod):
    return config.DADOS / 'previas' / f'{cod}.png'


def salvar_original(cod, dados, ext='.png'):
    for velho in config.PASTA_ORIGINAIS.glob(f'{cod}.*'):
        velho.unlink()
    p = config.PASTA_ORIGINAIS / f'{cod}{ext}'
    p.write_bytes(dados)
    return p


def modo_ne(prod):
    return prod['modo_ne'] or catalogo.modo_ne_automatico(prod['nome'])


def carregar_recorte(cod):
    return Image.open(arq_recorte(cod)).convert('RGBA')


# ------------------------------------------------------------------ processamento

def processar(cod, forcar_recorte=None):
    prod = db.produto(cod)
    if not prod:
        db.atualizar_imagem(cod, status='erro', erro='código não está no cadastro')
        return
    alertas = []
    orig = arq_original(cod)
    if orig is None:
        achado = fontes.buscar_vtex(cod)
        if not achado:
            db.atualizar_imagem(cod, status='sem_foto', erro='nenhuma loja tem foto deste código')
            return
        url, nome_site, loja = achado
        orig = salvar_original(cod, fontes.baixar(url), '.' + url.rsplit('.', 1)[-1].lower()[:4])
        db.atualizar_imagem(cod, origem='site', url_origem=url)
        db.evento(cod, 'foto_do_site', f'{loja}: {nome_site}')

    im, quem, alertas_recorte = recorte.recortar(orig.read_bytes(), orig.name, modo=forcar_recorte,
                                                 dificil=catalogo.embalagem_dificil(prod['nome']))
    alertas += alertas_recorte
    im = composicao.aparar(im)
    im.save(arq_recorte(cod), optimize=True)

    _, alertas_ecom = composicao.imagem_ecom(im)
    alertas += alertas_ecom
    alertas += checagem.conferir(im, prod['nome'])

    gerar_previa_ne(cod)
    db.atualizar_imagem(cod, status='revisar', recorte_por=quem, alertas=alertas, erro='', refazer_com='')
    db.evento(cod, 'processado', f'{quem}; {len(alertas)} alerta(s)')


def gerar_previa_ne(cod):
    """Prévia do NE usando este recorte + os da família que já têm recorte."""
    prod = db.produto(cod)
    fam = [c for c in db.familia(prod['familia']) if arq_recorte(c).exists()] or [cod]
    if cod not in fam:
        fam.append(cod)
    im, sel, arr = composicao.montar_ne(cod, fam, modo_ne(prod), carregar_recorte)
    p = arq_previa_ne(cod)
    p.parent.mkdir(parents=True, exist_ok=True)
    im.save(p, optimize=True)
    return sel, arr


# ------------------------------------------------------------------ decisões de quem aprova

def aprovar(cod):
    prod = db.produto(cod)
    im, _ = composicao.imagem_ecom(carregar_recorte(cod))
    erro = destino.publicar('ECOM', cod, im)
    db.atualizar_imagem(cod, status='aprovado', erro=erro)
    db.evento(cod, 'aprovado', erro)
    # o NE deste código e o de toda a família (as laterais mudam quando entra um novo)
    for c in [cod] + [x for x in db.familia(prod['familia']) if x != cod]:
        if c == cod or db.aprovados([c]):
            publicar_ne(c)


def publicar_ne(cod):
    prod = db.produto(cod)
    fam = sorted(db.aprovados(db.familia(prod['familia'])), key=db.familia(prod['familia']).index) \
        if prod['familia'] else []
    if cod not in fam:
        fam = fam + [cod] if fam else [cod]
    im, sel, arr = composicao.montar_ne(cod, fam, modo_ne(prod), carregar_recorte)
    erro = destino.publicar('NE', cod, im)
    db.salvar_ne(cod, sel, arr)
    if erro:
        db.atualizar_imagem(cod, erro=erro)
    return sel, arr


def refazer(cod, com='photoroom'):
    """Volta para a fila (na frente) e recorta de novo com o recortador escolhido."""
    db.atualizar_imagem(cod, refazer_com=com)   # antes de enfileirar, para o trabalhador já ver o pedido
    db.enfileirar([cod], prioridade=20, origem=(db.imagem(cod) or {}).get('origem') or 'site', refazer=True)
    db.evento(cod, 'refazer', com)


def rejeitar(cod, motivo=''):
    db.atualizar_imagem(cod, status='rejeitado', erro=motivo)
    db.evento(cod, 'rejeitado', motivo)


def trocar_modo_ne(cod, modo):
    db.definir_modo_ne(cod, modo if modo in ('repetir', 'sozinho') else '')
    if arq_recorte(cod).exists():
        gerar_previa_ne(cod)
    if (db.imagem(cod) or {}).get('status') == 'aprovado':
        publicar_ne(cod)


def atualizar_ne(cods):
    """Refaz a prévia (quem tem recorte) e republica o NE (quem já está aprovado)."""
    for c in dict.fromkeys(cods):
        if arq_recorte(c).exists():
            gerar_previa_ne(c)
        if (db.imagem(c) or {}).get('status') == 'aprovado':
            publicar_ne(c)


def juntar_familia(cod, outros):
    """Junta o produto (e a família dele) com outros códigos (e as famílias deles).
    Devolve os códigos que não estão no cadastro (esses ficam de fora)."""
    validos = [c for c in dict.fromkeys(outros) if c != cod and db.produto(c)]
    invalidos = [c for c in outros if not db.produto(c)]
    if not validos:
        return invalidos
    membros = []
    for c in [cod] + validos:
        membros += db.familia(db.produto(c)['familia']) or [c]
    membros = list(dict.fromkeys(membros))
    db.definir_familia(membros, 'MANUAL ' + cod)
    for c in membros:
        db.evento(c, 'familia', 'juntado com ' + ', '.join(x for x in membros if x != c))
    atualizar_ne(membros)
    return invalidos


def separar_da_familia(cod):
    """Tira o produto da família (ele passa a sair repetido ou sozinho no NE)."""
    antigos = [c for c in db.familia(db.produto(cod)['familia']) if c != cod]
    db.definir_familia([cod], 'MANUAL SEPARADO ' + cod)
    if len(antigos) == 1:   # quem sobrou sozinho também deixa de ter família
        db.definir_familia(antigos, 'MANUAL SEPARADO ' + antigos[0])
    db.evento(cod, 'familia', 'separado da família')
    atualizar_ne([cod] + antigos)


def receber_envio(cod, dados, nome_arquivo, prioridade=10):
    """Portal: alguém mandou uma foto. Vira a original e entra na frente da fila."""
    Image.open(io.BytesIO(dados)).verify()   # garante que é imagem
    ext = '.' + nome_arquivo.rsplit('.', 1)[-1].lower() if '.' in nome_arquivo else '.png'
    if ext not in EXTENSOES:
        ext = '.png'
    salvar_original(cod, dados, ext)
    db.enfileirar([cod], prioridade=prioridade, origem='portal', refazer=True)
    db.evento(cod, 'envio_portal', nome_arquivo)


# ------------------------------------------------------------------ trabalhador em segundo plano

class Trabalhador(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name='trabalhador')
        self.parar = threading.Event()
        self.atual = None

    def run(self):
        db.destravar_processando()
        while not self.parar.is_set():
            cod = db.proximo_da_fila()
            if not cod:
                self.parar.wait(2)
                continue
            self.atual = cod
            try:
                processar(cod, forcar_recorte=(db.imagem(cod) or {}).get('refazer_com') or None)
            except recorte.SemCota as e:
                db.atualizar_imagem(cod, status='fila', erro=str(e))
                self.parar.wait(60)
            except Exception as e:   # um produto com problema não pode travar a fila
                log.exception('falha em %s', cod)
                db.atualizar_imagem(cod, status='erro', erro=f'{type(e).__name__}: {e}'[:500])
            finally:
                self.atual = None
            time.sleep(0.2)

"""Estado do sistema em SQLite: produtos, fila de imagens, montagens do NE e cota."""
import json
import sqlite3
import threading
import time
from contextlib import contextmanager

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS produtos (
    cod TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    ean TEXT DEFAULT '',
    familia TEXT DEFAULT '',          -- chave da família ('' = sem família)
    modo_ne TEXT DEFAULT ''           -- '' = automático, 'repetir' ou 'sozinho' (escolha de quem aprova)
);
CREATE INDEX IF NOT EXISTS ix_prod_fam ON produtos(familia);

CREATE TABLE IF NOT EXISTS imagens (
    cod TEXT PRIMARY KEY REFERENCES produtos(cod),
    status TEXT NOT NULL,             -- fila | processando | revisar | aprovado | rejeitado | erro | sem_foto
    origem TEXT DEFAULT '',           -- site | portal
    url_origem TEXT DEFAULT '',
    recorte_por TEXT DEFAULT '',      -- birefnet | photoroom
    refazer_com TEXT DEFAULT '',      -- pedido de quem aprova: refazer com birefnet/photoroom
    alertas TEXT DEFAULT '[]',        -- lista JSON de textos
    erro TEXT DEFAULT '',
    prioridade INTEGER DEFAULT 0,
    atualizado REAL
);
CREATE INDEX IF NOT EXISTS ix_img_status ON imagens(status, prioridade DESC, atualizado);

CREATE TABLE IF NOT EXISTS ne (
    cod TEXT PRIMARY KEY REFERENCES produtos(cod),
    composicao TEXT DEFAULT '[]',     -- códigos usados, na ordem
    arranjo TEXT DEFAULT '',
    atualizado REAL
);

CREATE TABLE IF NOT EXISTS cota (
    mes TEXT PRIMARY KEY,             -- AAAA-MM
    usados INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quando REAL, cod TEXT, acao TEXT, detalhe TEXT
);
"""

_trava = threading.RLock()


def conectar():
    con = sqlite3.connect(config.BANCO, check_same_thread=False, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA journal_mode=WAL')
    return con


_con = None


def con():
    global _con
    if _con is None:
        config.preparar_pastas()
        _con = conectar()
        _con.executescript(ESQUEMA)
    return _con


def reiniciar_conexao():
    """Usado nos testes, ao trocar de pasta de dados."""
    global _con
    if _con is not None:
        _con.close()
    _con = None


@contextmanager
def transacao():
    with _trava:
        c = con()
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def consulta(sql, *args):
    with _trava:
        return con().execute(sql, args).fetchall()


def um(sql, *args):
    with _trava:
        return con().execute(sql, args).fetchone()


def evento(cod, acao, detalhe=''):
    with transacao() as c:
        c.execute('INSERT INTO eventos(quando,cod,acao,detalhe) VALUES (?,?,?,?)',
                  (time.time(), cod, acao, detalhe))


# ---- produtos ----

def salvar_produtos(linhas):
    """linhas: iterável de (cod, nome, ean, familia). Não apaga o modo_ne já escolhido nem as
    famílias ajustadas à mão (chave começando com MANUAL)."""
    with transacao() as c:
        c.executemany(
            'INSERT INTO produtos(cod,nome,ean,familia) VALUES (?,?,?,?) '
            'ON CONFLICT(cod) DO UPDATE SET nome=excluded.nome, ean=excluded.ean, '
            "familia=CASE WHEN produtos.familia LIKE 'MANUAL%' THEN produtos.familia ELSE excluded.familia END",
            list(linhas))


def produto(cod):
    return um('SELECT * FROM produtos WHERE cod=?', cod)


def familia(chave):
    if not chave:
        return []
    return [r['cod'] for r in consulta('SELECT cod FROM produtos WHERE familia=? ORDER BY nome, cod', chave)]


def definir_modo_ne(cod, modo):
    with transacao() as c:
        c.execute('UPDATE produtos SET modo_ne=? WHERE cod=?', (modo, cod))


def definir_familia(cods, chave):
    with transacao() as c:
        c.executemany('UPDATE produtos SET familia=? WHERE cod=?', [(chave, x) for x in cods])


# ---- fila de imagens ----

def enfileirar(cods, prioridade=0, origem='site', refazer=False):
    agora = time.time()
    with transacao() as c:
        for cod in cods:
            atual = c.execute('SELECT status FROM imagens WHERE cod=?', (cod,)).fetchone()
            if atual and not refazer and atual['status'] in ('aprovado', 'revisar', 'processando'):
                continue
            c.execute(
                'INSERT INTO imagens(cod,status,origem,prioridade,atualizado,alertas,erro) VALUES (?,?,?,?,?,?,?) '
                "ON CONFLICT(cod) DO UPDATE SET status='fila', origem=excluded.origem, "
                'prioridade=excluded.prioridade, atualizado=excluded.atualizado, alertas=excluded.alertas, erro=excluded.erro',
                (cod, 'fila', origem, prioridade, agora, '[]', ''))


def proximo_da_fila():
    with transacao() as c:
        r = c.execute("SELECT cod FROM imagens WHERE status='fila' ORDER BY prioridade DESC, atualizado LIMIT 1").fetchone()
        if not r:
            return None
        c.execute("UPDATE imagens SET status='processando', atualizado=? WHERE cod=?", (time.time(), r['cod']))
        return r['cod']


def atualizar_imagem(cod, **campos):
    if 'alertas' in campos and not isinstance(campos['alertas'], str):
        campos['alertas'] = json.dumps(campos['alertas'], ensure_ascii=False)
    campos['atualizado'] = time.time()
    sets = ', '.join(f'{k}=?' for k in campos)
    with transacao() as c:
        c.execute(f'UPDATE imagens SET {sets} WHERE cod=?', (*campos.values(), cod))


def imagem(cod):
    r = um('SELECT * FROM imagens WHERE cod=?', cod)
    return _img(r) if r else None


def _img(r):
    d = dict(r)
    d['alertas'] = json.loads(d.get('alertas') or '[]')
    return d


def imagens_por_status(status, limite=60, deslocamento=0):
    rs = consulta(
        'SELECT i.*, p.nome, p.familia, p.modo_ne FROM imagens i JOIN produtos p USING(cod) '
        'WHERE i.status=? ORDER BY i.prioridade DESC, i.atualizado LIMIT ? OFFSET ?',
        status, limite, deslocamento)
    return [_img(r) for r in rs]


def contagem_por_status():
    return {r['status']: r['n'] for r in consulta('SELECT status, COUNT(*) n FROM imagens GROUP BY status')}


def aprovados(cods):
    if not cods:
        return set()
    marcas = ','.join('?' * len(cods))
    return {r['cod'] for r in consulta(
        f"SELECT cod FROM imagens WHERE status='aprovado' AND cod IN ({marcas})", *cods)}


def destravar_processando():
    """Se o sistema caiu no meio de um item, ele volta para a fila."""
    with transacao() as c:
        c.execute("UPDATE imagens SET status='fila' WHERE status='processando'")


# ---- NE ----

def salvar_ne(cod, composicao, arranjo):
    with transacao() as c:
        c.execute('INSERT INTO ne(cod,composicao,arranjo,atualizado) VALUES (?,?,?,?) '
                  'ON CONFLICT(cod) DO UPDATE SET composicao=excluded.composicao, arranjo=excluded.arranjo, '
                  'atualizado=excluded.atualizado',
                  (cod, json.dumps(composicao), arranjo, time.time()))


def ne(cod):
    r = um('SELECT * FROM ne WHERE cod=?', cod)
    if not r:
        return None
    d = dict(r)
    d['composicao'] = json.loads(d['composicao'])
    return d


# ---- cota da Photoroom ----

def mes_atual():
    return time.strftime('%Y-%m')


def cota_usada(mes=None):
    r = um('SELECT usados FROM cota WHERE mes=?', mes or mes_atual())
    return r['usados'] if r else 0


def gastar_cota(n=1):
    with transacao() as c:
        c.execute('INSERT INTO cota(mes,usados) VALUES (?,?) ON CONFLICT(mes) DO UPDATE SET usados=usados+?',
                  (mes_atual(), n, n))

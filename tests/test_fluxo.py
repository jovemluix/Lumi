from fastapi.testclient import TestClient
from PIL import Image

from app import db, destino, pipeline
from tests.conftest import foto


def cadastrar(tmp_path):
    from app import catalogo
    csv = tmp_path / 'cad.csv'
    csv.write_text('Cod. produto;Produto;EAN\n'
                   '1770;DT LIQ LIMPOL 500ML COCO;1\n1787;DT LIQ LIMPOL 500ML CRISTAL;2\n'
                   '1772;DT LIQ LIMPOL 500ML LIM;3\n5000;SALSICHA REZENDE 5KG;4\n', encoding='utf-8')
    catalogo.importar(csv)


def test_envio_processa_aprova_e_monta_familia(ambiente):
    cadastrar(ambiente)
    cores = {'1770': (240, 230, 200), '1787': (180, 190, 230), '1772': (40, 160, 60)}
    for cod, cor in cores.items():
        pipeline.receber_envio(cod, foto(cor, 250, 900), f'{cod}.png')
    while (cod := db.proximo_da_fila()):
        pipeline.processar(cod)
    assert {i['cod'] for i in db.imagens_por_status('revisar')} == set(cores)

    pipeline.aprovar('1770')
    assert destino.caminho('ECOM', '1770').exists()
    ne = Image.open(destino.caminho('NE', '1770'))
    assert ne.width / ne.height <= 1.05
    # só ele aprovado ainda: o NE repete o próprio produto até as outras fragrâncias saírem
    assert db.ne('1770')['composicao'] == ['1770', '1770', '1770']
    pipeline.aprovar('1787')
    pipeline.aprovar('1772')
    # depois de todos aprovados, o NE do 1770 tem as 3 fragrâncias e ele no meio
    assert sorted(db.ne('1770')['composicao']) == ['1770', '1772', '1787']
    assert db.ne('1770')['composicao'][1] == '1770'


def test_produto_grande_fica_sozinho(ambiente):
    cadastrar(ambiente)
    pipeline.receber_envio('5000', foto((200, 80, 40), 700, 700), '5000.jpg')
    pipeline.processar(db.proximo_da_fila())
    pipeline.aprovar('5000')
    assert db.ne('5000')['composicao'] == ['5000']
    pipeline.trocar_modo_ne('5000', 'repetir')
    assert db.ne('5000')['composicao'] == ['5000', '5000']


def test_sem_foto_nos_sites(ambiente, monkeypatch):
    cadastrar(ambiente)
    monkeypatch.setattr(pipeline.fontes, 'buscar_vtex', lambda cod: None)
    db.enfileirar(['1770'])
    pipeline.processar(db.proximo_da_fila())
    assert db.imagem('1770')['status'] == 'sem_foto'


def test_alerta_de_objeto_solto(ambiente):
    cadastrar(ambiente)
    im = Image.new('RGB', (1000, 1000), 'white')
    im.paste(Image.new('RGB', (250, 900), (90, 20, 30)), (300, 50))
    im.paste(Image.new('RGB', (120, 80), (20, 40, 160)), (800, 60))   # "bandeirinha"
    import io
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    pipeline.receber_envio('1770', buf.getvalue(), '1770.png')
    pipeline.processar(db.proximo_da_fila())
    assert any('solto' in a for a in db.imagem('1770')['alertas'])


def test_telas_abrem(ambiente):
    cadastrar(ambiente)
    from app.web import app
    with TestClient(app) as c:
        assert c.get('/').status_code == 200
        r = c.post('/enviar', files=[('arquivos', ('1770.png', foto((10, 200, 10)), 'image/png'))])
        assert r.status_code == 200 and '1770' in r.text
        pipeline.processar(db.proximo_da_fila())
        assert c.get('/lista/revisar').status_code == 200
        assert c.get('/produto/1770').status_code == 200
        assert c.get('/img/recorte/1770').status_code == 200
        c.post('/acao/1770', data={'acao': 'aprovar'})
        assert db.imagem('1770')['status'] == 'aprovado'
        assert c.get('/lista/aprovado').status_code == 200
        assert c.get('/img/ne/1770').status_code == 200


def test_vidro_vai_para_photoroom_no_auto(ambiente, monkeypatch):
    from app import config, recorte
    from tests.conftest import recorte_falso
    import io
    from PIL import Image
    cadastrar(ambiente)
    monkeypatch.setattr(config, 'RECORTE', 'auto')
    monkeypatch.setattr(config, 'PHOTOROOM_API_KEY', 'x')
    chamadas = []

    def photoroom_falso(dados, nome='x'):
        chamadas.append(nome)
        db.gastar_cota()
        return recorte_falso(Image.open(io.BytesIO(dados)))
    monkeypatch.setattr(recorte, 'recortar_photoroom', photoroom_falso)
    pipeline.receber_envio('1770', foto((240, 230, 200), 250, 900), '1770.png')   # detergente: transparente
    pipeline.processar(db.proximo_da_fila())
    assert db.imagem('1770')['recorte_por'] == 'photoroom' and db.cota_usada() == 1
    monkeypatch.setattr(config, 'COTA_PHOTOROOM_MES', 1)                         # cota acabou
    pipeline.receber_envio('1787', foto((180, 190, 230), 250, 900), '1787.png')
    pipeline.processar(db.proximo_da_fila())
    assert db.imagem('1787')['recorte_por'] == 'birefnet'


def test_senha_opcional(ambiente, monkeypatch):
    from app import config
    from app.web import app
    monkeypatch.setattr(config, 'LUMI_SENHA', 'segredo')
    with TestClient(app) as c:
        assert c.get('/').status_code == 401
        assert c.get('/', auth=('lumi', 'errada')).status_code == 401
        assert c.get('/', auth=('lumi', 'segredo')).status_code == 200


def test_imagem_ja_recortada_nao_passa_no_recorte(ambiente, monkeypatch):
    import io
    from PIL import Image
    from app import recorte
    chamadas = []
    monkeypatch.setattr(recorte, 'recortar_birefnet', lambda im: chamadas.append(1) or im)
    im = Image.new('RGBA', (600, 1000), (0, 0, 0, 0))
    im.paste(Image.new('RGBA', (400, 900), (200, 30, 30, 255)), (100, 50))
    buf = io.BytesIO(); im.save(buf, 'PNG')
    out, quem, _ = recorte.recortar(buf.getvalue())
    assert quem == 'ja_recortada' and not chamadas and out.size == (600, 1000)
    # pedir para refazer força o recorte
    _, quem, _ = recorte.recortar(buf.getvalue(), modo='birefnet')
    assert quem == 'birefnet' and chamadas
    # foto comum (sem transparência) continua indo para o recorte
    buf2 = io.BytesIO(); im.convert('RGB').save(buf2, 'JPEG')
    assert not recorte.ja_recortada(Image.open(buf2))


def test_juntar_e_separar_familia(ambiente, tmp_path):
    from app import catalogo, db, pipeline
    csv = tmp_path / 'cad.csv'
    csv.write_text('Cod. produto;Produto;EAN\n'
                   '1;DESOD BOM AR AW LED REF 16ML LAV&GERANIO;1\n'
                   '2;DESOD BOM AR ELET REF 16ML LIRIO BCO/ALGO;2\n'
                   '3;DESOD BOM AR ELET REF 16ML FRAMB/JASMIM;3\n', encoding='utf-8')
    catalogo.importar(str(csv))
    assert db.familia(db.produto('1')['familia']) == []          # nome diferente: sem família
    assert pipeline.juntar_familia('1', ['2', '999']) == ['999']  # 999 não existe
    assert sorted(db.familia(db.produto('1')['familia'])) == ['1', '2', '3']   # trouxe a família do 2
    catalogo.importar(str(csv))                                    # reimportar não desfaz
    assert sorted(db.familia(db.produto('3')['familia'])) == ['1', '2', '3']
    pipeline.separar_da_familia('3')
    assert sorted(db.familia(db.produto('1')['familia'])) == ['1', '2']
    assert db.familia(db.produto('3')['familia']) == ['3']
    pipeline.separar_da_familia('2')                               # sobrou 1: ninguém tem família
    assert db.familia(db.produto('1')['familia']) == ['1']


def test_tela_juntar(ambiente, tmp_path):
    from app import catalogo, db
    from app.web import app
    csv = tmp_path / 'cad.csv'
    csv.write_text('Cod. produto;Produto;EAN\n1;PRODUTO A 1KG;1\n2;OUTRO B 2KG;2\n', encoding='utf-8')
    catalogo.importar(str(csv))
    with TestClient(app) as c:
        assert 'Juntar com os códigos' in c.get('/produto/1').text
        r = c.post('/acao/1', data={'acao': 'juntar', 'codigos': '2'}, follow_redirects=False)
        assert r.status_code == 303
        assert sorted(db.familia(db.produto('1')['familia'])) == ['1', '2']
        r = c.post('/acao/1', data={'acao': 'juntar', 'codigos': '77'}, follow_redirects=True)
        assert 'Fora do cadastro: 77' in r.text


def test_alerta_quando_recorte_pega_so_parte_do_produto():
    from PIL import Image
    from app import recorte
    foto = Image.new('RGB', (1000, 1000), 'white')
    foto.paste(Image.new('RGB', (800, 600), (200, 30, 30)), (100, 200))   # pacote grande
    rec = Image.new('RGBA', (1000, 1000), (0, 0, 0, 0))
    rec.paste(Image.new('RGBA', (200, 300, ), (250, 220, 200, 255)), (400, 350))   # só o "bebê"
    assert recorte.perdeu_parte(foto, rec)
    inteiro = Image.new('RGBA', (1000, 1000), (0, 0, 0, 0))
    inteiro.paste(Image.new('RGBA', (800, 600), (200, 30, 30, 255)), (100, 200))
    assert not recorte.perdeu_parte(foto, inteiro)

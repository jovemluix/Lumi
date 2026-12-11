from app import catalogo


def test_familia_variacao_depois_do_tamanho():
    prods = [('1770', 'DT LIQ LIMPOL 500ML COCO'), ('1787', 'DT LIQ LIMPOL 500ML CRISTAL'),
             ('1772', 'DT LIQ LIMPOL 500ML LIM'), ('249279', 'DT GEL LIMPOL 400G CRISTAL'),
             ('249281', 'DT GEL LIMPOL 400G NEUTRO'), ('109728', 'DT TB LIMPOL 500G MAQ LAVAR')]
    fam = catalogo.descobrir_familias(prods)
    assert fam['1770'] == fam['1787'] == fam['1772']
    assert fam['249279'] == fam['249281'] != fam['1770']
    assert '109728' not in fam            # sozinho, sem família


def test_familia_variacao_antes_do_tamanho():
    prods = [('1', 'SAB NIVEA LAVANDA 85G'), ('2', 'SAB NIVEA ERVA DOCE 85G'),
             ('3', 'SAB NIVEA COCO 85G'), ('4', 'SAB NIVEA COCO 150G')]
    fam = catalogo.descobrir_familias(prods)
    assert fam['1'] == fam['3']
    assert '4' not in fam                  # outro tamanho não entra na família


def test_tamanho_diferente_nao_e_familia():
    fam = catalogo.descobrir_familias([('1', 'DT LIQ LIMPOL 500ML COCO'), ('2', 'DT LIQ LIMPOL 5L COCO')])
    assert fam == {}


def test_modo_ne_automatico():
    assert catalogo.modo_ne_automatico('DT LIQ LIMPOL 500ML COCO') == 'repetir'
    assert catalogo.modo_ne_automatico('SALSICHA REZENDE HOT DOG 5KG') == 'sozinho'
    assert catalogo.modo_ne_automatico('CHALEIRA ELET ELGIN 2L') == 'sozinho'
    assert catalogo.modo_ne_automatico('PANELA ARROZ ELET ELGIN 5X') == 'sozinho'
    assert catalogo.modo_ne_automatico('CERA LUXCAR CARNAUBA 200G') == 'sozinho'
    assert catalogo.modo_ne_automatico('AGUA MIN CRYSTAL 1,5L') == 'repetir'


def test_ler_csv(tmp_path):
    p = tmp_path / 'c.csv'
    p.write_text('Cod. produto;Produto;Escrita Publicitária;EAN\n1770;DT LIQ LIMPOL 500ML COCO;;789\n;;;\n',
                 encoding='utf-8')
    assert list(catalogo.ler_csv(p)) == [('1770', 'DT LIQ LIMPOL 500ML COCO', '789')]


def test_embalagem_dificil():
    assert catalogo.embalagem_dificil('TEQUILA 1800 750ML BLANC ESS T40%')
    assert catalogo.embalagem_dificil('VINHO FRA J DE VILLEBOIS 750ML PINOT NOIT')
    assert catalogo.embalagem_dificil('DT LIQ LIMPOL 500ML COCO')
    assert not catalogo.embalagem_dificil('SABAO BAR YPE PERF 180G GLIC COCO')


def test_le_arquivo_env(tmp_path, monkeypatch):
    from app import config
    (tmp_path / '.env').write_text('# comentario\nLUMI_TESTE_A=um\nLUMI_TESTE_B=\nLUMI_TESTE_C="tres"\n', encoding='utf-8')
    monkeypatch.setenv('LUMI_TESTE_C', 'ja_definida')
    monkeypatch.delenv('LUMI_TESTE_A', raising=False)
    monkeypatch.delenv('LUMI_TESTE_B', raising=False)
    config._ler_arquivo_env(tmp_path / '.env')
    import os
    assert os.environ['LUMI_TESTE_A'] == 'um'
    assert 'LUMI_TESTE_B' not in os.environ
    assert os.environ['LUMI_TESTE_C'] == 'ja_definida'
    monkeypatch.delenv('LUMI_TESTE_A')

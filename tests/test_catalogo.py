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


def test_leve_pague_como_tamanho():
    from app import catalogo
    assert catalogo.tamanho('INSET AERO SBP L450P300ML MULTI CITRON*')[4] == 'L450P300ML'
    assert catalogo.tamanho('INSET AERO SBP LV450MLPG300ML ANTI AEDES')[4] == 'L450P300ML'
    assert catalogo.tamanho('DESOD BOM AR AERO LV.450 PG.360ML LAV')[4] == 'L450P360ML'
    assert catalogo.tamanho('DESOD BOM AR REF 12ML L3P2UN LAV')[4] == '12ML'   # quantidade não é tamanho
    fam = catalogo.descobrir_familias([
        ('6099', 'INSET AERO SBP L450P300ML MULTI CITRON*'),
        ('6100', 'INSET AERO SBP L450P300ML MULTI INSET*'),
        ('153069', 'INSET AERO SBP LV450MLPG300ML ANTI AEDES'),
        ('94401', 'INSET AERO SBP 380ML MULTI INSET *'),
    ])
    assert fam['6099'] == fam['6100'] == fam['153069'] and '94401' not in fam


def test_kit_com_varias_unidades_fica_em_outra_familia():
    from app import catalogo
    fam = catalogo.descobrir_familias([
        ('1', 'DESOD BOM AR ELET REF 16ML FRAMB/JASMIM'),
        ('2', 'DESOD BOM AR ELET REF 16ML LIRIO BCO/ALGO'),
        ('3', 'DESOD BOM AR ELET REF 16ML 2UN EMB ECON JARD ROSAS'),
        ('4', 'DESOD BOM AR ELET REF 16ML 2UN LIRIO BCO/ALGOD'),
    ])
    assert fam['1'] == fam['2'] and fam['3'] == fam['4'] and fam['1'] != fam['3']


def test_so_cera_automotiva_fica_sozinha():
    from app import catalogo
    assert catalogo.modo_ne_automatico('CERA AUTOM LUXCAR 200G') == 'sozinho'
    assert catalogo.modo_ne_automatico('CERA LIQ POLIF BRIL MAX SH 500ML INCOLOR') == 'repetir'
    assert catalogo.modo_ne_automatico('CERA FINALIZ MURIEL 70G') == 'repetir'


def test_eletro_abreviado_fica_sozinho():
    from app import catalogo
    assert catalogo.modo_ne_automatico('BATED ELGIN 127V 500W INOX SILVER') == 'sozinho'
    assert catalogo.modo_ne_automatico('CHURRASQ ELET MONDIAL 127V 60HZ') == 'sozinho'
    assert catalogo.modo_ne_automatico('SAB LIQUID LUX 250ML') == 'repetir'


def test_masculino_e_feminino_ficam_em_familias_separadas():
    from app.catalogo import descobrir_familias
    fam = descobrir_familias([('1', 'DA REXONA 200ML MASC INVISIBLE'), ('2', 'DA REXONA 200ML MASC ANTIBAC'),
                              ('3', 'DA REXONA 200ML FEM COTTON DRY'), ('4', 'DA REXONA 200ML FEM INVISIBLE')])
    assert fam['1'] == fam['2'] and fam['3'] == fam['4'] and fam['1'] != fam['3']


def test_ar_condicionado_fica_sozinho():
    from app.catalogo import modo_ne_automatico
    assert modo_ne_automatico('AR COND SPLIT PHILC 12000BTUS WIFII INT + EXT') == 'sozinho'
    assert modo_ne_automatico('ARROZ TIO JOAO 1KG') == 'repetir'

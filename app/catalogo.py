"""Leitura do cadastro, descoberta de famílias e regra de 'repetir ou sozinho' no NE."""
import csv
import re
from collections import defaultdict

# Tamanho no nome: 500ML, 400G, 1,5L, 5KG, 12UN...
RE_TAMANHO = re.compile(r'(?<![A-Z0-9])(\d+(?:[.,]\d+)?)\s?(KG|G|GR|ML|L|LT|UN|UND|M|CM|MM|W|V)(?![A-Z])')
# Promoção "leve X pague Y" no lugar do tamanho: L450P300ML, LV450MLPG300ML, LV.450 PG.360ML, LEVE 500ML PAGUE 400ML.
# Quantidade (L3P2UN) não é tamanho e fica de fora.
_NUM = r'(\d+(?:[.,]\d+)?)'
RE_LEVE_PAGUE = re.compile(r'(?<![A-Z0-9])(?:LEVE|LV|L)\.?\s?' + _NUM + r'\s?(?:KG|GR|ML|LT|G|L)?\s?'
                           r'(?:PAGUE|PG|P)\.?\s?' + _NUM + r'\s?(KG|GR|ML|LT|G|L)(?![A-Z])')

# Palavras que indicam produto que aparece SOZINHO no NE (eletro, utilidades, automotivo...).
# Cera só a automotiva (cera de chão, de cabelo ou depilatória segue a regra normal).
PALAVRAS_SOZINHO = {
    'PANELA', 'CHALEIRA', 'LIQUIDIFICADOR', 'LIQUIDIF', 'VENTILADOR', 'VENT', 'FERRO', 'CAFETEIRA',
    'SANDUICHEIRA', 'TORRADEIRA', 'BATEDEIRA', 'MIXER', 'FRITADEIRA', 'AIRFRYER', 'MICROONDAS',
    'FORNO', 'GRILL', 'ASPIRADOR', 'SECADOR', 'CHAPINHA', 'PROCESSADOR', 'ESPREMEDOR', 'BEBEDOURO',
    'CERA AUTO', 'CERA LUXCAR', 'SINTETICA AUTO', 'ESCADA', 'BICICLETA', 'TV', 'TELEVISOR', 'GELADEIRA', 'FOGAO', 'COOLER', 'CAIXA TERMICA',
    'SPLIT', 'CLIMATIZADOR', 'AQUECEDOR', 'FREEZER', 'LAVADORA', 'LAVA E SECA',
}
# Abreviações do cadastro que só valem como primeira palavra (BATED = batedeira, CHURRASQ...).
INICIO_SOZINHO = {'AR', 'BATED', 'CHURRASQ', 'CHURRASQUEIRA', 'PIPOQUEIRA', 'LIQUID', 'MICRO'}
# Embalagens de vidro/transparentes: o recorte grátis erra mais nelas (tampa e borda do vidro).
PALAVRAS_VIDRO = {
    'VINHO', 'ESPUMANTE', 'CHAMPAGNE', 'TEQUILA', 'VODKA', 'WHISKY', 'WHISKEY', 'GIN', 'RUM', 'LICOR',
    'CACHACA', 'CONHAQUE', 'VERMUTE', 'SAKE', 'AZEITE', 'VINAGRE', 'CONSERVA', 'PALMITO', 'AZEITONA',
    'VIDRO', 'LONG', 'GARRAFA', 'COPO', 'TACA', 'JARRA', 'AGUA', 'DETERGENTE', 'DT',
}

LIMITE_SOZINHO = {'KG': 5, 'L': 5, 'LT': 5, 'G': 5000, 'GR': 5000, 'ML': 5000}


def normalizar(nome):
    nome = nome.upper().replace('Ç', 'C').replace('Ã', 'A').replace('Õ', 'O')
    for a, b in zip('ÁÀÂÉÊÍÓÔÚÜ', 'AAAEEIOOUU'):
        nome = nome.replace(a, b)
    return re.sub(r'\s+', ' ', nome).strip()


def tamanho(nome):
    """Devolve (valor, unidade, início, fim, texto) do tamanho no nome, ou None.
    texto é a forma padronizada, para escritas diferentes do mesmo tamanho caírem na mesma família
    (L450P300ML e LV450MLPG300ML viram L450P300ML). No leve/pague, valor é o que se paga."""
    n = normalizar(nome)
    achados = []
    m = RE_TAMANHO.search(n)
    if m:
        achados.append((m.start(), float(m.group(1).replace(',', '.')), m.group(2), m.end(),
                        f'{m.group(1)}{m.group(2)}'))
    m = RE_LEVE_PAGUE.search(n)
    if m:
        achados.append((m.start(), float(m.group(2).replace(',', '.')), m.group(3), m.end(),
                        f'L{m.group(1)}P{m.group(2)}{m.group(3)}'))
    if not achados:
        return None
    ini, valor, unidade, fim, texto = min(achados)
    return valor, unidade, ini, fim, texto


GENEROS = {'MASC': {'MASC', 'MASCULINO', 'MEN', 'HOMEM'},
           'FEM': {'FEM', 'FEMININO', 'WOMEN', 'MULHER'},
           'INF': {'INF', 'INFANTIL', 'KIDS', 'BABY'}}


def chaves_familia(nome):
    """Duas chaves candidatas.
    A: tudo até o tamanho (a variação vem depois: 'DT LIQ LIMPOL 500ML COCO').
    B: tudo antes do tamanho menos a última palavra + tamanho (variação antes: 'SAB NIVEA LAVANDA 85G')."""
    n = normalizar(nome)
    t = tamanho(n)
    if not t:
        return None, None
    _, _, ini, fim, tam = t
    antes, depois = n[:ini].strip(), n[fim:].strip()
    # kit com várias unidades (2UN, L3P2UN) é outro produto: fica numa família separada da unidade
    kit = re.match(r'(?:L\d+P\d+UN|\d+\s?UN[D]?)\b', depois)
    if kit:
        tam, depois = f'{tam} {kit.group(0).replace(" ", "")}', depois[kit.end():].strip()
    # masculino, feminino e infantil não se misturam no mesmo NE (desodorante, shampoo...)
    genero = next((g for g, ps in GENEROS.items() if set(depois.split()) & ps), None)
    if genero and not (set(antes.split()) & GENEROS[genero]):
        tam = f'{tam} {genero}'
    a = f'{antes} {tam}' if depois else None
    toks = antes.split()
    b = f"{' '.join(toks[:-1])} {tam}" if len(toks) >= 3 and not depois else None
    return a, b


def descobrir_familias(produtos):
    """produtos: lista de (cod, nome). Devolve {cod: chave_familia} só para quem tem família (2+)."""
    grupos_a, grupos_b = defaultdict(list), defaultdict(list)
    for cod, nome in produtos:
        a, b = chaves_familia(nome)
        if a:
            grupos_a[a].append(cod)
        elif b:
            grupos_b[b].append(cod)
    fam = {}
    for grupos in (grupos_a, grupos_b):
        for chave, cods in grupos.items():
            if 2 <= len(cods) <= 30:      # grupos enormes costumam ser falso positivo
                for c in cods:
                    fam[c] = chave
    return fam


def modo_ne_automatico(nome):
    """'sozinho' para produto grande/eletro; 'repetir' para o resto."""
    n = normalizar(nome)
    palavras = set(n.split())
    if n.split()[:1] and n.split()[0] in INICIO_SOZINHO:
        return 'sozinho'
    if palavras & PALAVRAS_SOZINHO or any(p in n for p in PALAVRAS_SOZINHO if ' ' in p):
        return 'sozinho'
    t = tamanho(n)
    if t:
        valor, unidade = t[0], t[1]
        if unidade in LIMITE_SOZINHO and valor >= LIMITE_SOZINHO[unidade]:
            return 'sozinho'
    return 'repetir'


def embalagem_dificil(nome):
    """Vidro ou plástico transparente pelo nome: no modo auto vai direto para o recorte pago."""
    return bool(set(normalizar(nome).split()) & PALAVRAS_VIDRO)


def ler_csv(caminho):
    """CSV com colunas: Cod. produto, Produto, Escrita Publicitária (opcional), EAN.
    Aceita ; ou , como separador (exportação do Excel ou do Google Planilhas)."""
    with open(caminho, newline='', encoding='utf-8-sig') as f:
        amostra = f.read(4096)
        f.seek(0)
        sep = ';' if amostra.count(';') > amostra.count(',') else ','
        leitor = csv.reader(f, delimiter=sep)
        cab = [normalizar(c) for c in next(leitor)]

        def col(nome, evitar=None):
            for i, c in enumerate(cab):       # primeiro o nome exato, depois quem contém
                if c == nome:
                    return i
            for i, c in enumerate(cab):
                if nome in c and not (evitar and evitar in c):
                    return i
            return None
        i_cod, i_nome, i_ean = col('COD'), col('PRODUTO', evitar='COD'), col('EAN')
        if i_cod is None or i_nome is None:
            raise ValueError('O CSV precisa das colunas "Cod. produto" e "Produto".')
        for linha in leitor:
            if len(linha) <= max(i_cod, i_nome):
                continue
            cod, nome = linha[i_cod].strip(), linha[i_nome].strip()
            if not cod or not nome:
                continue
            ean = linha[i_ean].strip() if i_ean is not None and i_ean < len(linha) else ''
            yield cod, nome, ean


def importar(caminho):
    from . import db
    prods = list(ler_csv(caminho))
    fam = descobrir_familias([(c, n) for c, n, _ in prods])
    db.salvar_produtos((c, n, e, fam.get(c, '')) for c, n, e in prods)
    return len(prods), len(set(fam.values()))

"""Configuração lida de variáveis de ambiente (ver .env.exemplo)."""
import os
from pathlib import Path


def _ler_arquivo_env(caminho='.env'):
    """Lê o .env da pasta atual (quando roda sem Docker). Variáveis já definidas têm prioridade."""
    arq = Path(caminho)
    if not arq.is_file():
        return
    for linha in arq.read_text(encoding='utf-8-sig').splitlines():
        linha = linha.strip()
        if not linha or linha.startswith('#') or '=' not in linha:
            continue
        nome, valor = linha.split('=', 1)
        valor = valor.strip().strip('"').strip("'")
        if valor:
            os.environ.setdefault(nome.strip(), valor)


if os.getenv('LUMI_SEM_ARQUIVO_ENV') != '1':
    _ler_arquivo_env()


def _env(nome, padrao=''):
    return os.getenv(nome, padrao).strip()


DADOS = Path(_env('DADOS_DIR', 'dados')).resolve()
BANCO = DADOS / 'banco.sqlite3'
PASTA_ORIGINAIS = DADOS / 'originais'
PASTA_RECORTES = DADOS / 'recortes'
PASTA_SAIDA = DADOS / 'saida'          # saida/ECOM/{cod}.png e saida/NE/{cod}.png

# Recorte: birefnet (grátis, roda aqui), photoroom (pago, API) ou auto
# (auto = grátis primeiro; se a checagem achar suspeito e houver cota, refaz na Photoroom).
RECORTE = _env('RECORTE', 'auto')
MODELO_BIREFNET = Path(_env('MODELO_BIREFNET', 'modelos/birefnet-general.onnx'))
PHOTOROOM_API_KEY = _env('PHOTOROOM_API_KEY')
PHOTOROOM_URL = _env('PHOTOROOM_URL', 'https://sdk.photoroom.com/v1/segment')
COTA_PHOTOROOM_MES = int(_env('COTA_PHOTOROOM_MES', '2000'))

# Checagem por IA (opcional): compara a foto com o nome do produto.
ANTHROPIC_API_KEY = _env('ANTHROPIC_API_KEY')
MODELO_IA = _env('MODELO_IA', 'claude-opus-5-5')

# Lojas VTEX usadas como fonte das fotos (busca pelo código interno = RefId).
LOJAS = [s for s in _env('LOJAS', 'www.supernovaera.com.br,www.patiogourmet.com.br').split(',') if s]

# Destino das imagens aprovadas: pasta (só grava em saida/) ou novaerasync (API "imagens").
DESTINO = _env('DESTINO', 'pasta')
NOVAERASYNC_URL = _env('NOVAERASYNC_URL')        # ex.: https://<projeto>.supabase.co/functions/v1/imagens
NOVAERASYNC_API_KEY = _env('NOVAERASYNC_API_KEY')

# Senha da tela (opcional). Com LUMI_SENHA preenchida, o navegador pede usuário e senha.
LUMI_USUARIO = _env('LUMI_USUARIO', 'lumi')
LUMI_SENHA = _env('LUMI_SENHA')

MIN_LADO = 1000          # lado maior mínimo da imagem final, em pixels
ALTURA_NE = 1600         # altura de referência das montagens do NE


def preparar_pastas():
    for p in (DADOS, PASTA_ORIGINAIS, PASTA_RECORTES, PASTA_SAIDA / 'ECOM', PASTA_SAIDA / 'NE'):
        p.mkdir(parents=True, exist_ok=True)

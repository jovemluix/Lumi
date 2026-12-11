import io
import os

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault('TRABALHADOR', '0')
os.environ.setdefault('LUMI_SEM_ARQUIVO_ENV', '1')


def foto(cor, w=400, h=900, tela=(1000, 1000)):
    """Foto de produto falsa: retângulo colorido sobre fundo branco."""
    im = Image.new('RGB', tela, 'white')
    x0, y0 = (tela[0] - w) // 2, (tela[1] - h) // 2
    im.paste(Image.new('RGB', (w, h), cor), (x0, y0))
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    return buf.getvalue()


def recorte_falso(im):
    """No lugar do BiRefNet: tudo que não é branco é produto."""
    rgb = np.asarray(im.convert('RGB')).astype(int)
    alfa = ((rgb < 240).any(axis=2) * 255).astype(np.uint8)
    out = im.convert('RGBA')
    out.putalpha(Image.fromarray(alfa))
    return out


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    from app import config, db, recorte
    monkeypatch.setattr(config, 'DADOS', tmp_path)
    monkeypatch.setattr(config, 'BANCO', tmp_path / 'banco.sqlite3')
    monkeypatch.setattr(config, 'PASTA_ORIGINAIS', tmp_path / 'originais')
    monkeypatch.setattr(config, 'PASTA_RECORTES', tmp_path / 'recortes')
    monkeypatch.setattr(config, 'PASTA_SAIDA', tmp_path / 'saida')
    monkeypatch.setattr(config, 'RECORTE', 'birefnet')
    monkeypatch.setattr(config, 'PHOTOROOM_API_KEY', '')
    monkeypatch.setattr(config, 'ANTHROPIC_API_KEY', '')
    monkeypatch.setattr(config, 'DESTINO', 'pasta')
    monkeypatch.setattr(recorte, 'recortar_birefnet', recorte_falso)
    db.reiniciar_conexao()
    db.con()
    yield tmp_path
    db.reiniciar_conexao()

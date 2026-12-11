"""Baixa o modelo BiRefNet (recorte grátis, ~1 GB). Funciona em Windows, Mac e Linux."""
import sys
from pathlib import Path

import httpx

URL = 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-epoch_244.onnx'


def baixar(pasta='modelos'):
    arq = Path(pasta) / 'birefnet-general.onnx'
    if arq.exists() and arq.stat().st_size > 900_000_000:
        print(f'Modelo já existe em {arq}')
        return arq
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix('.tmp')
    print('Baixando o modelo de recorte (~1 GB, só na primeira vez)...')
    with httpx.stream('GET', URL, follow_redirects=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get('content-length', 0))
        feito = 0
        with open(tmp, 'wb') as f:
            for pedaco in r.iter_bytes(1 << 20):
                f.write(pedaco)
                feito += len(pedaco)
                if total:
                    print(f'\r  {feito * 100 // total}%', end='', flush=True)
    print()
    tmp.replace(arq)
    print(f'Modelo salvo em {arq}')
    return arq


if __name__ == '__main__':
    baixar(sys.argv[1] if len(sys.argv) > 1 else 'modelos')

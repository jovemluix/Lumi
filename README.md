---
title: Lumi
emoji: 🖼️
colorFrom: indigo
colorTo: yellow
sdk: docker
app_port: 8000
pinned: false
---

# Lumi · banco de imagens automático

Sistema que monta o banco de imagens de produtos sozinho:

1. **Busca a foto** do produto nos sites (Super Nova Era e Pátio Gourmet) pelo código interno,
   ou recebe a foto que alguém enviou pela tela **Enviar fotos**.
2. **Tira o fundo**: recorte grátis (BiRefNet, roda na própria máquina) e, para os casos difíceis
   (vidro, plástico transparente), recorte pago da **Photoroom**, dentro de uma cota mensal.
3. **Monta as duas imagens**:
   - **ECOM**: o produto sozinho, cortado no contorno, com pelo menos 1000 px no lado maior.
   - **NE** (ofertas): a família junta (principal na frente e 2 sabores/fragrâncias atrás) ou o
     produto repetido, no arranjo certo para o formato da embalagem.
4. **Confere**: checagens automáticas (fundo que ficou, produto cortado na borda, transparência,
   objeto solto como selo ou bandeira, foto pequena) e, se ligada, checagem por IA (foto de outro
   produto, gramatura ou sabor diferente, faixa de loja virtual).
5. **Alguém aprova** na tela **Revisar**. Ao aprovar, as imagens vão para `dados/saida/ECOM` e
   `dados/saida/NE` (e, se configurado, para o Nova Era Sync), e o NE de toda a família é refeito.

## Regras do NE

| Situação | O que entra |
|---|---|
| Família com 3 ou mais | O código no meio/na frente + o anterior e o próximo da família (fixos) |
| Família com 2 | Os 2, com o código na frente |
| Sem família | O produto repetido (3x garrafa ou barra larga, 2x o resto) |
| Produto grande / eletro | Sozinho (regra automática pelo nome; quem aprova pode trocar) |

| Formato da embalagem | Arranjo | Exemplos |
|---|---|---|
| Alta e fina | Fileira, principal no meio | Limpol, Pérgola |
| Pacote em pé | Lado a lado, principal à direita | Pipicat, Veja |
| Quase quadrada | Diagonal | Bertin |
| Caixa deitada | Cascata | Seara, Nivea, Bebê Love |
| Muito larga | Empilhada | Huggies, Econômico |

A imagem do NE nunca fica mais larga que alta.

Famílias são encontradas pelo nome do cadastro (mesmo produto e tamanho, mudando sabor/fragrância).
Na tela **Enviar fotos** dá para marcar que as fotos enviadas são da mesma família.

## Rodar no seu computador (mais fácil)

**Windows**
1. Instale o **Python 3.12 ou 3.13** em python.org/downloads e marque **"Add python.exe to PATH"**.
2. No GitHub, clique em **Code → Download ZIP** e descompacte numa pasta (ex.: `Documentos\Lumi`).
3. Dê dois cliques em **`iniciar.bat`**. Na primeira vez ele instala tudo e baixa o modelo de
   recorte (~1 GB), o que leva alguns minutos. Depois abre `http://localhost:8000` no navegador.
4. Para desligar, feche a janela preta. Para ligar de novo, dois cliques no `iniciar.bat`.

**Mac/Linux**: `sh iniciar.sh`.

As chaves (Photoroom etc.) vão no arquivo `.env`, criado na primeira vez a partir do `.env.exemplo`.
Os dados ficam na pasta `dados`, e as imagens aprovadas em `dados\saida\ECOM` e `dados\saida\NE`.
O computador precisa de pelo menos 8 GB de memória.

## Rodar com Docker

Com Docker (recomendado):

```bash
docker build -t banco-imagens .
```

```bash
docker run -d --name banco-imagens -p 8000:8000 -v $(pwd)/dados:/dados --env-file .env banco-imagens
```

Abra `http://localhost:8000`, importe o cadastro (CSV com *Cod. produto*, *Produto*, *EAN*) e coloque
códigos na fila.

Sem Docker (Python 3.11+):

```bash
pip install -r requirements.txt
```

```bash
python scripts/baixar_modelo.py
```

```bash
uvicorn app.web:app --port 8000
```

## Testar no Hugging Face Spaces (grátis)

O cabeçalho no topo deste README já configura o Space (Docker, porta 8000).

1. Em huggingface.co, crie um **Space** com SDK **Docker**, modelo *Blank*, hardware
   *CPU basic* (grátis) e visibilidade **Private**.
2. Em *Settings > Access Tokens* do Hugging Face, crie um token com permissão **Write**.
3. No GitHub, em *Settings > Secrets and variables > Actions* deste repositório:
   - aba *Secrets*: `HF_TOKEN` = o token do passo 2;
   - aba *Variables*: `HF_SPACE` = `usuario/nome-do-space`.
4. Em *Actions*, rode **Publicar no Hugging Face** (depois disso, todo push no `main` publica sozinho).
5. No Space, em *Settings > Variables and secrets*, coloque as chaves (ex.: `PHOTOROOM_API_KEY`)
   como **secrets**, nunca como variáveis.

Limites do plano grátis: o Space dorme depois de um tempo sem uso, e **o banco e as imagens são
apagados quando ele reinicia**. Serve para demonstração; para guardar os dados, contrate o
armazenamento persistente do Space e defina a variável `DADOS_DIR=/data`, ou rode em outro lugar
com disco (Railway, servidor da empresa). O recorte grátis leva alguns segundos por foto na CPU
básica.

## Configuração

Copie `.env.exemplo` para `.env`. Tudo é opcional: sem nenhuma chave o sistema funciona só com o
recorte grátis, sem checagem por IA, gravando em `dados/saida`.

| Variável | Para quê |
|---|---|
| `RECORTE` | `auto` (padrão), `birefnet` ou `photoroom` |
| `PHOTOROOM_API_KEY`, `COTA_PHOTOROOM_MES` | Recorte pago e limite de imagens por mês |
| `ANTHROPIC_API_KEY`, `MODELO_IA` | Checagem por IA. Padrão `claude-opus-5-5`; `claude-haiku-5-5` custa bem menos |
| `DESTINO`, `NOVAERASYNC_URL`, `NOVAERASYNC_API_KEY` | Enviar as aprovadas para o Nova Era Sync |
| `LUMI_USUARIO`, `LUMI_SENHA` | Pede usuário e senha para abrir a tela (recomendado em endereço público) |
| `DADOS_DIR` | Onde ficam banco e imagens (no Docker: `/dados`) |

## Testes

```bash
python -m pytest
```

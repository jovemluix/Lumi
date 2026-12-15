# Lumi: contexto do projeto

*Documento de passagem de contexto. Atualizado em 15/12/2026.*

---

## 1. Objetivo

Automatizar o **banco de imagens de produtos** do supermercado **Nova Era**, que tem duas bandeiras: **Super Nova Era** e **Pátio Gourmet**. O sistema chama **Lumi**.

O processo de hoje é **manual**. Para cada produto, alguém:
1. baixa a foto;
2. melhora a foto;
3. tira o fundo;
4. salva um PNG com o nome do **código interno** do produto;
5. para as ofertas, monta uma imagem com a **família** do produto (sabores ou fragrâncias juntos).

As imagens vão para duas pastas:
- **ECOM**: o produto sozinho, sem fundo, para o site.
- **NE**: a montagem usada nas **ofertas** (tabloide, encarte, posts).

O Lumi faz tudo isso sozinho e deixa para uma pessoa só **aprovar ou corrigir**.

**Por que agora:** a ideia é deixar o sistema pronto e testado **antes** de pedir à Nova Era para gastar dinheiro. Por isso tudo foi construído sem gasto: o recorte grátis roda no próprio computador.

---

## 2. Como o Lumi funciona

1. **Entrada da foto.** Há duas formas:
   - **Pelos sites:** o Lumi busca a foto pelo código interno nos sites VTEX das duas bandeiras (`www.supernovaera.com.br` e `www.patiogourmet.com.br`). A busca usa o código como `RefId`.
   - **Pelo portal:** os compradores ou quem alimenta o banco sobem uma ou mais fotos na tela **Enviar fotos**. O código vem do campo do formulário ou do nome do arquivo.
2. **Recorte (tirar o fundo):**
   - **Grátis:** BiRefNet, um modelo de cerca de 1 GB que roda na própria máquina.
   - **Pago:** **Photoroom**, usado para embalagem de vidro ou transparente (identificada pelo nome) e quando a conferência automática acha o recorte suspeito. Respeita uma cota mensal.
   - **Já recortada:** se a imagem chega sem fundo (tem transparência na borda), o Lumi usa como está e não gasta cota.
3. **Monta as imagens:**
   - **ECOM:** o produto cortado no contorno, com pelo menos 1000 px no lado maior.
   - **NE:** a montagem da família ou do produto repetido, conforme as regras da seção 3.
4. **Confere automaticamente.** Gera alertas para:
   - fundo que ficou;
   - produto encostando na borda;
   - muita transparência;
   - objeto solto, como selo, bandeira ou brinde;
   - foto pequena ampliada mais de 2x;
   - opcionalmente, conferência por IA (Claude), para foto de outro produto, gramatura ou sabor diferente, ou faixa de loja.
5. **Revisão humana.** Na tela **Revisar**, a pessoa:
   - aprova;
   - rejeita;
   - refaz o recorte (grátis ou Photoroom);
   - escolhe se o NE sai "repetido" ou "sozinho";
   - junta ou separa famílias.
6. **Publicação.** Ao aprovar, grava `ECOM/{código}.png` e `NE/{código}.png` e refaz o NE de **toda a família**, porque as laterais mudam quando entra um produto novo. Opcionalmente envia também para a API do Nova Era Sync.

---

## 3. Regras do NE

Estas regras vieram dos exemplos reais que a equipe de imagens faz hoje.

### Família

- O **produto principal**, o código que dá nome ao arquivo, fica **sempre na frente**.
- **Família de 3 ou mais:** aparecem 3 produtos, o principal mais os 2 vizinhos dele na lista da família. Os vizinhos são fixos e a lista é tratada como um anel ("divido 3 fragrâncias por imagem").
- **Família de 2:** aparecem só os 2.
- **Lata ou garrafa fina com família de 2:** vira **fileira de 3** no formato outro, principal, outro, como os repetidos (ex.: Mortein).
- **Produto sem família:** **repete** o mesmo produto. São 3x para lata ou garrafa fina e para barra larga, e 2x para o resto.
- **Produto grande fica sozinho.** Exemplos: eletro, panela, chaleira, salsicha de 5 kg, cera automotiva. O mesmo vale para produtos de 5 kg / 5 L ou mais.
- **Cuidado para não ficar muito largo:** a proporção alvo é de no máximo cerca de 0,9 (largura ÷ altura).

### Arranjos (dependem do formato da embalagem do principal)

| Arranjo | Quando | Exemplos da equipe |
|---|---|---|
| **Fileira** | 3 produtos de lata ou garrafa fina | Limpol, Pérgola, SBP, Mortein |
| **Lado a lado** | embalagem em pé | Pipicat, Veja, cadeira, Click Spray, refis |
| **Diagonal** | embalagem quase quadrada | Bertin, Tekitos, difusor Bom Ar |
| **Cascata** | embalagem larga | Seara, Nivea, Bebê Love, iogurte Real |
| **Empilhado** | embalagem muito larga e baixa | Huggies, Econômico, Colgate |

### Ajustes pedidos nos testes

- **Lado a lado:**
  - O produto de trás fica com **90% do tamanho** do da frente.
  - Ele **sobe 4%** da altura, para dar profundidade.
  - O da frente sempre cobre um pouco o de trás.
- **Fileira:** o principal fica no meio, em 100%, e os lados em 95%.

### Famílias no cadastro

O Lumi descobre as famílias sozinho pelo nome do produto no cadastro. Agrupa produtos com o mesmo começo de nome e o mesmo tamanho, como "DT LIQ LIMPOL 500ML" + sabor.

Exceções que ele trata:
- **"Leve X pague Y"** conta como tamanho: `L450P300ML`, `LV450MLPG300ML`, `LV.450 PG.360ML`.
- **Kits com várias unidades** (2UN, L3P2UN) formam uma família separada da unidade.
- **Junção manual:** quando o cadastro escreve diferente, a pessoa junta pela tela, no campo "Juntar com os códigos". Ex.: refil "AW LED REF 16ML" com "ELET REF 16ML". Famílias montadas à mão continuam valendo mesmo se o cadastro for importado de novo.

**Cadastro completo:** 80.287 produtos, 9.285 famílias. A importação leva cerca de 1 segundo. Cerca de 8,6% dos produtos são classificados como vidro ou transparente e vão para o recorte pago.

---

## 4. Onde estamos

### Pronto e testado

- O sistema completo funciona: busca, envio pelo portal, recorte, ECOM, NE, conferências, tela de revisão, famílias e publicação.
- **31 testes automáticos** passando.
- **Teste real 1:** 14 produtos buscados nos sites. Todos chegaram em "Para revisar" sem erro.
- **Teste real 2:** 13 imagens já recortadas mandadas pela equipe (Bom Ar, SBP, Mortein, Poliflor, Passe Bem). Todas viraram ECOM e NE aprovados, sem recortar de novo. As regras de NE foram ajustadas em cima desse teste.
- **Rodar no PC com um clique:** `iniciar.bat` no Windows. Instala tudo, baixa o modelo de recorte e abre `http://localhost:8000`.
- Senha opcional na tela, pela variável `LUMI_SENHA`.

### Decisões tomadas

- **Recorte pago:** Photoroom. Empatou com o Adobe em 6 casos difíceis e errou só 1: manteve a bandeira francesa no vinho 219272. O plano da API custa US$ 0,02 por imagem: US$ 20 por 1.000/mês, ou cerca de US$ 40 por 2.000/mês. Os planos do aplicativo (Pro/Max/Ultra) **não** dão acesso à API. A empresa prefere pagar mensal, e a ideia é 2.000 imagens por mês.
- **Recorte grátis:** BiRefNet, para os casos fáceis.
- **Hospedagem:**
  - Vercel **não serve**: o modelo é grande, o sistema roda em segundo plano e precisa de disco.
  - Hugging Face passou a cobrar por Docker (plano PRO, cerca de US$ 9/mês).
  - **Por enquanto roda no PC** do responsável. Depois pode ir para Railway (cerca de US$ 5–10/mês, com disco) ou um servidor da empresa.
- **Repositório:** https://github.com/jovemluix/Lumi (ramo `main`).

### Ainda não feito

- **"Melhorar a foto"** (luz, contraste, nitidez). Do processo manual, é o único passo que o Lumi ainda não faz; hoje ele só recorta e amplia.
- **Importar o banco atual** (ECOM e NE que já existem) e medir quais produtos ainda não têm imagem.
- **Destino final das imagens aprovadas.** Hoje vão para `dados/saida/ECOM` e `dados/saida/NE`. O envio para o Nova Era Sync está pronto, mas o ramo `claude/imagens-cortar-bordas` do repositório do Nova Era Sync **não foi juntado** ao principal e espera o OK do responsável.
- **Prioridade da fila** por produto ativo ou oferta da semana: falta a lista vinda do sistema da loja.
- **Contratação:** Photoroom, servidor e, se quiserem, chave da Anthropic para a conferência por IA.

---

## 5. Para onde vamos (próximos passos)

1. **Teste com a equipe:** 50 a 100 produtos reais pelo `iniciar.bat`. Medir quantos saem aprovados sem ajuste e o tempo de revisão, para usar no pedido de orçamento.
2. **Aproveitar o banco existente:** importar os PNG que já estão recortados na pasta ECOM (o Lumi usa sem gastar cota) e gerar os NE das famílias automaticamente. Falta saber onde ficam essas pastas hoje: rede, Drive ou Nova Era Sync.
3. **Definir o destino** das aprovadas (pasta da rede, Drive ou API do Nova Era Sync).
4. **Fila priorizada** pelos produtos ativos e de oferta.
5. **Pedir o orçamento à Nova Era:**
   - Photoroom: US$ 20–40/mês;
   - servidor: cerca de US$ 5–10/mês, ou um PC da empresa;
   - IA: opcional, centavos por imagem.
6. **Produção:** servidor definitivo, senha, backup da pasta `dados` e acesso para os compradores.
7. **Melhorias depois:** melhorar a foto automaticamente, avisos de imagem para revisar e ampliação de fotos pequenas com IA.

---

## 6. Detalhes técnicos

### Tecnologia

- Python, FastAPI e telas em HTML (Jinja2).
- Banco SQLite.
- Um processo em segundo plano trabalha a fila.

### Módulos (pasta `app/`)

| Arquivo | O que faz |
|---|---|
| `catalogo.py` | Leitura do CSV do cadastro, famílias, regra de "sozinho", vidro |
| `fontes.py` | Busca nos sites VTEX |
| `recorte.py` | BiRefNet, Photoroom, imagem já recortada, conferências automáticas |
| `composicao.py` | ECOM e arranjos do NE |
| `checagem.py` | Conferência por IA (opcional) |
| `pipeline.py` | Fluxo, aprovação, famílias |
| `destino.py` | Gravação nas pastas e envio ao Nova Era Sync |
| `web.py` e `templates/` | Telas |

### Configuração

Fica no arquivo `.env`:
- recorte e cota: `RECORTE`, `PHOTOROOM_API_KEY`, `COTA_PHOTOROOM_MES`;
- conferência por IA: `ANTHROPIC_API_KEY`, `MODELO_IA`;
- destino: `DESTINO`, `NOVAERASYNC_URL`, `NOVAERASYNC_API_KEY`;
- tela: `LUMI_SENHA`;
- dados: `DADOS_DIR`.

### Cadastro (CSV)

Colunas *Cod. produto*, *Produto*, *EAN* e, opcionalmente, *Escrita Publicitária*. Aceita `;` ou `,` como separador.

### Como rodar

- **Windows:** dois cliques em `iniciar.bat`.
- **Mac/Linux:** `sh iniciar.sh`.
- **Docker:** veja o `README.md`.

### Ajustes rápidos (no código)

Em `app/composicao.py`:
- `ESCALA_ATRAS`: tamanho do produto de trás (hoje 0,90);
- `SUBIDA_ATRAS`: subida do produto de trás (hoje 0,04).

---

## 7. Cuidados

- **Nunca subir para o GitHub** o arquivo `.env`, chaves de API ou o CSV do cadastro. O `.gitignore` já bloqueia.
- **Trocar as chaves** do Kodebar e do Nova Era Sync antes de ir para produção, porque elas passaram por um chat.
- **Não colar chaves em chat.** Elas vão só no `.env` ou nos segredos do servidor.
- **Não juntar** o ramo `claude/imagens-cortar-bordas` ao principal do Nova Era Sync sem o OK do responsável.
- Alguns **códigos dos testes foram escolhidos pelo nome** e precisam de confirmação antes de usar as imagens de verdade: 370, 153068, 204636/204637 e 6099.

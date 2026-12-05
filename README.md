# 🔎 Radar de produtos (TikTok Shop BR)

Acha produtos **em alta e ainda sem saturar**. Roda sozinho todo dia no GitHub e também sob demanda no Claude.

## Como o score funciona
- **Crescimento (0-100):** Google Trends (últimas 4 semanas vs. 8 anteriores) e, se houver CSV, ritmo de vendas 7d vs. 30d. 100 = demanda dobrou.
- **Saturação (0-100):** nº de vendedores do CSV; sem CSV, estimativa do Claude pesquisando na web.
- **Score = crescimento × (1 − saturação).** Oportunidade = crescimento ≥ 30 e saturação ≤ 60 (ajuste em `config.yml`).
- Os melhores recebem validação do Claude: concorrência, margem, riscos, ângulo de anúncio e veredito (testar, observar ou evitar).

## Modo 1: automático no GitHub
1. Crie um repositório **privado** e suba estes arquivos. Pelo celular, use *Add file > Create new file* e digite o caminho `.github/workflows/radar.yml`.
2. *Settings > Secrets and variables > Actions > New secret*: `ANTHROPIC_API_KEY` (da sua conta da API).
3. *Actions > Radar de produtos > Run workflow* para testar. Depois roda todo dia às 07h e abre uma **Issue** com o relatório (você recebe por e-mail/app).
4. **Recomendado:** exporte o CSV de produtos do Kalodata ou FastMoss e coloque em `data/inbox/` com as colunas `produto,vendas_7d,vendas_30d,vendedores,criadores,preco`. Sem isso, a saturação é só estimativa.

Edite `config.yml` para trocar os produtos vigiados.

## Modo 2: sob demanda no Claude
Abra um chat com busca na web e envie (anexe o CSV, se tiver):

> Rode o radar de produtos para TikTok Shop Brasil, nicho ferramentas. Use o critério do README: crescimento (Trends + vendas), saturação (nº de vendedores e anúncios) e score = crescimento × (1 − saturação). Traga os 10 melhores com veredito, margem, riscos e ângulo de anúncio, e diga o que não conseguiu confirmar.

## Limites honestos
- Não existe ranking público oficial do TikTok Shop BR. Os dados são de terceiros.
- Google Trends é relativo (cada termo vs. seu próprio pico) e o `pytrends` não é oficial, então pode falhar por limite de requisições.
- Não consegui testar com internet ao montar isto. Rode uma vez manualmente e me mande o log se algo quebrar.
- Taxas e comissão do TikTok Shop mudaram em 15/07/2026: confira a margem no Seller Center antes de anunciar.

"""Radar de produtos: em alta, mas ainda sem saturar (TikTok Shop BR)."""
import os, json, glob, math, time, datetime as dt
import yaml, pandas as pd
from pytrends.request import TrendReq

CFG = yaml.safe_load(open("config.yml", encoding="utf-8"))
HOJE = dt.date.today().isoformat()
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
KEY = os.getenv("ANTHROPIC_API_KEY")
GKEY = os.getenv("GEMINI_API_KEY")
DIAG = []
clip = lambda x, a=0, b=100: max(a, min(b, x))
for d in ("data/inbox", "reports"): os.makedirs(d, exist_ok=True)

def num(x):
    try: return float(x)
    except (TypeError, ValueError): return float("nan")

def parse_json(t):
    i = min([x for x in (t.find("{"), t.find("[")) if x >= 0], default=-1)
    j = max(t.rfind("}"), t.rfind("]"))
    try:
        return json.loads(t[i:j + 1]) if i >= 0 and j > i else None
    except json.JSONDecodeError:
        return None

GM = {"models": None, "noweb": False, "dead": False}

def gemini_models():
    """Pergunta ao Google quais modelos flash a SUA conta pode usar (mais novo primeiro)."""
    import urllib.request, re
    if os.getenv("GEMINI_MODEL"): return [os.getenv("GEMINI_MODEL")]
    try:
        req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": GKEY})
        ms = json.load(urllib.request.urlopen(req, timeout=30)).get("models", [])
    except Exception as e:
        DIAG.append(f"Gemini: nao consegui listar modelos ({type(e).__name__})"); return ["gemini-flash-latest"]
    bad = ("image", "tts", "live", "audio", "embed", "robotics", "computer", "aqa", "imagen", "veo", "learn", "native")
    c, names = [], []
    for m in ms:
        n = m["name"].split("/")[-1]
        names.append(n)
        if "generateContent" in m.get("supportedGenerationMethods", []) and n.startswith("gemini-") and "flash" in n and not any(b in n for b in bad):
            v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
            c.append((-(float(v.group(1)) if v else 0), "preview" in n or "exp" in n, "lite" in n, n))
    out = (["gemini-flash-latest"] if "gemini-flash-latest" in names else []) + [x[3] for x in sorted(c)]
    return (out or ["gemini-flash-latest"])[:6]

def err_txt(e):
    import re
    body = e.read().decode(errors="ignore") if hasattr(e, "read") else str(e)
    q = sorted(set(re.findall(r'"quotaId":\s*"([^"]+)"', body)))
    m = re.search(r'"message":\s*"([^"]{0,110})', body)
    return (m.group(1) if m else body[:110]) + (" | cota: " + ", ".join(q) if q else "")

def gemini(prompt):
    import urllib.request
    if GM["dead"]: return None
    if GM["models"] is None: GM["models"] = gemini_models()
    for model in GM["models"]:
        for tools in ([None] if GM["noweb"] else [[{"google_search": {}}], None]):
            body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"maxOutputTokens": 4096}}
            if tools: body["tools"] = tools
            for tentativa in (1, 2):
                req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                             data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": GKEY})
                try:
                    r = json.load(urllib.request.urlopen(req, timeout=120))
                    txt = "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"])
                    time.sleep(7)  # respeita o limite por minuto do plano gratuito
                    GM["models"] = [model]
                    if not tools: GM["noweb"] = True; DIAG.append(f"Gemini {model} sem busca web (cota ou plano): estimativa sem web")
                    res = parse_json(txt)
                    if res is None: DIAG.append(f"Gemini {model}: resposta sem JSON {txt[:100]!r}")
                    return res
                except Exception as e:
                    DIAG.append(f"Gemini {model}{' sem web' if not tools else ''}: {type(e).__name__} {err_txt(e)}")
                    if "timed out" in str(e) and tentativa == 1: continue
                    code = getattr(e, "code", None)
                    if tools and code in (400, 403, 429): GM["noweb"] = True; break
                    if code in (429, 503) and tentativa == 1: time.sleep(30); continue
                    break
    GM["dead"] = True
    return None

def claude(prompt, max_tokens=2000):
    if GKEY:
        r = gemini(prompt)
        if r is not None or not KEY: return r
    if not KEY: return None
    import anthropic
    cli = anthropic.Anthropic()
    web = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 4}]
    for model in dict.fromkeys([MODEL, "claude-sonnet-4-6"]):
        for tools in (web, []):
            try:
                kw = dict(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
                if tools: kw["tools"] = tools
                r = cli.messages.create(**kw)
                txt = "".join(b.text for b in r.content if b.type == "text")
                res = parse_json(txt)
                if res is None: DIAG.append(f"resposta sem JSON ({model}): {txt[:120]!r}")
                elif not tools: DIAG.append("busca web indisponivel na conta da API: estimativa sem web")
                return res
            except Exception as e:
                DIAG.append(f"{model}{' sem web' if not tools else ''}: {type(e).__name__}: {str(e)[:200]}")
    return None

def descobrir(n):
    p = (f"Hoje é {HOJE}. Pesquise na web e liste {n} produtos físicos ({CFG.get('tema', 'ferramentas e utilidades')}) "
         "que estão ganhando tração no TikTok Shop Brasil, ainda com poucos vendedores. "
         "Responda SOMENTE um array JSON de strings curtas em português, sem inventar.")
    r = claude(p, 1200)
    return [x for x in r if isinstance(x, str)] if isinstance(r, list) else []

def tendencias(palavras):
    out = {}
    try: pt = TrendReq(hl="pt-BR", tz=180)
    except Exception as e:
        print("Trends indisponivel:", e); return out
    for kw in palavras:
        try:
            pt.build_payload([kw], timeframe="today 3-m", geo=CFG["geo"])
            s = pt.interest_over_time()[kw].astype(float)
            rec, base = s.iloc[-28:].mean(), s.iloc[:-28].mean()
            out[kw] = {"g_trends": (rec + 1) / (base + 1), "interesse": round(rec), "sustentado": bool(rec >= 0.6 * s.max())}
        except Exception as e:
            print("trends falhou:", kw, e)
        time.sleep(2)
    return out

def inbox():
    """CSV do Kalodata/FastMoss em data/inbox. Colunas: produto,vendas_7d,vendas_30d,vendedores,criadores,preco"""
    dfs = []
    for f in glob.glob("data/inbox/*.csv"):
        d = pd.read_csv(f, sep=None, engine="python")
        d.columns = [c.strip().lower() for c in d.columns]
        dfs.append(d)
    out = {}
    for d in dfs:
        for _, r in d.iterrows():
            nome = str(r.get("produto", "")).strip()
            if not nome: continue
            v7, v30, vend = (num(r.get(c)) for c in ("vendas_7d", "vendas_30d", "vendedores"))
            p = {"preco": r.get("preco"), "criadores": r.get("criadores")}
            if pd.notna(v7) and pd.notna(v30): p["g_sales"] = (v7 * 30 / 7 + 1) / (v30 + 1)
            if pd.notna(vend): p["sat"] = clip(math.log10(vend + 1) / math.log10(CFG["vendedores_saturado"] + 1) * 100)
            p["vendedores"] = None if pd.isna(vend) else int(vend)
            if pd.notna(v7): p["vendas_7d"] = int(v7)
            for c in ("afiliados", "carrinho", "estoque", "avaliacao"):
                if pd.notna(num(r.get(c))): p[c] = r.get(c)
            out[nome] = p
    return out

def pontuar(p):
    g = [x for x in (p.get("g_trends"), p.get("g_sales")) if x is not None]
    p["crescimento"] = int(round(clip((sum(g) / len(g) - 1) * 100))) if g else 0
    sat = p.get("sat") if p.get("sat") is not None else p.get("sat_claude")
    p["saturacao"] = None if sat is None else int(round(sat))
    p["score"] = int(round(p["crescimento"] * (1 - (50 if sat is None else sat) / 100)))
    p["confirmado"] = p.get("g_sales") is not None
    p["oportunidade"] = p["crescimento"] >= CFG["min_crescimento"] and (sat is None or sat <= CFG["max_saturacao"])

def validar_lote(top):
    itens = [{"produto": n, **{k: p.get(k) for k in ("crescimento", "interesse", "vendedores", "criadores", "preco")}} for n, p in top]
    prompt = (f"Você é analista de produtos do TikTok Shop Brasil. Hoje é {HOJE}. Analise estes produtos: {json.dumps(itens, ensure_ascii=False, default=str)}. "
              "Pesquise na web se puder. Responda SOMENTE um array JSON, um objeto por produto, na mesma ordem, cada um com: "
              "{\"produto\": igual ao recebido, \"saturacao\": 0-100 (100 = muitos vendedores/anúncios iguais), "
              "\"concorrencia_tiktok_shop\": \"poucos|medio|muitos\", \"preco_sugerido_brl\": numero|null, \"margem\": \"baixa|ok|boa\", "
              "\"riscos\": [\"...\"], \"angulo_anuncio\": \"...\", \"veredito\": \"testar|observar|evitar\", \"motivo\": \"...\"}. "
              "Se não houver evidência clara de que o produto está em alta no TikTok Shop Brasil agora, ou se parecer ultrapassado, use veredito observar ou evitar e diga isso no motivo. "
              "Use null quando não souber. Não invente números.")
    r = claude(prompt, 4000)
    return {str(x.get("produto", "")).strip().lower(): x for x in r if isinstance(x, dict)} if isinstance(r, list) else {}

def main():
    itens = {k: {} for k in CFG.get("seeds", [])}
    if (KEY or GKEY) and CFG.get("descobrir"):
        try:
            for n in descobrir(CFG["descobrir"]): itens.setdefault(n, {"novo": True})
        except Exception as e:
            print("Descoberta com Claude falhou (segue sem ela):", repr(e))
    inb = inbox()
    for k, v in inb.items(): itens.setdefault(k, {}).update(v)
    alvo = list(itens)[:60]
    for k, v in tendencias(alvo).items(): itens[k].update(v)
    for p in itens.values(): pontuar(p)
    rank = sorted(itens.items(), key=lambda kv: kv[1]["score"], reverse=True)
    if KEY or GKEY:
        top = [kv for kv in rank if kv[1]["oportunidade"]][:CFG["validar_top"]]
        try:
            res = validar_lote(top)
        except Exception as e:
            res = {}; DIAG.append(f"validacao em lote falhou: {type(e).__name__}")
        for nome, p in top:
            c = res.get(nome.strip().lower())
            if c:
                p["claude"] = c
                if c.get("saturacao") is not None: p["sat_claude"] = c["saturacao"]
                pontuar(p)
        rank = sorted(itens.items(), key=lambda kv: kv[1]["score"], reverse=True)
    json.dump(dict(rank), open("data/latest.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    cab = ["| # | Produto | Cresc. | Satur. | Score | Vendas 7d | Carrinho | Avaliação | Veredito |", "|---|---|---|---|---|---|---|---|---|"]
    def linha(i, n, p):
        c = p.get("claude", {})
        return f"| {i} | {n} | {p['crescimento']} | {p['saturacao'] if p['saturacao'] is not None else '?'} | {p['score']} | {p.get('vendas_7d', '-')} | {p.get('carrinho', '-')} | {p.get('avaliacao', '-')} | {c.get('veredito', '-')} |"
    ops = [kv for kv in rank if kv[1]["oportunidade"]]
    conf = [kv for kv in ops if kv[1]["confirmado"]][:15]
    so_tr = [kv for kv in ops if not kv[1]["confirmado"]][:10]
    L = [f"# Radar de produtos · {HOJE}", "", "## ✅ Confirmados com dados de vendas do TikTok Shop"]
    L += (cab + [linha(i, n, p) for i, (n, p) in enumerate(conf, 1)]) if conf else ["Nenhum ainda. Coloque um CSV (Kalodata, FastMoss ou feito à mão) em data/inbox/. Veja modelo.csv.example."]
    L += ["", "## ⚠️ Só Google Trends (NÃO confirmados no TikTok Shop)", "O Trends mede buscas no Google, não vendas no TikTok Shop. Estes podem estar ultrapassados ou saturados lá. Confirme no app antes de investir.", ""]
    L += (cab + [linha(i, n, p) for i, (n, p) in enumerate(so_tr, 1)]) if so_tr else ["Nenhum."]
    for n, p in rank:
        c = p.get("claude")
        if c and p["oportunidade"]:
            L += ["", f"## {n}", f"- Concorrência no TikTok Shop: {c.get('concorrencia_tiktok_shop')} · margem: {c.get('margem')} · preço sugerido: {c.get('preco_sugerido_brl')}",
                  f"- Ângulo de anúncio: {c.get('angulo_anuncio')}", f"- Riscos: {', '.join(c.get('riscos') or []) or '-'}", f"- {c.get('motivo')}"]
    if not (KEY or GKEY): L += ["", "> ⚠️ Nenhuma chave de IA chegou ao script (GEMINI_API_KEY ou ANTHROPIC_API_KEY): secret vazio ou com nome diferente."]
    for d in sorted(set(DIAG))[:6]: L.append("> ⚠️ Claude: " + d)
    L += ["", "> Sem CSV em data/inbox, a saturação é só estimativa do Claude. Valide com seus próprios testes antes de escalar."]
    open(f"reports/{HOJE}.md", "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L[:30]))

if __name__ == "__main__":
    main()

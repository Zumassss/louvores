"""Acrescenta cifras convertidas (cc_pdf.py / bc_pdf.py) direto nos dados do site (docs/), sem refazer o build inteiro.
Uso: python3 add_cifras.py plano.json
plano.json = [{"title", "key", "lines", "src": "bananacifras",
               "target": ["Título no site", "Coleção"],      # louvor existente (mais de 60% da letra igual)
               "new": {"t": "Título", "c": "Coleção", "a": ["autor"]}}]   # ou louvor novo
Com target: vira a cifra principal se o louvor ainda não tem cifra com acordes; senão entra como versão "Cifra · <src>".
"""
import sys, os, re, json, hashlib, unicodedata
TOOLS = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(TOOLS, "..", "docs")
sys.path.insert(0, TOOLS)
import cifra_parse as _cp

def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")
WORD = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ]+$")
CHORD = re.compile(r"^[A-G](b|#)?(m|maj|min|dim|aug|sus)?\d*$")
def lyrics(text):
    words = []
    for line in text.splitlines():
        line = re.sub(r"(?<=\w)\s*[-–]\s*(?=\w)", "", line)
        for tok in re.split(r"[\s,.;:!?\"“”'()«»¡¿|]+", line):
            if WORD.match(tok) and not (CHORD.match(tok) and len(tok) <= 3) and (len(tok) > 1 or tok.lower() in "aeoéóàô"):
                words.append(tok)
    return norm(" ".join(words))

# mesmo acabamento do build.py
def _fixch(ch): return re.sub(r"^([A-G](?:#|b)?m?)7(9|11|13)(?=\(|$|/)", r"\g<1>7(\2)", ch)
def post(lines):
    out = []
    for l in lines:
        if l.startswith("h:"):
            toks = [t.strip("(),.:") for t in l[2:].split()]
            if sum(1 for t in toks if t and _cp.CHORD.match(t)) >= 2: l = "t:" + l[2:]
        if l.startswith(("c:", "a:", "i:")):
            l = re.sub(r"\[([^\]]+)\]", lambda m: "[" + _fixch(m.group(1)) + "]", l)
        elif l.startswith("t:"):
            core = [t.strip("(),.[]:") for t in l[2:].split()]
            nch = sum(1 for t in core if t and _cp.CHORD.match(t))
            words = [t for t in core if t and not _cp.CHORD.match(t)]
            lead = next((j for j, t in enumerate(core) if not (t and _cp.CHORD.match(t))), len(core))
            if lead >= 3 or nch and nch >= 2 * len(words) or (nch >= 2 and re.match(r"(?i)^\(?(instr|final|intro)", l[2:])):
                def br(m):
                    t = m.group(0); c = t.strip("(),.[]:")
                    return t.replace(c, "[" + _fixch(c) + "]") if c and _cp.CHORD.match(c) else t
                l = "i:" + re.sub(r"\S+", br, l[2:])
        out.append(l)
    return out

def load(fn, i):
    L = open(os.path.join(OUT, fn)).read().split("\n")
    return L, json.loads(L[i][L[i].index("=") + 1:].rstrip().rstrip(";"))
J = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))

DL, DATA = load("data.js", 0)
BL, BUSCA = load("busca.js", 0)
CL, CIFRAS = load("conteudo.js", 1)

for x in json.load(open(sys.argv[1])):
    kk = "N:" + str(int(hashlib.md5((x["src"] + x["title"]).encode()).hexdigest(), 16) % 10**10)
    CIFRAS[kk] = {"k": x["key"], "l": post(x["lines"]), "src": x["src"]}
    text = lyrics("\n".join(re.sub(r"\[[^\]]*\]", "", l[2:]) for l in x["lines"] if l[:2] in ("c:", "t:")))[:5000]
    if x.get("target"):
        t, c = x["target"]
        i = next(i for i, d in enumerate(DATA) if d["t"] in (t, x.get("retitle")) and d["c"] == c)
        d = DATA[i]
        d["d"] = [z for z in d["d"] if z[0] != "C:" + kk]
        real = [z for z in d["d"] if z[0].startswith("C:") and not re.search(r"sem acordes|revisar", z[1])]
        if real:
            pos = max(j for j, z in enumerate(d["d"]) if z[0].startswith("C:")) + 1
            d["d"].insert(pos, ["C:" + kk, "Cifra · " + x["src"], 0, 0]); how = "versão"
        else:
            d["d"].insert(0, ["C:" + kk, "Cifra", 0, 0]); d["k"] = "cifra"; how = "principal"
        if x.get("retitle"): d["t"] = x["retitle"]
        print(f"  {t} [{c}] <- {x['title']} ({how})")
    else:
        n = x["new"]
        old = next((i for i, d in enumerate(DATA) if d["t"] == n["t"] and d["c"] == n["c"]), None)
        s_ = {"n": "", "m": [], "t": n["t"], "c": n["c"], "g": "", "a": n.get("a", []), "k": "cifra", "d": [["C:" + kk, "Cifra", 0, 0]]}
        if old is None: DATA.append(s_); BUSCA.append(text)
        else: DATA[old] = s_; BUSCA[old] = text
        print(f"  novo: {n['t']} [{n['c']}]")

ver = hashlib.sha1(json.dumps([DATA, CIFRAS], sort_keys=True).encode()).hexdigest()[:10]
DL[0] = "window.LOUVORES=" + J(DATA) + ";"
DL = [("window.DATA_VERSION=" + json.dumps(ver) + ";") if l.startswith("window.DATA_VERSION=") else l for l in DL]
BL[0] = "window.BUSCA=" + J(BUSCA) + ";"
CL[1] = "window.CIFRAS=" + J(CIFRAS) + ";"
open(os.path.join(OUT, "data.js"), "w").write("\n".join(DL))
open(os.path.join(OUT, "busca.js"), "w").write("\n".join(BL))
open(os.path.join(OUT, "conteudo.js"), "w").write("\n".join(CL))

# service worker: nova versão do app
shell = ["./", "index.html", "style.css", "app.js", "data.js", "busca.js", "conteudo.js", "manifest.webmanifest", "lib/pdf.min.mjs", "lib/pdf.worker.min.mjs"]
for sub in ["icons", "img", "fonts", "lib/standard_fonts"]:
    for fn in sorted(os.listdir(f"{OUT}/{sub}")):
        if not fn.endswith(".txt"): shell.append(f"{sub}/{fn}")
code_ver = hashlib.sha1(b"".join(open(f"{OUT}/{p}", "rb").read() for p in shell if p != "./")).hexdigest()[:10]
tpl = open(os.path.join(TOOLS, "sw.template.js")).read().replace("__VERSION__", code_ver).replace("__FILES__", json.dumps(shell))
open(f"{OUT}/sw.js", "w").write(tpl)
print("louvores", len(DATA), "| dados", ver, "| sw", code_ver)

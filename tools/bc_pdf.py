"""Cifra impressa do bananacifras.com (PDF do navegador, fonte de largura fixa) -> formato do site.
Acordes = azul; letra = preto; RobotoMono 10.5 com 6.3 pt por caractere, margem 36 pt.
O site parte palavras em sílabas para encaixar os acordes ("es curidão"): as partes são juntadas de volta
quando a palavra inteira existe nas letras do site.
Uso: python3 -I bc_pdf.py pasta_com_pdfs saida.json
"""
import sys, os, re, json, glob, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdfplumber
import cifra_parse as cp
import lyric_align as la
from cc_pdf import fix_pos, chord_tokens, key_pc

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
LEFT, CW, SIZE = 36.0, 6.3, 10.5

def nfc(s): return unicodedata.normalize("NFC", s)
def nk(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if c.isalpha())

_V = None
def vocab():
    global _V
    if _V is None:
        b = open(os.path.join(DOCS, "busca.js")).read().split("\n")[0]
        from collections import Counter
        _V = Counter(" ".join(json.loads(b[b.index("=") + 1:].rstrip().rstrip(";"))).split())
    return _V

def is_blue(c):
    col = c.get("non_stroking_color")
    return isinstance(col, (tuple, list)) and len(col) == 3 and col[2] > .5 and col[0] < .3

def page_rows(page):
    cs = [c for c in page.chars if "Mono" in c["fontname"] and abs(c["size"] - SIZE) < .3]
    rows = {}
    for c in cs:
        k = next((t for t in rows if abs(t - c["top"]) < 4), None)
        rows.setdefault(c["top"] if k is None else k, []).append(c)
    out = []
    for top in sorted(rows):
        line = {}
        for c in rows[top]:
            line[int(round((c["x0"] - LEFT) / CW))] = (c["text"], is_blue(c))
        if not any(t.strip() for t, _ in line.values()): continue
        n = max(line) + 1
        txt = "".join(line.get(i, (" ", False))[0] for i in range(n))
        isb = [line.get(i, (" ", False))[1] for i in range(n)]
        first = len(txt) - len(txt.lstrip())
        blue_cols = [i for i in range(n) if isb[i] and txt[i].strip()]
        if blue_cols and blue_cols == list(range(first, first + len(blue_cols))) and len(blue_cols) <= 2 \
                and sum(1 for i in range(n) if not isb[i] and txt[i].isalpha()) >= 10:
            isb = [False] * n                      # "E o teu amor...": a letra E marcada como acorde pelo site
        nb = sum(1 for i in range(n) if isb[i] and txt[i].strip())
        nr = sum(1 for i in range(n) if not isb[i] and txt[i].strip())
        out.append({"top": top, "txt": txt.rstrip(), "bold": isb, "nb": nb, "nr": nr})
    return out

def page_title(page):
    big = [c for c in page.chars if c["size"] > 15]
    return nfc("".join(c["text"] for c in sorted(big, key=lambda c: (round(c["top"]), c["x0"])))).strip()

STOP = set("a o e as os de do da dos das que em no na nos nas por se me te um uma mais com pra para eu meu teu seu sua ao ja nao sim mas bem tao so la ca vai vem pois quem onde".split())
FORCE = {"amor", "escutaras", "cair"}     # conferidos à mão
def rejoin(line):
    """junta sílabas separadas pelo site: 'es curidão' -> 'escuridão' (se a palavra existe nas letras)"""
    if not line.startswith("c:"): return line
    text, ch = la.parse(line[2:])
    V = vocab()
    text = re.sub(r"(?<=\w) - (?=\w)", "  ", text)          # 'Alelu - ia'
    i = 0
    while True:
        toks = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
        done = True
        for (a0, a1), (b0, b1) in zip(toks, toks[1:]):
            a, b = text[a0:a1], text[b0:b1]
            if not re.match(r"^[\wÀ-ÿ]+$", a) or not re.match(r"^[\wÀ-ÿ]+[^\w]*$", b): continue
            whole = nk(a + b)
            na_, nb_ = nk(a), nk(b)
            if whole not in FORCE and (len(nb_) < 2 or (na_ in STOP and (nb_ in STOP or V.get(nb_, 0) >= 20))): continue
            if V.get(whole, 0) >= 1 or whole in FORCE:
                gap = b0 - a1
                text = text[:a1] + text[b0:]
                ch = [(p - gap if p >= b0 else min(p, a1), c) for p, c in ch]
                done = False; break
        if done: break
    return "c:" + la.build(text, ch)

def convert(path):
    pdf = pdfplumber.open(path)
    title = page_title(pdf.pages[0])
    rows = []
    for page in pdf.pages: rows += page_rows(page)
    lines, k = [], 0
    while k < len(rows):
        r = rows[k]; t = nfc(r["txt"])
        if r["nb"] and not r["nr"]:
            ch = chord_tokens(r)
            nxt = rows[k + 1] if k + 1 < len(rows) else None
            if nxt and nxt["nb"] == 0 and nxt["top"] - r["top"] < 30 and nxt["top"] > r["top"]:
                lyr = nfc(nxt["txt"]).rstrip()
                pad = lyr + " " * max(0, max(c for c, _ in ch) - len(lyr))
                s, last = "", 0
                for col, name in ch:
                    pos = min(col, len(pad)); s += pad[last:pos] + "[" + name + "]"; last = pos
                s += pad[last:]
                lines.append("c:" + s.rstrip()); k += 2; continue
            lines.append("a:" + "  ".join("[" + n + "]" for _, n in ch)); k += 1; continue
        if r["nb"]:                                  # rótulo + acordes na mesma linha ("Intro: G C G D/G")
            out, i, b = "", 0, r["bold"]
            while i < len(t):
                if b[i] and t[i].strip():
                    j = i
                    while j < len(t) and b[j] and t[j].strip(): j += 1
                    out += "[" + t[i:j] + "]"; i = j
                else: out += t[i]; i += 1
            lines.append("i:" + re.sub(r"\s{2,}", " ", out).strip()); k += 1; continue
        tt = t.strip()
        m = re.match(r"^\[(.+)\]$", tt)
        if m: lines.append("h:" + m.group(1)); k += 1; continue
        if re.match(r"(?i)^(refr[aã]o|coro|final|ponte|volta[r]?\b.*|repete.*|bis)\s*:?$", tt) or (tt.isupper() and len(tt) > 4):
            lines.append("h:" + tt.rstrip(":").capitalize()); k += 1; continue
        lines.append("t:" + tt); k += 1
    # primeira linha repetindo o título (subtítulo do site)
    if lines and lines[0].startswith("t:") and nk(lines[0][2:]) and nk(title).startswith(nk(lines[0][2:])): lines.pop(0)
    lines = [rejoin(fix_pos(l)) for l in lines]
    lines = [fix_pos(l) for l in lines]
    return {"title": title, "key": cp.detect_key(lines, ""), "lines": lines}

if __name__ == "__main__":
    res = []
    for f in sorted(glob.glob(os.path.join(sys.argv[1], "*.pdf"))):
        r = convert(f); r["file"] = os.path.basename(f); res.append(r)
        print(r["title"], "| tom:", r["key"], "|", len(r["lines"]), "linhas")
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)

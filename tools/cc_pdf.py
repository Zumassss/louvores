"""Cifra impressa do Cifra Club (PDF com fonte de largura fixa) -> formato do site.
Acordes = RobotoMono-Bold; letra = RobotoMono-Regular. Posição exata pela coluna de cada letra.
Uso: python3 -I cc_pdf.py pasta_com_pdfs saida.json
"""
import sys, os, re, json, glob, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdfplumber
import cifra_parse as cp
import lyric_align as la
NOTE = {"C":0,"C#":1,"Db":1,"D":2,"D#":3,"Eb":3,"E":4,"F":5,"F#":6,"Gb":6,"G":7,"G#":8,"Ab":8,"A":9,"A#":10,"Bb":10,"B":11}
def key_pc(k):
    m = re.match(r"^([A-G][#b]?)(m?)", k or "")
    if not m or m.group(1) not in NOTE: return None
    pc = NOTE[m.group(1)]
    return (pc + 3) % 12 if m.group(2) else pc      # tom relativo maior
def fix_pos(line):
    if not line.startswith("c:"): return line
    text, ch = la.parse(line[2:]); out = []
    # espaços repetidos viram um só (acordes acompanham)
    keep, newpos, nt = [], {}, ""
    for i, chx in enumerate(text):
        newpos[i] = len(nt)
        if chx == " " and nt.endswith(" "): continue
        nt += chx
    newpos[len(text)] = len(nt)
    ch = [(newpos.get(p_, len(nt)), c_) for p_, c_ in ch]; text = nt
    lead = len(text) - len(text.lstrip(" "))
    if lead:
        text = text[lead:]; ch = [(max(0, p_ - lead), c_) for p_, c_ in ch]
    for pos, c in ch:
        # acorde caído no espaço antes da palavra -> começo da palavra
        if 0 <= pos < len(text) and text[pos] == " " and pos + 1 < len(text) and text[pos + 1].isalpha() and (pos == 0 or not text[pos - 1].isalpha() or True):
            if pos + 1 < len(text) and text[pos + 1] != " ": pos += 1
        out.append((pos, c))
    return la.snap_syllables("c:" + la.build(text, out))

def nfc(s): return unicodedata.normalize("NFC", s)

def page_rows(page):
    mono = [c for c in page.chars if "Mono" in c["fontname"]]
    other = [c for c in page.chars if "Mono" not in c["fontname"]]
    if not mono: return [], other
    cw = sorted(c["x1"] - c["x0"] for c in mono)[len(mono) // 2]
    left = 28.34
    rows = {}
    for c in mono:
        key = None
        for t in rows:
            if abs(t - c["top"]) < 2.5: key = t; break
        rows.setdefault(c["top"] if key is None else key, []).append(c)
    out = []
    for top in sorted(rows):
        cs = sorted(rows[top], key=lambda c: c["x0"])
        bold = [c for c in cs if "Bold" in c["fontname"] and c["text"].strip()]
        reg = [c for c in cs if "Bold" not in c["fontname"] and c["text"].strip()]
        has_space = any(c["text"] == " " for c in cs)
        # grade de colunas
        line = {}
        for c in cs:
            col = int(round((c["x0"] - left) / cw))
            line[col] = (c["text"], "Bold" in c["fontname"])
        n = max(line) + 1 if line else 0
        txt = "".join(line.get(i, (" ", False))[0] for i in range(n))
        isb = [line.get(i, (" ", False))[1] for i in range(n)]
        out.append({"top": top, "txt": txt.rstrip(), "bold": isb, "nb": len(bold), "nr": len(reg), "sp": has_space})
    return out, other

def chord_tokens(row):
    """[(col, acorde)] das partes em negrito da linha"""
    toks, i, t, b = [], 0, row["txt"], row["bold"]
    while i < len(t):
        if b[i] and t[i].strip():
            j = i
            while j < len(t) and b[j] and t[j].strip(): j += 1
            toks.append((i, t[i:j])); i = j
        else: i += 1
    return toks

def convert(path):
    pdf = pdfplumber.open(path)
    rows, header = [], []
    for pi, page in enumerate(pdf.pages):
        rs, other = page_rows(page)
        if pi == 0:
            hdr = {}
            for c in other:
                hdr.setdefault(round(c["top"]), []).append(c)
            header = [nfc("".join(c["text"] for c in sorted(v, key=lambda c: c["x0"]))).strip() for k, v in sorted(hdr.items())]
        for r in rs:
            # quadro de desenhos dos acordes no fim: só negrito, sem espaços
            if r["nr"] == 0 and r["nb"] > 0 and not r["sp"]: break
            rows.append(r)
    lines, k = [], 0
    def is_chordrow(r): return r["nb"] > 0 and r["nr"] == 0
    while k < len(rows):
        r = rows[k]; t = nfc(r["txt"])
        if not t.strip():
            if lines and lines[-1] != "": lines.append("")
            k += 1; continue
        if re.match(r"^[EBGDAe]\|[-0-9hpb/\\|~x ()]+\|?$", t.strip()):
            lines.append("p:" + t.strip()); k += 1; continue
        if re.match(r"^\[[^\]]*\]\s*\d+\s*bpm$", t.strip()) or re.match(r"^[1-4](\s+[1-4&e])+$", t.strip()):
            k += 1; continue                      # batida (desenho de setas): não entra
        TAB = r"^[EBGDAe]\|[-0-9hpb/\\|~x ()]+\|?$"
        if is_chordrow(r) and k + 1 < len(rows) and re.match(TAB, rows[k + 1]["txt"].strip()):
            lines.append("p:" + t.rstrip()); k += 1; continue
        if is_chordrow(r):
            ch = chord_tokens(r)
            nxt = rows[k + 1] if k + 1 < len(rows) else None
            if nxt and nxt["txt"].strip() and nxt["nb"] == 0 and abs(nxt["top"] - r["top"]) < 25:
                lyr = nfc(nxt["txt"]).rstrip()
                pad = lyr + " " * max(0, max(c for c, _ in ch) - len(lyr))
                s, last = "", 0
                for col, name in ch:
                    pos = min(col, len(pad))
                    s += pad[last:pos] + "[" + name + "]"; last = pos
                s += pad[last:]
                lines.append("c:" + s.rstrip()); k += 2; continue
            lines.append("a:" + "  ".join("[" + n + "]" for _, n in ch)); k += 1; continue
        if r["nb"] > 0:                       # rótulo com acordes: "Instrumentos: ( F# B ... )"
            out, i, tt, b = "", 0, t, r["bold"]
            while i < len(tt):
                if b[i] and tt[i].strip():
                    j = i
                    while j < len(tt) and b[j] and tt[j].strip(): j += 1
                    out += "[" + tt[i:j] + "]"; i = j
                else: out += tt[i]; i += 1
            out = re.sub(r"\s{2,}", " ", out).strip()
            lines.append("i:" + out); k += 1; continue
        tt = t.strip()
        if re.match(r"^[EBGDAe]\|[-0-9hpb/\\|~x ()]+\|?$", tt): lines.append("p:" + tt); k += 1; continue
        m = re.match(r"^\[(.+)\]$", tt)
        if m: lines.append("h:" + m.group(1)); k += 1; continue
        if cp.LABEL.match(tt) or re.match(r"(?i)^(refr[aã]o|coro|final|ponte|introdu[cç][aã]o|intro)\b.{0,25}:?$", tt):
            lines.append("h:" + tt.rstrip(":")); k += 1; continue
        lines.append("t:" + tt); k += 1
    while lines and lines[-1] == "": lines.pop()
    title = header[0] if header else os.path.basename(path)
    artist = header[1] if len(header) > 1 else ""
    tom = next((re.sub(r"^Tom:\s*", "", h) for h in header if h.startswith("Tom:")), "")
    comp = next((re.sub(r"^Composição de:\s*", "", h) for h in header if h.startswith("Composição")), "")
    lines = [fix_pos(l) for l in lines]
    det = cp.detect_key(lines, "")
    key = tom if tom and key_pc(tom) is not None and key_pc(tom) == key_pc(det) else det
    return {"title": title, "artist": artist, "tom_cc": tom, "comp": comp, "key": key, "lines": lines}

if __name__ == "__main__":
    res = []
    for f in sorted(glob.glob(os.path.join(sys.argv[1], "*.pdf"))):
        r = convert(f); r["file"] = os.path.basename(f); res.append(r)
        print(r["title"], "| tom CC:", r["tom_cc"], "| tom pelos acordes:", r["key"], "|", len(r["lines"]), "linhas")
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)

"""Transforme le texte rendu par la lecture en passages (date, heures, prenom, prestation).

Regle : ne jamais inventer. Ce qui manque ou semble douteux est signale, jamais complete en silence.
Le caractere DOUTE est insere par lecture.py devant chaque morceau lu avec peu d'assurance.
"""
import datetime as dt
import html
import re
import unicodedata
from html.parser import HTMLParser

DOUTE = "\ue000"
JOURS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
PRESTATIONS = ["Aide au repas", "Ménage", "Courses", "Toilette", "Sortie"]
H = r"(\d{1,2})\s*[hH:.]\s*(\d{2})?"
PLAGE = re.compile(H + r"\s*(?:-|–|—|à|au|/|→|>)\s*" + H)
DATE = re.compile(r"(?<!\d)(\d{1,2})\s*[/.]\s*(\d{1,2})(?:\s*[/.]\s*(\d{4}|\d{2}))?(?!\d)")
SEMAINE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\s*(?:au|-|–|à)\s*(\d{1,2})/(\d{1,2})/(\d{4})")


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower().strip()


def propre(s):
    return re.sub(r"\s+", " ", s.replace(DOUTE, "")).strip(" |*_\t")


class _Tables(HTMLParser):
    """Lit les tableaux HTML en grilles, cellules fusionnees comprises."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.t, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            self.t = {"grille": {}, "l": -1, "fusion": set()}
        elif self.t is None:
            return
        elif tag == "tr":
            self.t["l"] += 1
        elif tag in ("td", "th"):
            self._fin()
            self.t["l"] = max(self.t["l"], 0)

            def n(k):
                v = re.sub(r"\D", "", a.get(k) or "") or "1"
                return min(max(int(v), 1), 40)
            self.cell = {"txt": "", "rs": n("rowspan"), "cs": n("colspan")}
        elif tag in ("br", "p", "div", "li") and self.cell:
            self.cell["txt"] += "\n"

    def handle_data(self, d):
        if self.cell:
            self.cell["txt"] += d

    def _fin(self):
        if not self.cell or self.t is None:
            return
        c, g, l, col = self.cell, self.t["grille"], self.t["l"], 0
        while (l, col) in g:
            col += 1
        for i in range(c["rs"]):
            for j in range(c["cs"]):
                g[(l + i, col + j)] = c["txt"]
                if i or j:
                    self.t["fusion"].add((l + i, col + j))
        self.cell = None

    def fin_table(self):
        self._fin()
        if self.t and self.t["grille"]:
            g = self.t["grille"]
            nl, nc = max(k[0] for k in g) + 1, max(k[1] for k in g) + 1
            self.tables.append(([[g.get((i, j), "") for j in range(nc)] for i in range(nl)], self.t["fusion"]))
        self.t = None

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self._fin()
        elif tag == "table":
            self.fin_table()


def _tables(texte):
    p = _Tables()
    p.feed(texte)
    p.close()
    p.fin_table()  # tableau coupe avant sa fin
    tables = p.tables
    bloc = []
    for ligne in re.sub(r"<table.*?(</table>|\Z)", "", texte, flags=re.S).split("\n") + [""]:
        nu = ligne.replace(DOUTE, "")
        if nu.count("|") >= 2:
            if not re.fullmatch(r"[\s|:\-]+", nu):
                bloc.append([re.sub(r"<br\s*/?>", "\n", c) for c in ligne.strip().strip(DOUTE).strip("|").split("|")])
        elif bloc:
            n = max(map(len, bloc))
            tables.append(([l + [""] * (n - len(l)) for l in bloc], set()))
            bloc = []
    return tables


def _date(txt, semaine):
    """Renvoie (date, doutes)."""
    nu, doutes = propre(txt), []
    m = DATE.search(nu)
    if not m:
        return None, ["date absente"]
    j, mo, a = int(m[1]), int(m[2]), m[3]
    if a:
        annee = int(a) + (2000 if len(a) == 2 else 0)
    elif semaine:
        annee = semaine[0].year if mo == semaine[0].month else semaine[1].year
    else:
        return None, ["année absente"]
    try:
        d = dt.date(annee, mo, j)
    except ValueError:
        return None, ["date impossible"]
    if DOUTE in txt:
        doutes.append("date peu lisible")
    if semaine and not semaine[0] <= d <= semaine[1]:
        doutes.append("date hors de la semaine annoncée")
    jour = re.search(r"\b(lun|mar|mer|jeu|ven|sam|dim)", sans_accent(nu))
    if jour and JOURS.index(jour[1]) != d.weekday():
        doutes.append("le jour et la date ne correspondent pas")
    return d, doutes


def _qui_quoi(txt):
    """Separe prenom et prestation. Renvoie (prenom, prestation, doutes)."""
    doutes = ["nom ou prestation peu lisible"] if DOUTE in txt else []
    lignes = [propre(x) for x in txt.split("\n") if propre(x)]
    tout = " ".join(lignes)
    for p in PRESTATIONS:
        i = sans_accent(tout).find(sans_accent(p))
        if i > 0:
            reste = tout[i + len(p):].strip(" -,")
            if reste:
                doutes.append("texte en trop")
            return tout[:i].strip(" -,"), p, doutes
    if len(lignes) >= 2:
        return lignes[0], " ".join(lignes[1:]), doutes + ["prestation inconnue"]
    m = tout.split(" ", 1)
    return m[0], m[1] if len(m) > 1 else "", doutes + ["prénom et prestation à séparer"]


def _passage(d, m, prenom, prestation, doutes):
    h = [int(m[1]), int(m[2] or 0), int(m[3]), int(m[4] or 0)]
    doutes = list(doutes)
    ok = h[0] < 24 and h[2] < 24 and h[1] < 60 and h[3] < 60
    if not ok:
        doutes.append("heure impossible")
    duree = (h[2] * 60 + h[3]) - (h[0] * 60 + h[1])
    if ok and duree <= 0:
        doutes.append("la fin précède le début")
    elif ok and (duree > 480 or h[1] % 5 or h[3] % 5):
        doutes.append("horaire inhabituel")
    if not prenom:
        doutes.append("prénom absent")
    elif not re.fullmatch(r"[^\W\d_]+(?:[ '\-’.][^\W\d_]+)*\.?", prenom):
        doutes.append("prénom inhabituel")
    if not prestation:
        doutes.append("prestation absente")
    return {"date": d.isoformat() if d else "", "debut": "%02d:%02d" % (h[0], h[1]), "fin": "%02d:%02d" % (h[2], h[3]),
            "prenom": prenom, "prestation": prestation, "doutes": doutes}


def _grille(lignes, semaine):
    """Une colonne par jour, plusieurs passages par case."""
    for i, l in enumerate(lignes[:4]):
        if sum(bool(DATE.search(propre(c))) for c in l) >= 2:
            break
    else:
        return None
    sortie = []
    for col, tete in enumerate(lignes[i]):
        txt = "\n".join(l[col] for l in lignes[i + 1:])
        ms = [m for m in PLAGE.finditer(txt.replace(DOUTE, "\u200b"))] if DOUTE not in txt else None
        # Positions calculees sur un texte ou le marqueur est garde, pour savoir quel passage est douteux
        if ms is None:
            brut, marques = "", []
            for c in txt:
                if c == DOUTE:
                    marques.append(len(brut))
                else:
                    brut += c
            ms = list(PLAGE.finditer(brut))
        else:
            brut, marques = txt, []
        if not ms:
            continue
        d, dd = _date(tete, semaine)
        for k, m in enumerate(ms):
            fin = ms[k + 1].start() if k + 1 < len(ms) else len(brut)
            prenom, prest, dq = _qui_quoi(brut[m.end():fin])
            if any(m.start() <= x < fin for x in marques):
                dq = dq + ["passage peu lisible"]
            sortie.append(_passage(d, m, prenom, prest, dd + dq))
    return sortie


def _liste(lignes, fusion, semaine):
    """Une ligne par passage."""
    sortie, cols, derniere = [], {}, None
    for i, l in enumerate(lignes):
        noms = [sans_accent(propre(c)) for c in l]
        if not cols and not any(PLAGE.search(propre(c)) for c in l):
            for j, n in enumerate(noms):
                for cle, mots in (("date", ("date", "jour")), ("h", ("horaire", "heure")), ("qui", ("interven", "prenom", "nom", "aide a")), ("quoi", ("presta", "tache", "mission", "nature"))):
                    if cle not in cols and n.startswith(mots):
                        cols[cle] = j
                        break
            if cols:
                continue
        jh = next((j for j, c in enumerate(l) if PLAGE.search(propre(c))), None)
        if jh is None:
            continue
        m = PLAGE.search(propre(l[jh]))
        doutes = ["horaire peu lisible"] if DOUTE in l[jh] else []
        jd = next((j for j, c in enumerate(l) if j != jh and DATE.search(propre(c))), None)
        if jd is not None:
            d, dd = _date(l[jd], semaine)
            derniere = d
            if (i, jd) in fusion:
                dd = dd + ["date reprise d'une case fusionnée"]
        else:
            d, dd = derniere, ["date reprise de la ligne du dessus"] if derniere else ["date absente"]
        doutes += dd
        if "qui" in cols and "quoi" in cols and max(cols["qui"], cols["quoi"]) < len(l):
            cq, cp = l[cols["qui"]], l[cols["quoi"]]
            if DOUTE in cq:
                doutes.append("prénom peu lisible")
            if DOUTE in cp:
                doutes.append("prestation peu lisible")
            prenom, prest = propre(cq), propre(cp)
            if PLAGE.search(prenom) or DATE.search(prenom):
                doutes.append("colonnes décalées")
            officiel = next((p for p in PRESTATIONS if sans_accent(p) == sans_accent(prest)), None)
            if officiel:
                prest = officiel
            elif prest:
                doutes.append("prestation inconnue")
        else:
            prenom, prest, dq = _qui_quoi("\n".join(c for j, c in enumerate(l) if j not in (jh, jd)))
            doutes += dq + ["colonnes sans titre"]
        sortie.append(_passage(d, m, prenom, prest, doutes))
    return sortie


def _proches(a, b):
    """Vrai si un seul caractere separe les deux prenoms (Ines / Inès, Noé / Noë)."""
    if a == b:
        return False
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    a, b = sorted((a, b), key=len)
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def lire(texte, connus=(), coupe=False):
    """connus : prenoms deja valides par l'aidant. Renvoie {passages, alertes}."""
    texte = html.unescape(re.sub(r"<[^<>]*>", lambda m: m[0].replace(DOUTE, ""), texte)) if "<" in texte else texte
    nu = texte.replace(DOUTE, "")
    alertes, semaine = [], None
    m = SEMAINE.search(nu)
    if m:
        try:
            a, b = dt.date(int(m[3]), int(m[2]), int(m[1])), dt.date(int(m[6]), int(m[5]), int(m[4]))
            if 0 <= (b - a).days <= 31:
                semaine = (a, b)
        except ValueError:
            pass
    if not semaine:
        alertes.append("Semaine non trouvée : vérifiez toutes les dates.")
    passages = []
    for lignes, fusion in _tables(texte):
        p = _grille(lignes, semaine)
        passages += p if p else _liste(lignes, fusion, semaine)
    # Contre-controle : chaque horaire present dans le texte doit avoir donne un passage
    vus = len(PLAGE.findall(re.sub(r"<[^>]*>", " ", nu)))
    if vus != len(passages):
        alertes.append("%d horaires lus mais %d passages reconnus : comparez avec la photo." % (vus, len(passages)))
    if not passages:
        alertes.append("Aucun passage reconnu.")
    if coupe:
        alertes.append("Lecture interrompue avant la fin : il peut manquer des passages.")
        if passages:
            passages[-1]["doutes"].append("fin de lecture")
    prenoms = [p["prenom"] for p in passages]
    cles = {}
    for p in passages:
        if any(_proches(p["prenom"], x) for x in set(prenoms) | set(connus)):
            p["doutes"].append("prénom proche d'un autre")
        elif connus and p["prenom"] and p["prenom"] not in connus:
            p["doutes"].append("prénom nouveau")
        cle = (p["date"], p["debut"], p["fin"], p["prenom"])
        if cle in cles:
            p["doutes"].append("passage en double")
        cles[cle] = 1
        p["doutes"] = list(dict.fromkeys(p["doutes"]))
    return {"passages": passages, "alertes": alertes}

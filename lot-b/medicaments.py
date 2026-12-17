"""Liste officielle des medicaments : mise a jour controlee, code de la boite, nom tape."""
import datetime as dt
import html
import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
import urllib.request

PAGE = os.environ.get("BDPM_PAGE", "https://base-donnees-publique.medicaments.gouv.fr/telechargement")
FICHIERS = os.environ.get("BDPM_FICHIERS", "https://base-donnees-publique.medicaments.gouv.fr/download/file/")
SOURCE = "Base de données publique des médicaments, base-donnees-publique.medicaments.gouv.fr"
NOMS = {"specialites": "CIS_bdpm.txt", "presentations": "CIS_CIP_bdpm.txt"}
PLANCHER = json.loads(os.environ.get("BDPM_PLANCHER", '{"specialites": 12000, "presentations": 15000}'))
ECART, RETARD = 0.05, 45
_verrou = threading.Lock()


class Refus(Exception):
    """Fichier refuse : l'ancienne liste reste en place."""


def ouvrir(chemin):
    b = sqlite3.connect(chemin, timeout=10)
    b.executescript("""
      CREATE TABLE IF NOT EXISTS medicament(cip13 TEXT PRIMARY KEY, nom TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS nom(nom TEXT PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS etat(cle TEXT PRIMARY KEY, valeur TEXT);
      CREATE TABLE IF NOT EXISTS enregistre(id INTEGER PRIMARY KEY, cip13 TEXT, nom TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS passage(id INTEGER PRIMARY KEY, date TEXT, debut TEXT, fin TEXT, prenom TEXT, prestation TEXT);
    """)
    return b


def etat(b):
    return dict(b.execute("SELECT cle, valeur FROM etat"))


def _noter(b, **kv):
    b.executemany("INSERT OR REPLACE INTO etat VALUES(?,?)", [(k, str(v)) for k, v in kv.items()])


# --- Controle et mise a jour -------------------------------------------------

def _get(url):
    r = urllib.request.Request(url, headers={"User-Agent": "essai-lot-b/1.0"})
    with urllib.request.urlopen(r, timeout=60) as f:
        return f.read(30_000_000)


def dates_publiees(page):
    """{'specialites': (date, Ko), ...}. Leve Refus si la page a change de forme."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
    sortie = {}
    for cle, titre in (("specialites", "spécialités"), ("presentations", "présentations")):
        m = re.search(r"Fichier des " + titre + r"\s*\(\s*Date de mise à jour\s*:\s*(\d\d/\d\d/\d{4})\s*,\s*([\d\s]+)Ko", t, re.I)
        if not m:
            raise Refus("la page officielle a changé de forme")
        sortie[cle] = (m[1], int(re.sub(r"\s", "", m[2])))
    return sortie


def decoder(brut):
    try:
        return brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        return brut.decode("cp1252", "strict")


def controler(cle, brut, avant=None, ko=None):
    """Renvoie les lignes utiles, ou leve Refus."""
    if ko and abs(len(brut) / 1024 - ko) > ko * ECART and abs(len(brut) / 1000 - ko) > ko * ECART:
        raise Refus("%s : taille différente de celle annoncée" % cle)
    try:
        texte = decoder(brut)
    except UnicodeDecodeError:
        raise Refus("%s : fichier illisible" % cle)
    lignes = [l.split("\t") for l in texte.splitlines() if l.strip()]
    n = len(lignes)
    if n < PLANCHER[cle]:
        raise Refus("%s : %d lignes, trop peu" % (cle, n))
    if avant and abs(n - avant) > avant * ECART:
        raise Refus("%s : %d lignes au lieu de %d environ" % (cle, n, avant))
    if cle == "specialites":
        bonnes = [(l[0].strip(), re.sub(r"\s+", " ", l[1]).strip()) for l in lignes if len(l) >= 3 and re.fullmatch(r"\d{8}", l[0].strip()) and l[1].strip()]
    else:
        bonnes = [(l[0].strip(), l[6].strip()) for l in lignes if len(l) >= 7 and re.fullmatch(r"\d{8}", l[0].strip()) and cle_ok(l[6].strip())]
    if len(bonnes) < n * 0.95:
        raise Refus("%s : colonnes inattendues" % cle)
    return n, bonnes


def installer(b, spec, pres, dates=None, ko=None, remplacer=True):
    """Controle les deux fichiers, puis remplace la liste en une seule fois."""
    e, ko = etat(b), ko or {}
    ns, s = controler("specialites", spec, int(e.get("n_specialites", 0)) or None, ko.get("specialites"))
    np_, p = controler("presentations", pres, int(e.get("n_presentations", 0)) or None, ko.get("presentations"))
    noms = dict(s)
    liste = {c: noms[cis] for cis, c in p if cis in noms}
    if len(liste) < len({c for _, c in p}) * 0.95:
        raise Refus("les deux fichiers ne correspondent pas")
    if not remplacer:
        return len(liste)
    with b:  # une seule operation : tout ou rien
        b.execute("DELETE FROM medicament")
        b.execute("DELETE FROM nom")
        b.executemany("INSERT INTO medicament VALUES(?,?)", liste.items())
        b.executemany("INSERT OR IGNORE INTO nom VALUES(?)", [(x,) for x in noms.values()])
        _noter(b, n_specialites=ns, n_presentations=np_, reussie=dt.date.today().isoformat(), incident="",
               **{"date_" + k: v for k, v in (dates or {}).items()})
    _index.clear()
    return len(liste)


def alerter(b, message):
    """Affiche l'incident et l'envoie a ALERTE_URL si elle existe."""
    with b:
        _noter(b, incident=message, incident_le=dt.datetime.now().isoformat(timespec="minutes"))
    url, parti = os.environ.get("ALERTE_URL"), False
    if url:
        try:
            r = urllib.request.Request(url, json.dumps({"titre": "Liste des médicaments", "message": message}).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(r, timeout=20) as f:
                parti = f.status < 300
        except OSError as e:
            print("alerte: echec", type(e).__name__, flush=True)
    with b:
        _noter(b, alerte_envoyee="oui" if parti else "non")
    return parti


def mettre_a_jour(chemin, get=_get):
    """Verification quotidienne. Renvoie un message clair."""
    with _verrou:
        b = ouvrir(chemin)
        try:
            with b:
                _noter(b, verifiee=dt.datetime.now().isoformat(timespec="minutes"))
            try:
                pub, e = dates_publiees(decoder(get(PAGE))), etat(b)
                dates = {k: v[0] for k, v in pub.items()}
                if all(e.get("date_" + k) == v for k, v in dates.items()):
                    if e.get("incident"):
                        with b:
                            _noter(b, incident="")
                    return "Liste déjà à jour."
                bruts = {k: get(FICHIERS + n) for k, n in NOMS.items()}
                n = installer(b, bruts["specialites"], bruts["presentations"], dates, {k: v[1] for k, v in pub.items()})
                return "Liste mise à jour : %d boîtes." % n
            except (Refus, OSError, UnicodeDecodeError) as x:
                msg = str(x) if isinstance(x, Refus) else "site officiel injoignable ou illisible"
                alerter(b, "Mise à jour refusée, ancienne liste gardée : " + msg)
                return "Mise à jour refusée, ancienne liste gardée : " + msg
        finally:
            b.close()


def essai_tronque(chemin, get=_get):
    """B5 : fichier officiel du jour, seconde moitie des lignes retiree."""
    with _verrou:
        b = ouvrir(chemin)
        try:
            avant = b.execute("SELECT count(*) FROM medicament").fetchone()[0]
            spec, pres = get(FICHIERS + NOMS["specialites"]), get(FICHIERS + NOMS["presentations"])
            lignes = pres.splitlines(True)
            try:
                installer(b, spec, b"".join(lignes[:len(lignes) // 2]))
                return {"refuse": False, "gardee": False, "alerte": False}
            except Refus as x:
                parti = alerter(b, "Essai B5, fichier tronqué exprès : " + str(x))
                apres = b.execute("SELECT count(*) FROM medicament").fetchone()[0]
                return {"refuse": True, "gardee": avant == apres and avant > 0, "alerte": parti}
        finally:
            b.close()


def retard(e):
    r = e.get("reussie")
    return None if not r else (dt.date.today() - dt.date.fromisoformat(r)).days


def surveiller(chemin):
    """Une verification par jour, et une alerte par jour au-dela de 45 jours sans mise a jour."""
    def boucle():
        while True:
            try:
                mettre_a_jour(chemin)
                b = ouvrir(chemin)
                j = retard(etat(b))
                if j is not None and j > RETARD:
                    alerter(b, "Aucune mise à jour réussie depuis %d jours." % j)
                b.close()
            except Exception as e:
                print("liste: echec", type(e).__name__, flush=True)
            time.sleep(86400)
    threading.Thread(target=boucle, daemon=True).start()


# --- Code de la boite --------------------------------------------------------

def cle_ok(c):
    """13 chiffres et chiffre de controle juste : une erreur sur un seul chiffre est toujours vue."""
    return bool(re.fullmatch(r"\d{13}", c)) and (10 - sum(int(x) * (3 if i % 2 else 1) for i, x in enumerate(c[:12])) % 10) % 10 == int(c[12])


def par_code(b, code):
    if not cle_ok(code):
        return None
    r = b.execute("SELECT nom FROM medicament WHERE cip13=?", (code,)).fetchone()
    return r[0] if r else None


# --- Nom tape ----------------------------------------------------------------

_index = {}


def norme(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s.replace("œ", "oe").replace("Œ", "OE")) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z0-9]+", " ", s.upper()).strip()


def racine(nom):
    """Nom sans dosage ni forme : 'DOLIPRANE 1000 mg, comprimé' -> 'DOLIPRANE'."""
    return re.split(r",|\s(?=\d)", nom.strip(), maxsplit=1)[0].strip()


def distance(a, b, maxi):
    """Nombre de fautes : lettre en trop, manquante, changee ou deux lettres inversees."""
    if abs(len(a) - len(b)) > maxi:
        return maxi + 1
    p2, p = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        c = [i]
        for j, y in enumerate(b, 1):
            v = min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (x != y))
            if p2 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                v = min(v, p2[j - 2] + 1)
            c.append(v)
        if min(c) > maxi:
            return maxi + 1
        p2, p = p, c
    return p[-1]


def proposer(b, tape):
    """Une seule proposition, ou rien. Jamais de remplacement automatique."""
    tape = re.sub(r"\s+", " ", tape).strip()
    if not _index:
        complets, racines = set(), {}
        for (n,) in b.execute("SELECT nom FROM nom"):
            complets.add(norme(n))
            r = racine(n)
            if len(norme(r)) >= 3:
                racines.setdefault(norme(r), r)
        _index.update(complets=complets, racines=racines)
    r = racine(tape)
    t = norme(r)
    if len(t) < 4 or norme(tape) in _index["complets"] or t in _index["racines"]:
        return None
    mots = t.split()
    if any(" ".join(mots[:k]) in _index["racines"] for k in range(1, len(mots))):
        return None
    maxi = 1 if len(t) < 8 else 2
    # Nom court : un second nom a deux fautes suffit pour ne rien proposer (ZOLTA : ZOLTAR ou ZOLTUM ?)
    marge = maxi + 1 if len(t) < 8 else maxi
    proches = [(distance(t, k, marge), v) for k, v in _index["racines"].items() if distance(t, k, marge) <= marge]
    if len(proches) != 1 or proches[0][0] > maxi:
        return None
    return proches[0][1] + tape[len(r):]

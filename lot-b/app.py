"""Essais du lot B. Donnees inventees seulement."""
import base64
import hmac
import json
import os

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import lecture
import medicaments as med

ICI = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("BASE_ESSAI", os.path.join(ICI, "essai.sqlite3"))
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
app.logger.disabled = True


@app.before_request
def acces():
    mdp = os.environ.get("ESSAI_MOT_DE_PASSE", "")
    if len(mdp) < 12:
        return Response("Variable ESSAI_MOT_DE_PASSE absente ou trop courte (12 caractères au moins).", 503)
    a = request.authorization
    if not a or not hmac.compare_digest((a.password or "").encode(), mdp.encode()):
        return Response("Accès réservé", 401, {"WWW-Authenticate": 'Basic realm="Essai lot B"'})
    if request.method != "GET" and request.headers.get("X-Essai") != "1":
        return Response("Refusé", 403)


@app.after_request
def entetes(r):
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
    r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                                            "script-src 'self' 'wasm-unsafe-eval'; frame-ancestors 'none'")
    return r


@app.errorhandler(Exception)
def erreur(e):
    if isinstance(e, HTTPException):
        return jsonify(message="Demande refusée."), e.code
    print("application: echec", type(e).__name__, flush=True)  # jamais le contenu
    return jsonify(message="Une erreur est survenue."), 500


@app.get("/")
def accueil():
    return send_from_directory(os.path.join(ICI, "static"), "index.html")


@app.get("/static/<path:f>")
def fichiers(f):
    return send_from_directory(os.path.join(ICI, "static"), f)


# --- Planning (B1, B2, B3)

@app.post("/api/lecture")
def lire_photo():
    if not lecture.active():
        return jsonify(message="La lecture est arrêtée (variable LECTURE)."), 503
    photo = request.get_data(cache=False)  # corps brut : aucun fichier temporaire
    if photo[:3] != b"\xff\xd8\xff":
        return jsonify(message="Photo illisible."), 400
    try:
        connus = json.loads(base64.b64decode(request.headers.get("X-Connus", "") or "W10="))
        connus = [str(x)[:60] for x in connus][:60]
    except ValueError:
        connus = []
    jid = lecture.lancer(photo, connus, request.headers.get("X-Panne") == "1")
    return (jsonify(id=jid), 202) if jid else (jsonify(message="Une lecture est déjà en cours."), 429)


@app.get("/api/lecture/<jid>")
def suivre(jid):
    return jsonify(lecture.resultat(jid))


@app.post("/api/passages")
def valider():
    ps = request.get_json()["passages"][:100]
    b = med.ouvrir(BASE)
    with b:
        b.executemany("INSERT INTO passage(date,debut,fin,prenom,prestation) VALUES(?,?,?,?,?)",
                      [tuple(str(p.get(k, ""))[:80] for k in ("date", "debut", "fin", "prenom", "prestation")) for p in ps])
    b.close()
    return jsonify(inscrits=len(ps))


@app.delete("/api/passages")
def vider():
    b = med.ouvrir(BASE)
    with b:
        b.execute("PRAGMA secure_delete=ON")
        b.execute("DELETE FROM passage")
        b.execute("DELETE FROM enregistre")
    b.execute("VACUUM")
    b.close()
    return jsonify(ok=True)


@app.post("/api/trace")
def trace():
    """B3 : cherche dans les fichiers du conteneur les mots et des morceaux de la photo elle-meme.

    Une photo gardee en fichier ne contient pas le mot « TRACE-B3 » : ce sont des points, pas du texte.
    """
    d = request.get_json()
    photo = base64.b64decode(d.get("photo", ""))
    motifs = [("mot", m.encode(c)) for m in d.get("mots", [])[:10] if len(m) >= 4 for c in ("utf-8", "utf-16-le", "latin-1")]
    for i in range(1, 6):
        p = len(photo) * i // 6
        if len(photo) > 600:
            motifs.append(("photo", photo[p:p + 32]))
            motifs += [("photo", base64.b64encode(photo[p + k:p + k + 60])[4:60]) for k in range(3)]
    racines = {os.path.realpath(x) for x in (ICI, "/tmp", "/var/tmp", "/dev/shm", os.path.expanduser("~"), os.getcwd())}
    racines = [r for r in racines if not any(r != s and r.startswith(s.rstrip("/") + "/") for s in racines)]
    lus, trouves, illisibles, ou = 0, {"base": 0, "fichiers": 0}, 0, []
    livres = os.path.join(ICI, "modele"), os.path.join(ICI, "static"), os.path.join(ICI, "tests")
    for racine in racines:
        for dos, sous, noms in os.walk(racine):
            sous[:] = [s for s in sous if os.path.join(dos, s) not in livres and s not in (".git", "node_modules", "site-packages", "python3", "__pycache__")]
            for n in noms:
                f = os.path.join(dos, n)
                if os.path.islink(f) or not os.path.isfile(f) or (dos == ICI and n.endswith((".py", ".md"))):
                    continue
                try:
                    if os.path.getsize(f) > 300_000_000:
                        illisibles += 1
                        continue
                    with open(f, "rb") as h:
                        data = h.read()
                except OSError:
                    illisibles += 1
                    continue
                lus += 1
                if any(m in data for _, m in motifs):
                    trouves["base" if f.startswith(BASE) else "fichiers"] += 1
                    ou.append(f)
    return jsonify(base=trouves["base"], fichiers=trouves["fichiers"], lus=lus, non_lus=illisibles, ou=ou[:5])


# --- Medicaments (B4, B5). Les noms passent dans le corps, jamais dans l'adresse : l'hebergeur journalise les adresses.

@app.post("/api/medicament")
def medicament():
    t = str(request.get_json().get("texte", ""))[:200].strip()
    b = med.ouvrir(BASE)
    try:
        if not b.execute("SELECT 1 FROM medicament LIMIT 1").fetchone():
            return jsonify(type="vide", message="Liste officielle absente. Écrivez le nom.")
        chiffres = "".join(t.split())
        if chiffres.isdigit():
            if len(chiffres) != 13:
                return jsonify(type="inconnu", message="Le code compte 13 chiffres, vous en avez saisi %d." % len(chiffres))
            nom = med.par_code(b, chiffres)
            return jsonify(type="code", nom=nom) if nom else jsonify(type="inconnu", message="Code non trouvé. Vérifiez les chiffres ou écrivez le nom.")
        return jsonify(type="nom", nom=t, proposition=med.proposer(b, t))
    finally:
        b.close()


@app.get("/api/liste")
def liste():
    b = med.ouvrir(BASE)
    e = med.etat(b)
    n = b.execute("SELECT count(*) FROM medicament").fetchone()[0]
    b.close()
    return jsonify(boites=n, etat=e, jours=med.retard(e), source=med.SOURCE, alerte_prete=bool(os.environ.get("ALERTE_URL")),
                   lecture=lecture.active(), lecture_prete=lecture.active() and lecture.prete())


@app.post("/api/liste/maj")
def maj():
    return jsonify(message=med.mettre_a_jour(BASE))


@app.post("/api/liste/tronque")
def tronque():
    return jsonify(med.essai_tronque(BASE))


if os.environ.get("ESSAI_SANS_TACHES") != "1":
    lecture.demarrer()
    med.surveiller(BASE)

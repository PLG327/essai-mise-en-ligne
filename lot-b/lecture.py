"""Lecture de la photo par LightOnOCR (llama-server), en memoire seulement.

La photo n'est ni ecrite sur disque, ni envoyee hors du conteneur, ni journalisee.
"""
import base64
import http.client
import json
import os
import resource
import secrets
import subprocess
import threading
import time

from planning import DOUTE, lire

PORT = int(os.environ.get("LECTURE_PORT", "8091"))
DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modele")
SEUIL = float(os.environ.get("SEUIL_DOUTE", "0.90"))   # assurance minimale par morceau lu
MAX_MOTS = int(os.environ.get("LECTURE_MAX", "1500"))  # coupe une lecture qui tourne en boucle
DELAI = int(os.environ.get("LECTURE_DELAI", "600"))
GARDE = 600                                            # oubli d'un resultat non retire

_verrou, _jobs, _proc = threading.Lock(), {}, None
_garde = threading.Lock()


def active():
    return os.environ.get("LECTURE", "0") == "1"


def demarrer():
    """Lance le service de lecture s'il ne tourne pas. Sorties jetees : elles pourraient contenir du texte lu."""
    global _proc
    if not active() or os.environ.get("LECTURE_EXTERNE") == "1":
        return
    if _proc and _proc.poll() is None:
        return
    n = os.environ.get("FILS") or str(min(4, os.cpu_count() or 2))
    exe = os.path.join(DOSSIER, "bin", "llama-server")
    cmd = [exe, "-m", os.path.join(DOSSIER, "texte.gguf"), "--mmproj", os.path.join(DOSSIER, "vision.gguf"),
           "--host", "127.0.0.1", "--port", str(PORT), "-t", n, "-tb", n, "-c", "4096", "-b", "512", "-ub", "256", "-np", "1",
           "--cache-ram", "0", "--no-ui", "--no-slots", "--log-disable"]
    if os.environ.get("IMAGE_JETONS"):  # rattrapage de B1 : 1300 allege l'image, donc le temps et la memoire
        cmd += ["--image-max-tokens", os.environ["IMAGE_JETONS"]]
    env = {k: v for k, v in os.environ.items() if k != "ESSAI_MOT_DE_PASSE"}
    env["LD_LIBRARY_PATH"] = os.path.join(DOSSIER, "bin") + ":" + env.get("LD_LIBRARY_PATH", "")
    _proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, cwd=DOSSIER,
                             preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))


def prete():
    try:
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
        c.request("GET", "/health")
        return c.getresponse().status == 200
    except OSError:
        return False


def memoire_mo():
    """Memoire maximale, service de lecture et application compris (Mo)."""
    total = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    if _proc:
        try:
            with open("/proc/%d/status" % _proc.pid) as f:
                total += next(int(l.split()[1]) for l in f if l.startswith("VmHWM")) / 1024
        except (OSError, StopIteration):
            pass
    return round(total)


def _demander(photo):
    corps = json.dumps({
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(photo).decode()}}]}],
        "temperature": 0, "max_tokens": MAX_MOTS, "logprobs": True, "top_logprobs": 1, "cache_prompt": False})
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=DELAI)
    c.request("POST", "/v1/chat/completions", corps, {"Content-Type": "application/json"})
    r = c.getresponse()
    data = r.read()
    if r.status != 200:
        raise RuntimeError("service")  # le message d'origine n'est jamais repris
    rep = json.loads(data)["choices"][0]
    return rep["message"]["content"] or "", (rep.get("logprobs") or {}).get("content") or [], rep.get("finish_reason") == "length"


def marquer(texte, jetons):
    """Insere DOUTE devant les morceaux lus avec une assurance inferieure au seuil."""
    import math
    if not jetons:
        return texte
    brut = b""
    for j in jetons:
        b = bytes(j["bytes"]) if j.get("bytes") else j.get("token", "").encode()
        if math.exp(min(j.get("logprob", 0), 0)) < SEUIL and any(c.isalnum() for c in b.decode("utf-8", "replace")):
            b = DOUTE.encode() + b
        brut += b
    t = brut.decode("utf-8", "replace")
    return t if t.replace(DOUTE, "").strip() == texte.strip() else texte


def _travail(jid, photo, connus, panne):
    debut = time.monotonic()
    res = {"etat": "erreur", "message": "La lecture a échoué. Reprenez la photo."}
    try:
        demarrer()
        while not prete():
            if time.monotonic() - debut > 120:
                raise RuntimeError("demarrage")
            time.sleep(1)
        debut = time.monotonic()
        if panne and _proc:  # essai B3 : le service de lecture est coupe en plein travail
            threading.Timer(3, _proc.kill).start()
        texte, jetons, coupe = _demander(photo)
        if panne:
            raise RuntimeError("panne")
        del photo
        res = dict(lire(marquer(texte, jetons), connus, coupe), etat="fini", assurance=bool(jetons), mots=len(jetons))
        del texte, jetons
    except Exception as e:  # seul le type est note, jamais le contenu
        print("lecture: echec", type(e).__name__, flush=True)
    finally:
        res.update(secondes=round(time.monotonic() - debut, 1), memoire_mo=memoire_mo())
        with _garde:
            if jid in _jobs:
                _jobs[jid] = {"t": time.monotonic(), "res": res}
        _verrou.release()


def lancer(photo, connus, panne=False):
    """Renvoie un numero de lecture, ou None si une lecture est deja en cours."""
    if not _verrou.acquire(blocking=False):
        return None
    jid = secrets.token_urlsafe(12)
    with _garde:
        for k in [k for k, v in _jobs.items() if time.monotonic() - v["t"] > GARDE]:
            del _jobs[k]
        _jobs[jid] = {"t": time.monotonic() + DELAI, "res": None}
    threading.Thread(target=_travail, args=(jid, photo, connus, panne), daemon=True).start()
    return jid


def resultat(jid):
    """Rend le resultat une seule fois, puis l'oublie."""
    with _garde:
        j = _jobs.get(jid)
        if not j:
            return {"etat": "inconnu", "message": "Lecture interrompue. Reprenez la photo."}
        if j["res"] is None:
            return {"etat": "en cours"}
        del _jobs[jid]
        return j["res"]

"""Parcours complets dans un navigateur, avec un faux lecteur et un faux site officiel. Usage : python3 e2e.py dossier_photos trace.jpg sorties"""
import http.server, io, os, re, signal, subprocess, sys, threading, time, urllib.request
ICI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [ICI, os.path.join(ICI, "..")]
import test_lot_b as T
from PIL import Image
import piexif
from playwright.sync_api import sync_playwright
photos, trace, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True); RAC = os.path.join(ICI, "..")
class Site(http.server.BaseHTTPRequestHandler):
    alertes = []
    def log_message(self, *a): pass
    def do_GET(self):
        n = self.path.rsplit("/", 1)[1]; b = {"telechargement": T.page(), "CIS_bdpm.txt": T.S, "CIS_CIP_bdpm.txt": T.P}[n]
        self.send_response(200); self.end_headers(); self.wfile.write(b)
    def do_POST(self): Site.alertes.append(self.rfile.read(int(self.headers["Content-Length"])).decode()); self.send_response(200); self.end_headers()
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8092), Site).serve_forever, daemon=True).start()
base = out + "/essai.sqlite3"; journal = out + "/journal.txt"
for f in (base, journal):
    if os.path.exists(f): os.remove(f)
env = dict(os.environ, ESSAI_MOT_DE_PASSE="motdepasse-essai", LECTURE="1", LECTURE_EXTERNE="1", BASE_ESSAI=os.path.realpath(base), PYTHONUNBUFFERED="1",
           BDPM_PAGE="http://127.0.0.1:8092/telechargement", BDPM_FICHIERS="http://127.0.0.1:8092/", ALERTE_URL="http://127.0.0.1:8092/alerte", NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
def lancer():
    p = subprocess.Popen(["gunicorn", "app:app", "--workers", "1", "--threads", "8", "--bind", "127.0.0.1:8090", "--worker-tmp-dir", "/dev/shm", "--log-level", "warning"], cwd=RAC, env=env, stdout=open(journal, "ab"), stderr=subprocess.STDOUT, start_new_session=True); time.sleep(4); return p
def regle(n, m): urllib.request.urlopen("http://127.0.0.1:8091/regle/%s/%s" % (n, m)).read()
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
faux = subprocess.Popen([sys.executable, ICI + "/faux_lecteur.py"], env=env); srv = lancer(); R = []
def attend(p, expr, timeout=30000):
    """La page interdit l'evaluation de texte (securite) : on interroge depuis l'exterieur."""
    fin = time.time() + timeout / 1000
    while not p.evaluate("(()=>{try{return !!(%s)}catch(e){return false}})()" % expr):
        if time.time() > fin: raise TimeoutError(expr)
        time.sleep(.1)
def note(n, ok, d=""): R.append(ok); print(("OK    " if ok else "ECHEC ") + n, d, flush=True)
# Video de camera : un carre de points GS1 avec lot, peremption et numero de serie
subprocess.run(["node", "-e", """const b=require('/tmp/zx/node_modules/bwip-js');b.toBuffer({bcid:'gs1datamatrix',text:'(01)0%s(17)280131(10)LOT42(21)SERIE99',scale:6,paddingwidth:20,paddingheight:20,backgroundcolor:'FFFFFF'}).then(x=>require('fs').writeFileSync('%s/dm.png',x))""" % (T.code(0), out)], check=True)
f = Image.new("RGB", (1280, 720), (150, 140, 130)); dm = Image.open(out + "/dm.png").convert("RGB").resize((260, 260)).rotate(12, expand=True, fillcolor=(150, 140, 130)); f.paste(dm, (500, 200)); f.save(out + "/cam.png")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", out + "/cam.png", "-t", "2", "-r", "10", "-pix_fmt", "yuv420p", out + "/cam.y4m"], check=True)
gps = []
for i, (w, h, o) in enumerate([(4032, 3024, 6), (4032, 3024, 6), (4032, 3024, 1), (4032, 3024, 3), (3024, 4032, 1)]):
    im = Image.effect_noise((w // 4, h // 4), 60).resize((w, h)).convert("RGB"); im.paste((255, 0, 0), (0, 0, w // 3, h // 3))
    ex = piexif.dump({"0th": {piexif.ImageIFD.Orientation: o, piexif.ImageIFD.Model: b"Essai"}, "GPS": {1: b"N", 2: ((48, 1), (30, 1), (0, 1)), 3: b"W", 4: ((2, 1), (40, 1), (0, 1))}}); p = "%s/gps%d.jpg" % (out, i); im.save(p, quality=90, exif=ex); gps.append(p)
try:
    with sync_playwright() as pw:
        nav = pw.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--use-file-for-fake-video-capture=" + out + "/cam.y4m"])
        cx = nav.new_context(**{**pw.devices["Pixel 7"], "http_credentials": {"username": "x", "password": "motdepasse-essai"}}); p = cx.new_page(); err = []; ext = []
        p.on("pageerror", lambda e: err.append(str(e))); p.on("request", lambda r: ext.append(r.url) if not r.url.startswith(("http://127.0.0.1:8090", "blob:")) else None)
        sans = nav.new_context().new_page(); note("Accès sans mot de passe refusé", sans.goto("http://127.0.0.1:8090/").status == 401)
        p.goto("http://127.0.0.1:8090/"); etat = p.locator("#p-etat")
        # B2
        regle(4, "doute"); p.set_input_files("#p-photo", photos + "/planning_04.jpg"); p.wait_for_selector("#p-cadre:visible"); p.screenshot(path=out + "/1_cadre.png")
        regle(1, "doute"); b = p.locator("#p-toile").bounding_box(); p.mouse.move(b["x"] + b["width"] * .96, b["y"] + b["height"] * .96); p.mouse.down(); p.mouse.move(b["x"] + b["width"] * .95, b["y"] + b["height"] * .5); p.mouse.up()
        p.click("#p-lire"); p.wait_for_selector("#p-verif:visible", timeout=20000); p.screenshot(path=out + "/2_verifier.png", full_page=True)
        dim = p.evaluate("[...document.querySelectorAll('#p-image')].map(i=>[i.naturalWidth,i.naturalHeight])[0]"); note("Cadrage et 1 540 px au plus", max(dim) <= 1540 and dim[1] / dim[0] < .9, dim)
        note("Passage lu avec peu d'assurance signalé", p.locator(".passage.doute").count() >= 1)
        p.click("#p-valider"); note("Validation bloquée sans comparaison", "Comparez" in etat.inner_text()); p.check("#p-vu"); p.click("#p-valider"); attend(p, "document.querySelector('#p-etat').textContent.includes('inscrits')"); note("Passages inscrits après validation", "8 passages" in etat.inner_text())
        regle(1, "suite"); p.click("nav a[href='#controles']"); p.set_input_files("#c-serie", [photos + "/planning_%02d.jpg" % i for i in range(1, 11)]); attend(p, "document.querySelector('#c-b2 p').textContent.includes('Seuil')", timeout=90000); t = p.inner_text("#c-b2 p"); note("Série de 10 plannings comparée", "69 exacts sur 69" in t, t)
        # B3
        p.click("#c-vider"); attend(p, "document.querySelector('#c-vider').textContent.includes('effacés')")
        def chercher():
            p.evaluate("document.querySelector('#c-b3').textContent=''"); p.click("#c-chercher"); attend(p, "document.querySelector('#c-b3').textContent.includes('Base :')"); return p.inner_text("#c-b3 p")
        def envoyer(): p.set_input_files("#c-trace", trace)
        def vide(t): return "Base : 0 trace. Fichiers : 0 trace" in t
        regle(1, "ok"); envoyer(); attend(p, "document.querySelector('#c-b3').textContent.includes('réussie')", timeout=20000); t = chercher(); note("B3 lecture réussie", vide(t), t)
        regle(1, "erreur"); p.check("#c-panne"); envoyer(); attend(p, "document.querySelector('#c-b3').textContent.includes('échoué')", timeout=20000); t = chercher(); note("B3 lecture en erreur", vide(t), t); p.uncheck("#c-panne")
        regle(1, "lent"); envoyer(); attend(p, "document.querySelector('#c-b3').textContent.includes('en cours')", timeout=20000); os.killpg(srv.pid, signal.SIGKILL); faux.kill(); srv.wait(); faux = subprocess.Popen([sys.executable, ICI + "/faux_lecteur.py"], env=env); srv = lancer(); attend(p, "document.querySelector('#c-b3').textContent.includes('interrompue')", timeout=40000); t = chercher(); note("B3 arrêt forcé", vide(t), t)
        j = open(journal, "rb").read(); note("B3 journaux", b"TRACE-B3" not in j and "Gwena".encode() not in j and b"medicament" not in j, "%d octets : %s" % (len(j), j.decode()[:150].replace("\n", " / ")))
        tm = "/tmp/temoin_b3.bin"; o = p.evaluate("async()=>[...new Uint8Array(await tracee.arrayBuffer())]"); open(tm, "wb").write(bytes(o)); t = chercher(); note("B3 témoin : une photo laissée exprès est bien trouvée", "Fichiers : 1 trace" in t, t)
        open(tm, "w").write("TRACE-B3"); t = chercher(); note("B3 témoin : un mot laissé exprès est bien trouvé", "Fichiers : 1 trace" in t, t); os.remove(tm)
        # B4
        p.click("nav a[href='#boite']"); p.click("#b-scan"); p.wait_for_selector("#b-rep .fiche", timeout=20000); t = p.inner_text("#b-rep b"); note("B4 carré de points lu par la caméra simulée", t == T.MARQUES[0], p.evaluate("bilan.b4.lus[0].toFixed(1)") + " s"); p.screenshot(path=out + "/3_boite.png"); p.click("text=Oui, valider")
        p.fill("#b-texte", "Dolipranne"); p.click("#b-ok"); p.wait_for_selector("text=Vouliez-vous dire"); p.screenshot(path=out + "/4_proposition.png"); note("B4 une seule proposition", "DOLIPRANE ?" in p.inner_text("#b-rep")); p.click("text=Garder"); note("B4 proposition ignorée", p.inner_text("#b-rep b") == "Dolipranne")
        c = T.code(6); p.fill("#b-texte", c[:8] + str((int(c[8]) + 1) % 10) + c[9:]); p.click("#b-ok"); p.wait_for_selector("text=Code non trouvé"); note("B4 code faux refusé", True)
        # B5
        p.click("nav a[href='#controles']"); p.click("#c-tronque"); p.wait_for_selector("text=Fichier refusé"); t = p.inner_text("#c-liste"); note("B5 fichier tronqué", "ancienne liste gardée, alerte envoyée" in t and len(Site.alertes) == 1, Site.alertes)
        # B6
        p.click("nav a[href='#retour']"); p.fill("#r-texte", "Essai"); p.click("#r-juste"); note("B6 mesure", "1 justes sur 1" in p.inner_text("#r-res")); p.screenshot(path=out + "/5_retour.png")
        # B7
        p.click("nav a[href='#photos']"); p.set_input_files("#f-photos", gps); attend(p, "bilan.b7.length===5", timeout=60000); r = p.evaluate("bilan.b7"); d = p.evaluate("[...document.querySelectorAll('#f-res img')].map(i=>[i.naturalWidth,i.naturalHeight])")
        coin = p.evaluate("""[...document.querySelectorAll('#f-res img')].map(i=>{const c=document.createElement('canvas');c.width=i.naturalWidth;c.height=i.naturalHeight;const g=c.getContext('2d');g.drawImage(i,0,0);const f=(x,y)=>{const a=g.getImageData(x*c.width,y*c.height,1,1).data;return a[0]>200&&a[1]<90};return [f(.1,.1),f(.9,.1),f(.1,.9),f(.9,.9)].indexOf(true)})""")
        note("B7 cinq photos", all(x["ok"] and x["avant"] for x in r), "%s %s Ko" % (d, [x["poids"] // 1024 for x in r])); note("B7 sens correct", coin == [1, 1, 0, 3, 0], coin)
        p.click("nav a[href='#controles']"); p.click("#c-bilan"); print(p.input_value("#c-texte")); p.screenshot(path=out + "/6_controles.png", full_page=True)
        note("Aucun débordement à 320 px", (p.set_viewport_size({"width": 320, "height": 700}), all(p.evaluate("h=>{location.hash=h;onglet();return document.documentElement.scrollWidth<=320}", h) for h in ("planning", "boite", "retour", "photos", "controles")))[1])
        note("Aucun appel extérieur, aucune erreur de page", not ext and not err, (ext, err)); nav.close()
finally:
    faux.kill(); os.killpg(srv.pid, signal.SIGKILL)
print("%d contrôles réussis sur %d" % (sum(R), len(R))); sys.exit(not all(R))

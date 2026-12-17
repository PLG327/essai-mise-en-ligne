import os, random, sys, unittest
ICI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [ICI, os.path.join(ICI, "..")]
from outils_test import FORMES, attendus, grille, liste_html
from planning import DOUTE, lire
import medicaments as med
from lecture import marquer

A = attendus()
def cles(ps): return sorted((p["date"], p["debut"], p["fin"], p["prenom"], p["prestation"]) for p in ps)
def vrais(ps): return sorted((p[0].isoformat(),) + p[1:] for p in ps)

class Planning(unittest.TestCase):
    def test_toutes_formes(self):
        self.assertEqual(sum(map(len, A.values())), 69)
        for nom, f in FORMES.items():
            for photo, ps in A.items():
                with self.subTest(forme=nom, photo=photo):
                    r = lire(f(ps))
                    self.assertEqual(cles(r["passages"]), vrais(ps)); self.assertEqual(r["alertes"], [])
                    self.assertEqual([p["doutes"] for p in r["passages"] if p["doutes"]], [])
    def faux_signale(self, t, vrai):
        r = lire(t); v = vrais(vrai)
        for p in r["passages"]:
            if (p["date"], p["debut"], p["fin"], p["prenom"], p["prestation"]) not in v: self.assertTrue(p["doutes"], p)
        return r
    def test_jour_ou_date_faux(self):
        ps = A["planning_01.jpg"]; self.faux_signale(liste_html(ps).replace("mardi 05/01", "mardi 06/01"), ps)
        self.faux_signale(liste_html(ps).replace("mardi 05/01", "mardi 05/07"), ps)
    def test_heures_fausses(self):
        ps = A["planning_01.jpg"]
        for a, b in (("08h30 - 09h30", "08h30 - 08h10"), ("08h30 - 09h30", "28h30 - 09h30"), ("08h30 - 09h30", "08h37 - 09h30")): self.faux_signale(liste_html(ps).replace(a, b), ps)
    def test_passage_perdu_alerte(self):
        t = liste_html(A["planning_01.jpg"]).replace("08h30 - 09h30", "illisible"); r = lire(t); self.assertEqual(len(r["passages"]), 7)
        t2 = grille(A["planning_04.jpg"]).replace("</table>", "</table>\n14:00-15:00 Zoé"); self.assertTrue(lire(t2)["alertes"])
    def test_prenom_proche(self):
        r = lire(liste_html(A["planning_10.jpg"]).replace("Anaïs", "Anais", 1)); self.assertTrue([p for p in r["passages"] if p["prenom"] == "Anais"][0]["doutes"])
    def test_coupe(self):
        t = liste_html(A["planning_01.jpg"]); r = lire(t[:int(len(t) * .7)], coupe=True); self.assertTrue(r["alertes"])
    def test_vide(self): self.assertTrue(lire("Page blanche")["alertes"])
    def test_colonnes_inversees(self):
        t = liste_html(A["planning_01.jpg"]).replace("<th>Intervenant</th><th>Prestation</th>", "<th>Prestation</th><th>Intervenant</th>")
        self.assertTrue(all(p["doutes"] for p in lire(t)["passages"]))
    def test_marque_de_doute(self):
        for f in FORMES.values():
            r = lire(f(A["planning_04.jpg"]).replace("Solène", DOUTE + "Solène", 1))
            self.assertEqual([p["prenom"] for p in r["passages"] if p["doutes"]], ["Solène"]); self.assertNotIn(DOUTE, str(r))
    def test_marquer(self):
        j = [{"bytes": list("No".encode()), "logprob": -0.01}, {"bytes": [0xc3], "logprob": -0.0}, {"bytes": [0xa9], "logprob": -0.0}, {"bytes": list(b" 18"), "logprob": -2}]
        self.assertEqual(marquer("Noé 18", j), "Noé" + DOUTE + " 18")

# Extrait invente dans la forme de la liste officielle (noms de marques du jeu d'essai, codes inventes)
MARQUES = ["DOLIPRANE 1000 mg, comprimé", "DOLIPRANE 2,4 POUR CENT, suspension buvable", "DOLIPRANETABS 1000 mg, comprimé", "DOLIPRANECAPS 1000 mg, gélule", "DOLIPRANELIQUIZ 300 mg, suspension", "DOLIRHUME, comprimé",
  "EFFERALGAN 1 g, comprimé effervescent", "EFFERALGANMED 500 mg, gélule", "EFFERALGAN CODEINE, comprimé", "SPASFON, comprimé enrobé", "SPASFON LYOC 80 mg, lyophilisat", "GAVISCON, suspension buvable", "GAVISCONELL MENTHE, comprimé", "SMECTA 3 g, poudre", "SMECTALIA 3 g, poudre", "SMECTAGO 3 g, suspension",
  "ZOLTUM 10 mg, gélule", "ZOLTAR 10 mg, gélule", "PARACETAMOL BIOGARAN 500 mg, comprimé"]
def code(i):
    c = "34009" + "%07d" % i; return next(c + str(k) for k in range(10) if med.cle_ok(c + str(k)))
def fichiers(n=12500):
    s, p = [], []
    for i in range(n):
        nom = MARQUES[i] if i < len(MARQUES) else "XQ" + "".join(chr(65 + (i // 17 ** k) % 17) for k in range(6)) + " 5 mg, comprimé"
        s.append("%08d\t%s\tcomprimé\torale\tAutorisation active\tProc\tCommercialisée\t01/01/2000\t\t\tLABO\tNon" % (60000000 + i, nom))
        for j in range(2 if i < n // 3 else 1): p.append("%08d\t%07d\tplaquette\tactive\tDéclaration\t01/01/2000\t%s\toui\t65%%\t1,00\t" % (60000000 + i, i, code(i * 2 + j)))
    return "\r\n".join(s).encode("cp1252"), "\r\n".join(p).encode("utf-8")
S, P = fichiers()
def page(d1="30/11/2026", d2="17/12/2026", s=S, p=P):
    return ("<li>Fichier des spécialités (Date de mise à jour : %s, %d Ko)</li><li>Fichier des présentations (Date de mise à jour : %s, %d Ko)</li>" % (d1, len(s) / 1024, d2, len(p) / 1024)).encode()

class Medicaments(unittest.TestCase):
    def setUp(self):
        self.f = "/dev/shm/t%d.sqlite3" % os.getpid()
        if os.path.exists(self.f): os.remove(self.f)
        med._index.clear(); med.PLANCHER.update(specialites=12000, presentations=15000)
        self.site = {"telechargement": page(), "CIS_bdpm.txt": S, "CIS_CIP_bdpm.txt": P}; self.get = lambda u: self.site[u.rsplit("/", 1)[1]]
        self.m = med.mettre_a_jour(self.f, self.get); self.b = med.ouvrir(self.f)
    def tearDown(self): self.b.close(); os.remove(self.f)
    def n(self): return self.b.execute("select count(*) from medicament").fetchone()[0]
    def test_normale(self): self.assertIn("mise à jour :", self.m); self.assertEqual(self.n(), P.count(b"\n") + 1); self.assertIn("déjà", med.mettre_a_jour(self.f, self.get))
    def test_codes(self):
        self.assertEqual(med.par_code(self.b, code(0)), MARQUES[0]); c = code(6)
        for i in range(13):
            for k in "0123456789":
                if k != c[i]: self.assertIsNone(med.par_code(self.b, c[:i] + k + c[i + 1:]))
    def test_fautes(self):
        for t, v in (("Dolipranne", "DOLIPRANE"), ("Eferalgan", "EFFERALGAN"), ("Spafon", "SPASFON"), ("Gavisconne", "GAVISCON"), ("Smekta", "SMECTA")): self.assertEqual(med.proposer(self.b, t), v, t)
    def test_justes(self):
        for t in MARQUES + ["doliprane", "Doliprane 500", "spasfon lyoc", "Efferalgan codéïne"]: self.assertIsNone(med.proposer(self.b, t), t)
    def test_ambigu_ou_loin(self):
        for t in ("Zolta", "Zoltam", "Zolt", "abc", "Vitamine maison", "pilulier du matin"): self.assertIsNone(med.proposer(self.b, t), t)
    def refuse(self, **site):
        n = self.n(); self.site.update({"telechargement": page("01/01/2027", "01/01/2027", site.get("CIS_bdpm.txt", S), site.get("CIS_CIP_bdpm.txt", P))}, **site)
        self.assertIn("refusée", med.mettre_a_jour(self.f, self.get)); self.assertEqual(self.n(), n); self.assertTrue(med.etat(self.b)["incident"])
    def test_tronque(self):
        l = P.splitlines(True); self.refuse(**{"CIS_CIP_bdpm.txt": b"".join(l[:len(l) // 2])})
        self.assertEqual(med.essai_tronque(self.f, lambda u: self.site.get(u.rsplit("/", 1)[1]) if "CIP" not in u else P), {"refuse": True, "gardee": True, "alerte": False})
    def test_html_a_la_place(self): self.refuse(**{"CIS_bdpm.txt": b"<html>Le site a demenage</html>"})
    def test_colonnes_changees(self): self.refuse(**{"CIS_CIP_bdpm.txt": P.replace(b"\t", b";")})
    def test_page_changee(self): self.site["telechargement"] = b"Info Medicament"; self.assertIn("changé de forme", med.mettre_a_jour(self.f, self.get))
    def test_sorti_de_la_liste(self):
        self.b.execute("INSERT INTO enregistre(cip13,nom) VALUES(?,?)", (code(0), MARQUES[0])); self.b.commit()
        s = b"\r\n".join(S.splitlines()[1:]); p = b"\r\n".join(P.splitlines()[2:])
        self.site = {"telechargement": page("01/01/2027", "01/01/2027", s, p), "CIS_bdpm.txt": s, "CIS_CIP_bdpm.txt": p}
        self.assertIn("mise à jour :", med.mettre_a_jour(self.f, self.get)); self.assertIsNone(med.par_code(self.b, code(0)))
        self.assertEqual(self.b.execute("select nom from enregistre").fetchone()[0], MARQUES[0])

if __name__ == "__main__": unittest.main()

import collections, csv, datetime as dt, os
ICI = os.path.dirname(os.path.abspath(__file__))
J = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

def attendus():
    d = collections.OrderedDict()
    with open(os.path.join(ICI, "..", "static", "attendu.csv"), encoding="utf-8-sig") as f:
        for l in csv.DictReader(f, delimiter=";"):
            j, m, a = map(int, l["Date"].split("/"))
            d.setdefault(l["Photo"], []).append((dt.date(a, m, j), l["Début"], l["Fin"], l["Intervenant"], l["Prestation"]))
    return d

def tete(ps):
    a = ps[0][0] - dt.timedelta(ps[0][0].weekday()); b = a + dt.timedelta(6)
    return a, "# SERVICE FICTIF « LES GENÊTS »\n\nPlanning des interventions – document d'essai, personnes inventées\n\n**Bénéficiaire : Madame Exemple** Semaine du %s au %s\n\n" % (a.strftime("%d/%m/%Y"), b.strftime("%d/%m/%Y"))

def liste_html(ps):
    _, t = tete(ps)
    return t + "<table><thead><tr><th>Date</th><th>Horaires</th><th>Intervenant</th><th>Prestation</th></tr></thead><tbody>" + "".join(
        "<tr><td>%s %s</td><td>%s - %s</td><td>%s</td><td>%s</td></tr>" % (J[p[0].weekday()], p[0].strftime("%d/%m"), p[1].replace(":", "h"), p[2].replace(":", "h"), p[3], p[4]) for p in ps) + "</tbody></table>"

def liste_md(ps):
    _, t = tete(ps)
    return t + "| Date | Horaires | Intervenant | Prestation |\n|---|---|---|---|\n" + "".join(
        "| %s %s | %s - %s | %s | %s |\n" % (J[p[0].weekday()], p[0].strftime("%d/%m"), p[1].replace(":", "h"), p[2].replace(":", "h"), p[3], p[4]) for p in ps)

def grille(ps, sep="<br>", entre="<br><br>", md=False):
    a, t = tete(ps)
    js = [a + dt.timedelta(i) for i in range(7)]
    cs = [entre.join(sep.join(("%s-%s" % p[1:3], p[3], p[4])) for p in ps if p[0] == d) for d in js]
    h = ["%s.%s%s" % (J[d.weekday()][:3], " " if md else "<br>", d.strftime("%d/%m")) for d in js]
    if md:
        return t + "| " + " | ".join(h) + " |\n|" + "---|" * 7 + "\n| " + " | ".join(cs) + " |\n"
    return t + "<table><tr>" + "".join("<th>%s</th>" % x for x in h) + "</tr><tr>" + "".join("<td>%s</td>" % x for x in cs) + "</tr></table>"

FORMES = {"liste html": liste_html, "liste markdown": liste_md, "grille html": grille,
          "grille html sur une ligne": lambda p: grille(p, " ", " "), "grille markdown": lambda p: grille(p, md=True),
          "grille markdown sur une ligne": lambda p: grille(p, " ", " ", True)}

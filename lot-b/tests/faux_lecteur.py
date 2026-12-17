"""Remplace LightOnOCR pendant les tests : rend le texte attendu d'un planning, une erreur, ou se fait attendre."""
import http.server, json, os, sys, time
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from outils_test import attendus, grille, liste_html
A = list(attendus().values()); E = {"n": 1, "mode": "ok"}
class S(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def rendre(self, c, o):
        b = json.dumps(o).encode(); self.send_response(c); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.startswith("/regle/"): _, _, n, m = self.path.split("/"); E.update(n=int(n), mode=m)
        self.rendre(200, {})
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"])); n, m = E["n"], E["mode"]
        if m == "suite": E["n"] = n % 10 + 1
        if m == "lent": time.sleep(60)
        if m == "erreur": return self.rendre(500, {"error": "TRACE-B3 Gwenaëlle"})
        t = (grille if n in (4, 5, 6, 10) else liste_html)(A[n - 1]) + ("\nTRACE-B3" if m != "suite" else "")
        if m == "faux": t = t.replace("08h30", "08h36", 1)
        j = [{"token": c, "bytes": list(c.encode()), "logprob": -1.5 if m == "doute" and t[:i].endswith("<td>Ma") else 0.0} for i, c in enumerate(t)]
        self.rendre(200, {"choices": [{"message": {"content": t}, "logprobs": {"content": j}, "finish_reason": "stop"}]})
http.server.ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("LECTURE_PORT", "8091"))), S).serve_forever()

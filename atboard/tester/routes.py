"""Les adresses de « Tester ». Elles n'existent que tant que le Lab est allumé, et qu'Atboard sert l'app.

  À l'adresse de la page ; au propriétaire seul, lecture comprise :
    GET  /__versions/tester/etat       ce que des agents attendent, et où en est chaque test
    GET  /__versions/tester/attente.js ce que joue la page d'attente
    POST /__versions/tester/ouvrir     un formulaire, {"tache"} ou {"main"}, envoyé vers un nouvel onglet : l'accord. Rend la page qui attend l'aperçu
    POST /__versions/tester/partir     {"id", "depart"} : où mène cet onglet ; 202 tant que la version se prépare
    POST /__versions/tester/arreter    {"id"}
  À l'adresse de l'app (`origine="app"`), au propriétaire seul. Chaque écriture porte {"jeton", "onglet"} ; 409, avec la raison, quand le test est fini :
    GET  /__vue/tester/<script>.js     ce que la sonde charge dans cet onglet, et dans aucun autre
    POST /__vue/tester/arriver         {"conditions"} : une page de l'app vient de s'y charger
    POST /__vue/tester/suite           attend un travail, 20 secondes au plus
    POST /__vue/tester/battre          il travaille encore
    POST /__vue/tester/version         {"cote"} : passe à l'autre version de l'accord, et à aucune autre
    POST /__vue/tester/image           {"n", "octets"} : une image JPEG, en base64
    POST /__vue/tester/rendu           {"n", …} : ce qu'a donné le travail
    POST /__vue/tester/partie          la page s'en va
    POST /__vue/tester/arreter         « Arrêter », dans le bandeau
"""

import base64
import functools
import html
import json
import os
import urllib.parse

from atboard.jumelage import regards
from atboard.lab import visee
from atboard.socle import modules, reglages
from atboard.tester import essais, recevoir

APP, ICI = "/__vue/tester/", "/__versions/tester/"
ICI_MEME = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = ("pilote.js", "gestes.js", "mesures.js", "image.js")
LECTURES = ("ou", "champ", "lire", "carte")  # celles du navigateur des agents (jumelage/regards.py) : les deux voies lisent la même chose
ENVOI = 1 << 20  # ce que laisse passer nginx à l'adresse de l'app (installation/nginx.conf)
PATIENCE = 20  # s : nginx coupe à 30
FRAGMENT = "#atboard-tester="  # la sonde l'efface avant les scripts de l'app
RESERVE, INCONNU = (403, {"erreur": "réservé au compte du propriétaire"}), (404, {"erreur": "inconnu"})
_choisir = _preparer = None


def brancher(choisir, preparer):
    """`choisir(sha)` : (cookie, erreur) pour que ce navigateur regarde cet aperçu ; `preparer(sha)` : (sha, erreur). Ceux de « Voir »."""
    global _choisir, _preparer
    _choisir, _preparer = choisir, preparer
    for methode, app, ici in (("GET", app_lire, lire), ("POST", app_ecrire, ecrire)):
        modules.route(methode, APP, _au_proprietaire(app), origine="app")
        modules.route(methode, ICI, _au_proprietaire(ici))


def _au_proprietaire(fonction):
    @functools.wraps(fonction)
    def faire(handler, adresse):
        return fonction(handler, adresse) if handler.proprietaire else handler.send(*RESERVE)

    return faire


def _script(nom):
    with open(f"{ICI_MEME}/{nom}", encoding="utf-8") as f:
        return f.read()


def _donnees(handler, limite=4096):
    """L'objet JSON reçu, ou None : la réponse est déjà partie."""
    corps = handler.read_body(limite)
    if corps is None:
        return None
    try:
        data = json.loads(corps or b"{}", parse_constant=lambda _: None)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        handler.send(400, {"erreur": "json"})
        return None
    return data


# ── Dans la page d'Atboard ─────────────────────────────────────────────────────────────────────


def lire(handler, adresse):
    quoi = adresse[len(ICI):]
    if quoi == "etat":
        return handler.send(200, essais.publics())
    if quoi == "attente.js":
        return handler.send(200, _script("attente.js"), "text/javascript; charset=utf-8")
    return handler.send(*INCONNU)


ATTENTE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Tester</title>
<style>body{font:17px/1.5 system-ui,sans-serif;max-width:34em;margin:12vh auto;padding:0 20px;color-scheme:light dark}small{opacity:.75}</style>
<h1>%(titre)s</h1><p id="ou" role="status">%(ou)s</p>
<p><small>%(qui)s agira dans cet onglet avec ta session dans l'app : ce qu'il y touche compte comme si c'était toi. Une demi-heure au plus. « Arrêter », dans le bandeau, ou fermer l'onglet, y met fin.</small></p>
%(script)s</html>"""
POLITIQUE = "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def _page(handler, code, titre, ou, qui="L'agent", script=""):
    texte = ATTENTE % {"titre": html.escape(titre), "ou": html.escape(ou), "qui": html.escape(qui), "script": script}
    return handler.send(code, texte, "text/html; charset=utf-8", {"Content-Security-Policy": POLITIQUE, "X-Content-Type-Options": "nosniff"})


def _ouvrir(handler):
    """Le toucher : l'accord naît ici. La réponse s'affiche dans l'onglet qu'il vient d'ouvrir."""
    corps = handler.read_body(4096)
    if corps is None:
        return None
    dit = {k: v[0][:200] for k, v in urllib.parse.parse_qs(corps.decode(errors="replace")).items()}
    try:
        tache, vise, version = essais.voulue(dit.get("tache", ""), sur_main=essais.MAIN in dit)
    except RuntimeError as exc:
        return _page(handler, 400, "Pas de test", str(exc))
    ident, depart = essais.accorder(tache, vise, version)
    suite = "?" + handler.path.partition("?")[2] if "?" in handler.path else ""  # une page peut montrer plusieurs projets : le même jusqu'au bout
    script = f'<script src="{ICI}attente.js{html.escape(suite)}" data-id="{ident}" data-depart="{depart}" data-partir="{ICI}partir{html.escape(suite)}" defer></script>'
    return _page(handler, 200, f"Tester {version}", "La version se prépare…", f"L'agent de « {tache} »" if tache else "L'agent", script)


def _partir(handler, data):
    """Où mène cet onglet, et le choix de version que retient ce navigateur. 202 : l'aperçu se prépare."""
    ident = str(data.get("id") or "")
    e = essais.en_depart(ident, str(data.get("depart") or ""))
    vues, cookie, commit = {essais.MAIN: visee.MAIN}, f"{reglages.TEMOIN_VUE}=main; Path=/; Max-Age=43200; Secure; HttpOnly; SameSite=Lax", e["vise"]["commit"]
    if e["vise"]["vue"] != visee.MAIN:
        vu = visee.apercu(commit)
        if vu["etat"] == "echec" and e["prepare"]:
            return _rate(handler, ident, f"l'aperçu n'a pas pu se préparer : {vu.get('message') or 'sans raison'}")
        if vu["etat"] not in ("pret", "preparation"):
            if erreur := _preparer(commit)[1]:
                return _rate(handler, ident, f"l'aperçu ne se prépare pas : {erreur}")
            essais.noter_preparation(ident)
        if vu["etat"] != "pret":
            return handler.send(202, {"etape": str(vu.get("etape") or "")})
        cookie, erreur = _choisir(commit)
        if erreur:
            return _rate(handler, ident, erreur)
        visee.garder(commit, essais.DUREE)
        vues[essais.VERSION] = f"apercu.{vu['adresse']}"
    jeton = essais.ouvrir(ident, vues)
    return handler.send(200, {"ouvrir": f"{reglages.APP_SERVIE}/{FRAGMENT}{jeton}"}, extra={"Set-Cookie": cookie})


def _rate(handler, ident, raison):
    essais.arreter(ident, raison=raison[:300])
    return handler.send(409, {"erreur": raison[:300]})


def ecrire(handler, adresse):
    quoi = adresse[len(ICI):]
    if quoi == "ouvrir":
        return _ouvrir(handler)
    data = _donnees(handler)
    if data is None:
        return None
    try:
        if quoi == "partir":
            return _partir(handler, data)
        if quoi == "arreter":
            return handler.send(200, essais.publics()) if essais.arreter(str(data.get("id") or "")) else handler.send(409, {"erreur": "ce test est déjà fini"})
    except essais.Refus as exc:
        return handler.send(409, {"erreur": str(exc)})
    return handler.send(*INCONNU)


# ── Dans l'app ─────────────────────────────────────────────────────────────────────────────────


def app_lire(handler, adresse):
    quoi = adresse[len(APP):]
    if quoi == "regards.js":
        return handler.send(200, "\n".join(f"export const {nom} = {regards.SCRIPTS[nom]};" for nom in LECTURES), "text/javascript; charset=utf-8")
    return handler.send(200, _script(quoi), "text/javascript; charset=utf-8") if quoi in SCRIPTS else handler.send(*INCONNU)


def _version(handler, data, qui):
    """Le cookie de l'autre côté de l'accord : ce navigateur ne peut aller d'ici qu'à l'une des deux versions que le propriétaire a accordées."""
    vue = essais.changer(*qui, str(data.get("cote") or ""))
    return handler.send(200, {"etat": "fait"}, extra={"Set-Cookie": f"{reglages.TEMOIN_VUE}={vue}; Path=/; Max-Age=14400; Secure; HttpOnly; SameSite=Lax"})


def app_ecrire(handler, adresse):
    quoi = adresse[len(APP):]
    data = _donnees(handler, ENVOI)
    if data is None:
        return None
    qui = str(data.get("jeton") or ""), handler.vue, str(data.get("onglet") or "")[:40]
    n = data.get("n") if type(data.get("n")) is int else 0
    try:
        if quoi == "arriver":
            return handler.send(200, essais.arriver(*qui))
        if quoi == "suite":
            essais.battre(*qui)
            return handler.send(200, {"travail": essais.prendre(*qui) if essais.guetter(*qui, PATIENCE) else None})
        if quoi == "battre":
            essais.battre(*qui)
            return handler.send(200, {})
        if quoi == "version":
            return _version(handler, data, qui)
        if quoi == "image":
            try:
                octets = base64.b64decode(str(data.get("octets") or ""), validate=True)
            except ValueError:
                return handler.send(400, {"erreur": "image illisible"})
            essais.garder_image(*qui, n, octets)
            return handler.send(200, {})
        if quoi == "rendu":
            essais.rendre(*qui, n, recevoir.refaire(data))
            return handler.send(200, {})
        if quoi == "partie":
            essais.partir(*qui)
            return handler.send(200, {})
        if quoi == "arreter":
            essais.stopper(*qui)
            return handler.send(200, {})
    except essais.Refus as exc:
        return handler.send(409, {"erreur": str(exc)})
    return handler.send(*INCONNU)

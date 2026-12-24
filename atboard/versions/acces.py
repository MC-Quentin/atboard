"""Qui ouvre la page : la session que porte le navigateur, et à qui elle est. Deux modes (`reglages.ACCES_MODE`).

« proprietaire » (par défaut) — UN mot de passe, celui de l'installation (`atboard acces`, versions/mot_de_passe.py) : qui
l'a est le propriétaire, et il n'y a personne d'autre. Le navigateur porte un jeton (cookie `reglages.TEMOIN_SESSION`)
que ce service a émis à `/__vue/connexion`, et dont il ne garde que l'empreinte. Pas encore de mot de passe : personne
n'entre, et la page de connexion dit de lancer `atboard acces` sur la machine.

« delegue » — la session est celle du PROJET : le navigateur porte son cookie (`reglages.ACCES_TEMOIN`), et c'est le
serveur du projet qui dit à qui elle est. Ce service la lui présente à chaque lecture et à chaque action, sans rien en
garder : une session révoquée ou un rôle retiré ne valent plus rien, tout de suite. Ce qu'il lui demande :

    GET <chemin>                    à chaque adresse de `reglages.ACCES_ROUTES`, [(hôte, port, chemin)], dans l'ordre : la
    Host: <reglages.ACCES_HOTE>     suivante si l'une ne répond pas, ou répond autre chose que ce qui suit. En HTTP, sans
    Cookie: <témoin>=<jeton>        chiffrement : des adresses de la machine ou de son réseau privé, jamais d'Internet
    Accept: application/json

et ce qu'il en attend :

    200  {"user": {"userId": "<identifiant stable du compte>", "role": "<son rôle>"}}
           la session de ce compte. `reglages.ACCES_ROLE` vide : tout compte connecté ouvre la page ; sinon ce rôle
           seulement (un autre compte : 403 ici). Le propriétaire est le compte dont `userId` vaut
           `reglages.PROPRIETAIRE` : lui seul agit, les autres consultent. Sans `user` : pas de session
    401  pas de session, ou elle a expiré
    403  une session, mais pas le droit d'ouvrir la page

Les verdicts, les mêmes dans les deux modes : « ok », « anonymous » (401), « forbidden » (403), « unavailable » (503 : le
serveur du projet ne répond pas). Aucun jeton n'est jamais écrit, ni dans un fichier, ni dans un journal.
"""

import base64
import hashlib
import html
import http.client
import json
import math
import re
import threading
import time
import urllib.parse

from atboard.socle import commun, reglages
from atboard.versions import mot_de_passe

CONNEXION, DECONNEXION = "/__vue/connexion", "/__vue/deconnexion"
OCTETS_FORMULAIRE = 16 << 10  # un mot de passe de 1 024 caractères, encodé pour un formulaire
TOKEN_RE = re.compile(r"^[A-Za-z0-9._~+/=%-]{16,512}$")
_verdicts = {}  # empreinte du jeton → (verdict, expiration) : pour l'état de l'aperçu seulement
_verdicts_lock = threading.Lock()


def session_tokens(cookie_header, temoin):
    """Les jetons présentés sous ce nom, les 3 derniers : le code d'un aperçu peut en poser de faux, que le navigateur
    envoie AVANT le vrai quand leur chemin est plus long, et un seul après."""
    found = []
    for part in (cookie_header or "")[-8192:].split(";"):
        name, eq, value = part.partition("=")
        if eq and name.strip() == temoin and TOKEN_RE.match(value.strip()) and value.strip() not in found:
            found.append(value.strip())
    return found[-3:]


def ask_project(token):
    """(verdict, identifiant du compte) de cette session, demandé au serveur du projet (mode « delegue » : voir en tête)."""
    for host, port, path in reglages.ACCES_ROUTES:
        conn = http.client.HTTPConnection(host, port, timeout=5)
        try:
            conn.request("GET", path, headers={"Host": reglages.ACCES_HOTE, "Cookie": f"{reglages.ACCES_TEMOIN}={token}",
                                               "Accept": "application/json"})  # fmt: skip
            res = conn.getresponse()
            body = res.read(65536)
        except (OSError, http.client.HTTPException):
            continue
        finally:
            conn.close()
        if res.status == 401:
            return "anonymous", None
        if res.status == 403:
            return "forbidden", None
        if res.status != 200:
            continue
        try:
            data = json.loads(body)
        except ValueError:
            continue
        user = data.get("user") if isinstance(data, dict) else None
        if not isinstance(user, dict) or not user:
            return "anonymous", None
        if reglages.ACCES_ROLE and user.get("role") != reglages.ACCES_ROLE:
            return "forbidden", None
        ident = user.get("userId")  # un nombre se compare comme son texte : `reglages.PROPRIETAIRE` en est un
        return "ok", str(ident) if isinstance(ident, (str, int)) and not isinstance(ident, bool) and str(ident) else None
    return "unavailable", None


def verdict_for(cookie_header):
    """(verdict, compte) de qui présente ces cookies. Rien n'est gardé d'une fois sur l'autre : la session est relue à
    chaque demande, ici dans le fichier des sessions, là auprès du serveur du projet."""
    if reglages.ACCES_MODE == "proprietaire":
        ouverte = any([mot_de_passe.session_valide(jeton) for jeton in session_tokens(cookie_header, reglages.TEMOIN_SESSION)])
        return ("ok", reglages.PROPRIETAIRE) if ouverte else ("anonymous", None)
    verdict = ("anonymous", None)
    for token in session_tokens(cookie_header, reglages.ACCES_TEMOIN):
        verdict = ask_project(token)
        if verdict[0] == "ok":
            break
    return verdict


def verdict_etat(cookie_header):
    """Pour l'état de l'aperçu, sondé toutes les 2 s pendant une préparation : en mode « delegue », verdict gardé 10 s
    (le serveur du projet n'a pas à répondre à chaque fois) ; en mode « proprietaire », lu sur place à chaque fois."""
    if reglages.ACCES_MODE == "proprietaire":
        return verdict_for(cookie_header)[0]
    key = hashlib.sha256("\n".join(session_tokens(cookie_header, reglages.ACCES_TEMOIN)).encode()).hexdigest()
    now = time.monotonic()
    with _verdicts_lock:
        hit = _verdicts.get(key)
        if hit and hit[1] > now:
            return hit[0]
    verdict = verdict_for(cookie_header)[0]
    if verdict != "unavailable":
        with _verdicts_lock:
            if len(_verdicts) > 200:
                _verdicts.pop(next(iter(_verdicts)))
            _verdicts[key] = (verdict, now + 10)
    return verdict


def cookie_value(cookie_header, name):
    for part in (cookie_header or "")[:8192].split(";"):
        k, eq, v = part.partition("=")
        if eq and k.strip() == name:
            return v.strip()
    return None


def avertissements():
    """Ce qui manque pour que quelqu'un entre ou agisse : dit au démarrage du service, dans son journal."""
    if reglages.ACCES_MODE == "proprietaire":
        return [] if mot_de_passe.choisi() else [f"aucun mot de passe : personne n'entre tant que `{reglages.NOM} acces` n'en a pas choisi un"]
    manque = [] if reglages.ACCES_ROUTES else ["accès délégué sans adresse où demander ([acces] routes) : personne n'entre"]
    return manque if reglages.PROPRIETAIRE else [*manque, "identifiant du propriétaire absent ([acces] proprietaire) : tâches, messages et fusions refusés"]


# ── La page de connexion (mode « proprietaire ») ───────────────────────────────────────────────
# Autonome : ni script, ni image, ni police, ni rien qui vienne d'ailleurs. Elle dit d'abord de QUEL projet elle est, et à quelle adresse :
# chacun a son mot de passe. Rien d'autre de l'installation, ni qu'il y en a d'autres sur la machine.

STYLE = """
:root{color-scheme:light dark;--fond:#f4f4f2;--carte:#fff;--texte:#1c1c1a;--doux:#5f5f58;--trait:rgba(28,28,26,.18);--accent:#2457d6;--sur-accent:#fff;--alerte:#b3261e}
@media (prefers-color-scheme:dark){:root{--fond:#121211;--carte:#1c1c1b;--texte:#f1f1ee;--doux:#a8a8a0;--trait:rgba(241,241,238,.2);--accent:#8fb3ff;--sur-accent:#0e1a33;--alerte:#f2867d}}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;min-height:100dvh;display:grid;place-items:center;padding:24px;background:var(--fond);color:var(--texte);font:16px/1.45 -apple-system,BlinkMacSystemFont,system-ui,sans-serif}
main{width:100%;max-width:22rem;padding:24px;border:1px solid var(--trait);border-radius:16px;background:var(--carte)}
h1{margin:0;font-size:1.5rem;line-height:1.25;overflow-wrap:anywhere}
.ou{margin:4px 0 20px;color:var(--doux);font-size:.875rem;overflow-wrap:anywhere}
p{margin:0 0 12px}
label{display:block;margin:0 0 6px;font-size:.875rem;font-weight:600}
input{width:100%;min-height:44px;padding:0 12px;border:1px solid var(--trait);border-radius:10px;background:var(--fond);color:inherit;font:inherit}
button{width:100%;min-height:44px;margin:16px 0 0;border:0;border-radius:10px;background:var(--accent);color:var(--sur-accent);font:inherit;font-weight:600;cursor:pointer}
input:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.dit{margin:12px 0 0;color:var(--alerte);font-size:.875rem}
.aide{margin:16px 0 0;color:var(--doux);font-size:.8125rem}
code{padding:2px 6px;border:1px solid var(--trait);border-radius:6px;background:var(--fond);font:.875em ui-monospace,SFMono-Regular,Menlo,monospace}
"""
# Le navigateur n'applique que CE style (son empreinte), n'envoie le formulaire qu'ici, et n'affiche la page dans aucun cadre.
POLITIQUE = ("default-src 'none'; style-src 'sha256-" + base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()
             + "'; img-src data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")  # fmt: skip
FORMULAIRE = """<form method="post" action="/__vue/connexion">
<input type="text" name="compte" value="proprietaire" autocomplete="username" hidden>
<label for="mot">Mot de passe</label>
<input id="mot" name="mot_de_passe" type="password" autocomplete="current-password" maxlength="1024" required autofocus%s>
%s<button type="submit">Se connecter</button>
</form>
<p class="aide">Oublié ? Sur la machine, <code>atboard acces</code> en choisit un autre.</p>"""
SANS_MOT_DE_PASSE = """<p>Aucun mot de passe n'est encore choisi pour cette page : personne n'y entre.</p>
<p>Sur la machine qui la sert, lance <code>atboard acces</code>, puis recharge.</p>"""
FORMULAIRE, SANS_MOT_DE_PASSE = commun.nommer(FORMULAIRE), commun.nommer(SANS_MOT_DE_PASSE)  # la commande de CETTE installation
HTML, INCONNU = "text/html; charset=utf-8", (404, {"erreur": "inconnu"})


def _page(code, dit="", formulaire=True, extra=None):
    """(code, corps, type, en-têtes) de la page de connexion, avec ce qu'elle a à dire."""
    alerte = f'<p class="dit" id="dit" role="alert">{html.escape(dit)}</p>\n' if dit else ""
    corps = FORMULAIRE % (' aria-describedby="dit"' if dit else "", alerte) if formulaire else SANS_MOT_DE_PASSE + alerte
    projet = html.escape(reglages.PROJET)
    page = (
        '<!doctype html>\n<html lang="fr">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n<meta name="robots" content="noindex, nofollow">\n'
        f'<title>{projet} · Connexion à Atboard</title>\n<link rel="icon" href="data:,">\n<style>{STYLE}</style>\n</head>\n<body>\n<main>\n'
        f'<h1>{projet}</h1>\n<p class="ou">Atboard · {html.escape(reglages.ORIGIN.removeprefix("https://"))}</p>\n{corps}\n</main>\n</body>\n</html>\n'
    )
    # « same-origin », pas « no-referrer » : le navigateur enverrait alors `Origin: null` avec le formulaire, que le service refuse.
    entetes = {"Content-Security-Policy": POLITIQUE, "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"}
    return code, page, HTML, {**entetes, **(extra or {})}


def _dans(secondes):
    n = math.ceil(secondes)
    return f"{n} s" if n < 60 else f"{math.ceil(n / 60)} min"


def page_connexion(cookie_header):
    """Ce que répond GET /__vue/connexion. Mode « delegue » : on se connecte au projet, à l'adresse que disent les réglages."""
    if reglages.ACCES_MODE != "proprietaire":
        ailleurs = reglages.ACCES_CONNEXION  # une adresse entière, ou un chemin de cet hôte : « //ailleurs » n'en est pas un
        return (302, b"", HTML, {"Location": ailleurs}) if re.fullmatch(r"https?://[\x21-\x7e]+|/(?![/\\])[\x21-\x7e]*", ailleurs) else INCONNU
    if not mot_de_passe.choisi():
        return _page(200, formulaire=False)
    if verdict_for(cookie_header)[0] == "ok":  # déjà connecté : rien à saisir
        return 303, b"", HTML, {"Location": "/"}
    return _page(200)


def refus_origine():
    """Le formulaire n'est pas parti de cette page, à son adresse : rien n'est comparé."""
    return _page(403, "Demande refusée : elle ne vient pas de cette page. Recharge-la, puis réessaie.", formulaire=mot_de_passe.choisi())


def connecter(corps):
    """Ce que répond POST /__vue/connexion, l'origine une fois vérifiée par le service : la session et le retour à la page,
    ou le formulaire et pourquoi. Ni le mot de passe ni le jeton ne vont au journal."""
    if reglages.ACCES_MODE != "proprietaire":
        return INCONNU
    if not mot_de_passe.choisi():
        return _page(403, formulaire=False)
    try:
        champs = urllib.parse.parse_qs(corps.decode("utf-8", "replace"), keep_blank_values=True, max_num_fields=8)
    except ValueError:
        champs = {}
    mot = (champs.get("mot_de_passe") or [""])[0]
    if not mot:
        return _page(400, "Saisis le mot de passe.")
    try:
        jeton, raison = mot_de_passe.connecter(mot)
    except (OSError, ValueError, MemoryError) as exc:  # sessions pas écrites, empreinte pas calculée
        commun.dire(f"connexion impossible : {type(exc).__name__}")
        return _page(500, "Connexion impossible pour l'instant.")
    reste = mot_de_passe.attente()
    if jeton:
        commun.dire("connexion : session ouverte")
        return 303, b"", HTML, {"Location": "/", "Set-Cookie": mot_de_passe.temoin(jeton)}
    if raison == "absent":
        return _page(403, formulaire=False)
    if raison == "attente":
        reste = max(reste, 1)  # l'attente a pu finir entre le refus et sa réponse
        return _page(429, f"Trop d'essais. Réessaie dans {_dans(reste)}.", extra={"Retry-After": str(math.ceil(reste))})
    commun.dire("connexion : mot de passe refusé" + (f", prochain essai dans {_dans(reste)}" if reste else ""))
    return _page(401, "Mot de passe incorrect." + (f" Prochain essai dans {_dans(reste)}." if reste else ""))


def deconnecter(cookie_header):
    """Ce que répond POST /__vue/deconnexion : la session de ce navigateur est fermée ici, et son cookie effacé chez lui."""
    if reglages.ACCES_MODE != "proprietaire":
        return INCONNU
    for jeton in session_tokens(cookie_header, reglages.TEMOIN_SESSION):
        try:
            mot_de_passe.fermer_session(jeton)
        except OSError as exc:
            commun.dire(f"déconnexion : {type(exc).__name__}")
    return 303, b"", HTML, {"Location": CONNEXION, "Set-Cookie": mot_de_passe.temoin_efface()}

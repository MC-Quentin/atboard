"""Plusieurs projets sur une machine : le menu qui mène de l'un à l'autre, et le relais entre ceux d'une même page.

Un projet = une installation (ses réglages, son préfixe, son état, ses services). Celle qui a un domaine a sa page : son adresse,
nginx, la porte. Une autre dit chez qui elle se montre (`[page] chez`). Le menu les liste toutes, dans le même ordre d'où qu'on le
regarde. Aller à une AUTRE adresse est une navigation, rien de plus : ni demande, ni donnée, ni session ne passe de l'une à l'autre.
Quels projets vivent sur la machine ne se dit qu'à une session valide, menu et relais compris.

Ce qui suit ne vaut qu'entre les projets d'une même page.

Le navigateur dit de quel projet il parle à CHAQUE demande (`?projet=<préfixe>` ; dans le chemin pour ses modules, que d'autres
modules importent par une adresse relative). Rien n'est retenu dans un cookie : deux onglets sur deux projets ne se mélangent
pas, et une action part toujours vers le projet qu'on avait sous les yeux.

Le service qui a la page relaie tel quel, en-têtes et corps, sur la socket de l'autre. Il ne garde rien à sa place : l'autre
refait lui-même les trois gardes (origine, session, propriétaire), avec les réglages d'accès de la page (socle/reglages.py)."""

import contextlib
import glob
import http.client
import json
import os
import re
import shutil
import socket
import tomllib
import typing
import urllib.parse

from atboard.socle import commun, reglages, serveur

# Un nom d'hôte, « dev. » compris dans sa longueur : ce qu'un autre fichier de réglages écrit devient un lien, et rien d'autre n'en devient un.
DOMAINE = re.compile(r"(?=.{1,249}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
ACCUEIL = ("/", "/__versions", "/__versions/")  # la page elle-même
DANS_LE_CHEMIN = re.compile(r"^/__versions/page/~([a-z][a-z0-9-]{0,30})/")
SOCKETS = "/run/{}-{}/page.sock"  # (préfixe, service) : là où systemd les range (installation/systemd/), jamais celles d'un essai
VUE = "X-Atboard-Vue"  # posé par nginx à l'adresse de l'app, et par lui seul (versions/service.py)
DELAI = 240  # une fusion attend GitHub : autant que nginx
# Propres à une connexion : ils ne passent pas de l'une à l'autre.
D_UNE_CONNEXION = {"connection", "keep-alive", "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade", "expect", "date", "server"}


class Projet(typing.NamedTuple):
    id: str
    nom: str
    adresse: str  # celle de sa page : un chemin de celle-ci, ou une adresse entière si elle est ailleurs
    ici: bool  # il se montre sur cette page
    porte: bool  # il a sa page ; sinon, il est montré chez celui qui l'a
    chemin: str
    contenu: dict


def reglages_lus(dossier=None):
    """(chemin, contenu) de chaque installation de la machine ; `dossier` : ceux d'ailleurs, comme les projets retirés."""
    for chemin in sorted(glob.glob(f"{dossier or reglages.DOSSIER_CONFIG}/*.toml")):
        with contextlib.suppress(OSError, ValueError):  # un fichier cassé (ni TOML, ni UTF-8) ne prive pas la page des autres projets
            with open(chemin, "rb") as f:
                yield os.path.realpath(chemin), tomllib.load(f)


def origine(contenu):
    """« https://dev.<domaine> » de l'installation que décrivent ces réglages ; vide : pas de domaine, ou un qui n'en est pas un."""
    domaine = reglages.domaine_de(contenu)
    return f"https://dev.{domaine}" if DOMAINE.fullmatch(domaine) else ""


def tous():
    """Les projets de la machine que l'on peut ouvrir. L'ordre ne dépend pas de la page d'où l'on regarde : chaque page, par le nom du
    projet qui l'a, suivie de ceux qu'elle montre. Relu à chaque fois : un projet de plus se montre sans rien redémarrer."""
    lus = dict(reglages_lus())
    notre = os.path.realpath(reglages.CHEZ or reglages.CONFIG) if reglages.CONFIG else ""
    if notre not in lus:  # nos réglages ne sont pas dans le dossier commun : ce qu'il contient n'est pas à côté de nous
        return []
    ranges = []
    for chemin, contenu in lus.items():
        chez = reglages.chez_de(contenu)
        porte = os.path.realpath(chez) if chez else chemin
        ici, prefixe = porte == notre, reglages.prefixe_de(contenu)
        base = "" if ici else origine(lus.get(porte, {}))
        # D'une autre page, on ne montre que ce qui s'ouvre : une adresse, tenue par une installation qui a bien sa page, et un préfixe à soi.
        if not ici and not (base and reglages.au_menu(contenu) and not reglages.chez_de(lus[porte]) and contenu.get("prefixe", prefixe) == prefixe):
            continue
        adresse = base + ("/" if porte == chemin else f"/__versions/?projet={prefixe}")
        rang = (reglages.nom_de(lus[porte]).lower(), porte, porte != chemin, reglages.nom_de(contenu).lower(), prefixe)
        ranges.append((rang, Projet(prefixe, reglages.nom_de(contenu), adresse, ici, porte == chemin, chemin, contenu)))
    return [projet for _, projet in sorted(ranges, key=lambda x: x[0])]


def d_ici():
    """Ceux que montre cette page, celui qui l'a en tête : les seuls entre qui le service relaie."""
    return [p for p in tous() if p.ici]


def projets():
    """[{id, nom, adresse}] du menu ; vide s'il n'y a qu'un projet."""
    menu = [{"id": p.id, "nom": p.nom, "adresse": p.adresse} for p in tous()]
    return menu if len(menu) > 1 else []


def demande(adresse):
    """Le projet que nomme cette adresse, ou « »."""
    chemin, _, question = adresse.partition("?")
    dans = DANS_LE_CHEMIN.match(chemin)
    return dans[1] if dans else (urllib.parse.parse_qs(question).get("projet") or [""])[0]


class _Socket(http.client.HTTPConnection):
    def __init__(self, chemin):
        super().__init__("localhost", timeout=DELAI)
        self.chemin = chemin

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.chemin)


def relayer(handler, service, verdict=None):
    """Cette demande est-elle à une autre installation de la page ? Alors elle va à son service (« versions » ou « traitements »),
    sa réponse au navigateur, et c'est True. False : à nous de répondre.

    `verdict` : ce que vaut la session de ces cookies (versions/acces.py). Sans session valide, tous les préfixes reçoivent la même
    réponse, qu'ils existent ou non : la page est la nôtre, avec de quoi se connecter, et le reste est refusé. None : ce service n'a pas
    de session (le relevé de la machine) ; il ne dit pas alors qu'un projet a une autre adresse.

    Une installation montrée chez une autre répond toujours elle-même : un relais ne se relaie pas. Et l'app du projet (son
    adresse à elle, que nginx dit dans `X-Atboard-Vue`) n'a rien à demander à un autre projet."""
    prefixe = demande(handler.path)
    if not prefixe or prefixe == reglages.PREFIXE or reglages.CHEZ or handler.headers.get(VUE):
        return False
    try:
        longueur = max(0, int(handler.headers.get("Content-Length") or 0))
    except ValueError:
        longueur = 0
    corps = serveur.Corps(handler.rfile, longueur)
    accueil = handler.command in ("GET", "HEAD") and handler.path.partition("?")[0] in ACCUEIL
    dit = verdict(handler.headers.get("Cookie")) if verdict else "ok"
    if dit != "ok":
        if not accueil:
            _refuser(handler, corps, {"anonymous": 401, "forbidden": 403}.get(dit, 503), dit)
        return not accueil
    # Le préfixe vient du navigateur : seul un projet de CETTE page est joint, jamais une socket qu'il aurait nommée.
    trouve = next((p for p in sorted(tous(), key=lambda p: not p.ici) if p.id == prefixe), None)
    if not trouve or not trouve.ici and not verdict:
        _refuser(handler, corps, 404, "projet inconnu")
        return True
    if not trouve.ici:  # montré ici autrefois, il a maintenant sa propre adresse : l'ancienne y mène
        if accueil:
            handler.emettre(302, {"Location": trouve.adresse, "Cache-Control": "no-store", "Content-Length": "0"}, b"")
        else:  # une donnée, ou une action partie d'un onglet resté ouvert : elle n'est pas portée ailleurs, elle dit où aller
            _refuser(handler, corps, 410, f"ce projet a maintenant sa propre adresse : {trouve.adresse}")
        return True
    lien, commencee, envoye = _Socket(SOCKETS.format(prefixe, service)), False, 0
    try:
        lien.putrequest(handler.command, handler.path, skip_host=True, skip_accept_encoding=True)
        for nom, valeur in handler.headers.items():
            if nom.lower() not in D_UNE_CONNEXION:
                lien.putheader(nom, valeur)
        lien.endheaders()
        while morceau := corps.read(64 << 10):
            lien.send(morceau)
            envoye += len(morceau)
        if envoye < longueur:  # le navigateur est parti en route : l'autre attendrait la suite
            handler.close_connection = True
            return True
        reponse = lien.getresponse()
        commencee = True
        handler.send_response_only(reponse.status)
        for nom, valeur in reponse.getheaders():
            if nom.lower() not in D_UNE_CONNEXION:
                handler.send_header(nom, valeur)
        handler.end_headers()
        if handler.command != "HEAD":
            shutil.copyfileobj(reponse, handler.wfile, 64 << 10)
    except (OSError, http.client.HTTPException) as exc:
        if commencee:  # une réponse est en route : on ne peut que couper
            handler.close_connection = True
        else:
            commun.dire(f"projet {prefixe} : {type(exc).__name__}")
            _refuser(handler, corps, 503, "ce projet ne répond pas")
    finally:
        lien.close()
    return True


def _refuser(handler, corps, code, raison):
    with contextlib.suppress(OSError):
        corps.vider(64 << 20)  # une connexion fermée sur un corps non lu devient un 502 chez nginx
    dit = json.dumps({"erreur": raison}, ensure_ascii=False).encode()
    handler.emettre(code, {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", "Content-Length": str(len(dit))}, dit)

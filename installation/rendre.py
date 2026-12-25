#!/usr/bin/python3
"""Rendre les pièces d'une installation : ses unités systemd, sa configuration de nginx, ses pages de secours.

    ATBOARD_CONFIG=/etc/atboard/<nom>.toml python3 installation/rendre.py --sortie DOSSIER [--nginx]
    ATBOARD_CONFIG=/etc/atboard/<nom>.toml python3 installation/rendre.py --lister

Rien n'est lu de la machine que le fichier de réglages, et rien n'est écrit hors du dossier de sortie (systemd/, pages/,
nginx.conf) : `install.sh` pose ensuite ce qui a été rendu, et l'installateur d'un projet peut s'en servir de même.

Les gabarits (installation/systemd/*, installation/nginx.conf, installation/pages/*) s'écrivent ainsi :

    @NOM@             une valeur tirée des réglages. Une liste donne une ligne par élément (`allow @RESEAUX@;`), aucune
                      si elle est vide ; elle est alors la seule marque de sa ligne
    # @SI NOM@        jusqu'à « # @FIN NOM@ » : gardé si l'installation a ce trait, retiré sinon. « # @SI !NOM@ » :
                      l'inverse. Dans une page : <!-- @SI NOM@ -->

Une unité prend le préfixe de l'installation : `versions.service` devient `<préfixe>-versions.service`. Les traits :
APP (le projet sert une app : `[apercu] main`), PROPRIETAIRE (l'accès par mot de passe), SERVICE (pas un essai).
"""

import argparse
import glob
import ipaddress
import os
import re
import sys
import urllib.parse

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))

from atboard.socle import connecteurs, reglages  # noqa: E402

# Celui des lanceurs de bin/ (leur première ligne) : les unités ne dépendent du PATH de personne.
PYTHON = "/usr/bin/python3"
MARQUE = re.compile(r"@([A-Z][A-Z0-9_]*)@")
BLOC = re.compile(r"^\s*(?:#|<!--)\s*@(SI|FIN) (!?)([A-Z][A-Z0-9_]*)@\s*(?:-->)?\s*$")
# Ce que nginx relaie d'un aperçu : le serveur de CE commit, à son adresse 127.a.b.c et au port que voici
# (`[apercu] port_local` ; 0 : le port où `[apercu] main` sert main).
APERCU_PORT = reglages.APERCU_PORT or None
# Les adresses de la machine elle-même sur les réseaux de la page, que nginx écarte des données et des actions quand le
# projet sert une app (`[page] machine`) ; ses adresses de bouclage en sont toujours.
PAGE_MACHINE = reglages.PAGE_MACHINE
FUSEAU = reglages.FUSEAU  # le fuseau des minuteurs à heure fixe ; vide : l'heure de la machine
# Ce que le service de la page lit en plus de ses réglages : l'identifiant du propriétaire, quand il ne s'écrit pas dans un
# fichier lu de tous (ATBOARD_PROPRIETAIRE_ID).
PAGE_ENV = reglages.PAGE_ENV
# Où certbot range le certificat d'un hôte, quand `[page] certificat` et `cle` sont vides.
CERTBOT = "/etc/letsencrypt/live/{hote}/{fichier}"
BOUCLAGE = ("127.0.0.0/8", "::1")
CHEMIN_SYSTEME = ("/usr/local/bin", "/usr/bin", "/bin")
MO = {"M": 1, "G": 1 << 10, "T": 1 << 20}


class Erreur(Exception):
    """Ce qui empêche de rendre : un réglage que les gabarits ne savent pas écrire, une marque inconnue."""


def _lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


# ── Les gabarits ───────────────────────────────────────────────────────────────────────────────


def _ligne(ligne, valeurs, ou):
    noms = MARQUE.findall(ligne)
    inconnues = [nom for nom in noms if nom not in valeurs]
    if inconnues:
        raise Erreur(f"{ou} : marque inconnue « @{inconnues[0]}@ »")
    listes = [nom for nom in noms if isinstance(valeurs[nom], (list, tuple))]
    if listes and len(noms) > 1:
        raise Erreur(f"{ou} : une liste (« @{listes[0]}@ ») se rend seule sur sa ligne")
    if listes:
        return [ligne.replace(f"@{listes[0]}@", str(element)) for element in valeurs[listes[0]]]
    return [MARQUE.sub(lambda m: str(valeurs[m[1]]), ligne)]


def rendre(texte, valeurs, traits, nom="gabarit"):
    """Le gabarit, avec les valeurs et les traits de l'installation. Une marque inconnue est une erreur, jamais un blanc."""
    sortie, ouverts = [], []  # ouverts : [(trait, gardé ?)]
    for numero, ligne in enumerate(texte.split("\n"), 1):
        bloc = BLOC.match(ligne)
        if not bloc:
            if all(garde for _, garde in ouverts):
                sortie += _ligne(ligne, valeurs, f"{nom}:{numero}")
            continue
        genre, inverse, trait = bloc.groups()
        if trait not in traits:
            raise Erreur(f"{nom}:{numero} : trait inconnu « {trait} »")
        if genre == "SI":
            ouverts.append((trait, traits[trait] != bool(inverse)))
        elif inverse or not ouverts or ouverts.pop()[0] != trait:
            raise Erreur(f"{nom}:{numero} : « @FIN {trait}@ » ne ferme rien")
    if ouverts:
        raise Erreur(f"{nom} : « @SI {ouverts[-1][0]}@ » n'est jamais fermé")
    return "\n".join(sortie)


# ── Ce que les réglages donnent aux gabarits ───────────────────────────────────────────────────


def _chemin(reglage, valeur):
    """Un chemin qui s'écrit tel quel dans une unité et dans nginx : absolu, sans espace ni rien que l'un d'eux interprète."""
    if not isinstance(valeur, str) or not re.fullmatch(r"/[A-Za-z0-9._/+-]*", valeur) or "/../" in valeur + "/":
        raise Erreur(f"{reglage} : « {valeur} » n'est pas un chemin que les gabarits savent écrire (absolu, sans espace ni caractère spécial)")
    return valeur


def _hote(adresse, reglage):
    """(hôte, port) d'une des deux origines : https, un nom d'hôte, rien d'autre."""
    lue = urllib.parse.urlsplit(adresse)
    try:
        port = lue.port
    except ValueError:
        port = -1
    if lue.scheme != "https" or not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", lue.hostname or "") or port == -1 or lue.path or lue.query or lue.fragment or lue.username:
        raise Erreur(f"{reglage} : « {adresse} » n'est pas une origine (https://dev.<domaine>, avec ou sans port)")
    return lue.hostname, port or 443


def _amont():
    """(« hôte:port », port) du serveur de développement qui sert main : ce que dit `[apercu] main`."""
    lue = urllib.parse.urlsplit(reglages.APP_MAIN)
    try:
        port = lue.port or 80
    except ValueError:
        port = 0
    hote = lue.hostname or ""
    if lue.scheme != "http" or not re.fullmatch(r"[A-Za-z0-9.:-]+", hote) or not port or lue.path not in ("", "/") or lue.query or lue.fragment or lue.username:
        raise Erreur(f"`[apercu] main` : « {reglages.APP_MAIN} » n'est pas une adresse locale en HTTP (« http://127.0.0.1:5173 »)")
    return (f"[{hote}]" if ":" in hote else hote) + f":{port}", port


def _reseaux(adresses, reglage):
    propres = []
    for adresse in adresses:
        try:  # ce que nginx sait lire : une adresse, ou un réseau avec sa longueur (« 10.0.0.0/8 », pas un masque)
            if not re.fullmatch(r"[0-9A-Fa-f:.]+(/\d{1,3})?", adresse.strip()):
                raise ValueError
            ipaddress.ip_network(adresse.strip(), strict=False)
        except ValueError:
            raise Erreur(f"{reglage} : « {adresse} » n'est ni une adresse ni un réseau (« 10.0.0.0/8 »)") from None
        propres.append(adresse.strip())
    return propres


def _bouclage(adresse):
    return ipaddress.ip_network(adresse, strict=False).is_loopback


def chemin_des_unites():
    """Le PATH des unités qui lancent un agent ou `gh` : celui du système, précédé des dossiers que nomment les réglages (`[outils]`,
    `[connecteurs.<nom>] programme`). Un programme que les réglages ne nomment pas se lance avec le sien (`systeme.env_agent`) ; s'il
    est là où aucun service ne le cherche, installation/prerequis.py le dit."""
    nommes = [*reglages.PROGRAMMES.values(), *(c.programme for c in connecteurs.CONNECTEURS.values() if c.lignes)]
    dossiers = [_chemin("`[outils]`", os.path.dirname(programme)) for programme in nommes if os.path.isabs(programme)]
    return ":".join(dict.fromkeys([*dossiers, *CHEMIN_SYSTEME]))


def _sous_run(socket):
    """Le dossier d'une socket, tel que systemd le crée sous /run (`RuntimeDirectory=`)."""
    dossier = os.path.dirname(_chemin("la socket", socket))
    if not dossier.startswith("/run/") or "/" in dossier[5:]:
        raise Erreur(f"la socket d'un service vit dans un dossier de /run : {socket}")
    return dossier[5:]


def _heure(nom):
    """« 04:30 », telle que systemd la lit ; refusée si elle ne se lit pas, car un minuteur sans heure ne partirait jamais."""
    dite = reglages.HORAIRES[nom].strip()
    if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", dite):
        raise Erreur(f"`[horaires] {nom}` : « {dite} » n'est pas une heure (« 04:30 »)")
    return dite.zfill(5)


def traits():
    return {"APP": bool(reglages.APP_MAIN), "PROPRIETAIRE": reglages.ACCES_MODE == "proprietaire", "SERVICE": not reglages.ESSAI}


def valeurs_des_unites():
    if not reglages.CONFIG:
        raise Erreur(f"aucun fichier de réglages : une installation a le sien (ATBOARD_CONFIG={reglages.DOSSIER_CONFIG}/<nom>.toml)")
    if not re.fullmatch(r"[A-Za-z0-9@_.:-]+\.slice", reglages.SLICE) or not re.fullmatch(r"[A-Za-z0-9_.-]+", reglages.SOCKET_GROUP):
        raise Erreur(f"`[machine]` : « {reglages.SLICE} » doit nommer une tranche de systemd, « {reglages.SOCKET_GROUP} » un groupe")
    if FUSEAU and not re.fullmatch(r"[A-Za-z0-9_+/-]+", FUSEAU):
        raise Erreur(f"« {FUSEAU} » n'est pas un fuseau horaire")
    return {
        "PREFIXE": reglages.PREFIXE,
        "HOTE": _hote(reglages.ORIGINE_PAGE, "l'adresse de la page (`[projet] domaine`, `[page] hote`)")[0],
        "CONFIG": _chemin("le fichier de réglages", os.path.abspath(reglages.CONFIG)),
        "DEPOT": _chemin("`[projet] depot`", reglages.MAIN),
        "BRANCHE": reglages.BRANCHE,
        "DOMICILE": _chemin("`[machine] domicile`", reglages.DOMICILE),
        "COMMANDE": _chemin("`[outils] commande`", reglages.ATBOARD),
        "LIBEXEC": _chemin("`[chemins] libexec`", reglages.LIBEXEC),
        "OUTIL": _chemin("`[chemins] installation`", reglages.INSTALLATION) + "/courant",
        "PYTHON": PYTHON,
        "TRANCHE": reglages.SLICE,
        "GROUPE": reglages.SOCKET_GROUP,
        "SOCKET_PAGE": reglages.SOCKET_PAGE,
        "SOCKET_MACHINE": reglages.SOCKET_MACHINE,
        "RUN_PAGE": _sous_run(reglages.SOCKET_PAGE),
        "RUN_MACHINE": _sous_run(reglages.SOCKET_MACHINE),
        "RC_DIR": _chemin("`[chemins] rc`", reglages.RC_DIR),
        "RC_ETEINTS": _chemin("`[chemins] etat`", reglages.RC_ETEINTS),
        "PAGE_ENV": _chemin("le fichier d'environnement de la page", PAGE_ENV),
        "CHEMIN": chemin_des_unites(),
        "DELAI_RELECTURE": reglages.RELECTURE_DELAI + 300,  # s : le relecteur, puis de quoi publier ce qu'il a dit
        "DELAI_NUIT": reglages.RELECTURE_NUIT_DELAI + 300,
        "FUSEAU": f" {FUSEAU}" if FUSEAU else "",
        **{f"HEURE_{nom.upper()}": _heure(nom) for nom in reglages.HORAIRES},
    }


def valeurs_des_pages():
    return {"ORIGIN": reglages.ORIGIN, "APP_ORIGIN": reglages.APP_SERVIE}


def valeurs_du_nginx(pages=None, journaux=None, cache=None):
    """`pages` : le dossier d'où nginx sert les pages de secours ; `journaux` : le début du nom de ses journaux ; `cache` : son
    dossier pour les verdicts de session. Par défaut ceux d'une installation en service ; un essai donne les siens."""
    hote, port = _hote(reglages.ORIGIN, "l'adresse de la page")
    hote_app, port_app = _hote(reglages.APP_SERVIE, "l'adresse de l'app")
    if hote_app != hote or port_app == port:
        raise Erreur(f"la page et l'app ont le même hôte et deux ports : {reglages.ORIGIN}, {reglages.APP_SERVIE}")
    certificat = reglages.TLS_CERTIFICAT or CERTBOT.format(hote=hote, fichier="fullchain.pem")
    cle = reglages.TLS_CLE or CERTBOT.format(hote=hote, fichier="privkey.pem")
    if hote == "localhost" and not (reglages.TLS_CERTIFICAT and reglages.TLS_CLE):
        raise Erreur("sans `[projet] domaine`, la page n'a que « localhost » : nginx demande alors `[page] certificat` et `cle`")
    reseaux = _reseaux(reglages.PAGE_RESEAUX, "`[page] reseaux`")
    if not reseaux:
        raise Erreur("`[page] reseaux` est vide : la page ne s'ouvrirait de nulle part")
    app = bool(reglages.APP_MAIN)
    amont, port_main = _amont() if app else ("127.0.0.1:1", 1)
    # Avec une app, ni données ni actions depuis la machine elle-même : le serveur d'un aperçu y tourne.
    donnees = [adresse for adresse in reseaux if not _bouclage(adresse)] if app else reseaux
    if not donnees:
        raise Erreur("`[page] reseaux` ne nomme que la machine elle-même, d'où rien n'est relayé quand le projet sert une app (`[apercu] main`)")
    v = "_".join(reglages.PREFIXE.split("-"))  # un nom de variable de nginx n'a pas de tiret ; un préfixe n'a pas de « _ »
    return {
        **valeurs_des_pages(),
        "PREFIXE": reglages.PREFIXE,
        "V": v,
        "HOTE": hote,
        "PAGE_PORT": port,
        "APP_PORT": port_app,
        "CERTIFICAT": _chemin("`[page] certificat`", certificat),
        "CLE": _chemin("`[page] cle`", cle),
        "RESEAUX": reseaux,
        "RESEAUX_DONNEES": donnees,
        "MACHINE": [*BOUCLAGE, *_reseaux(PAGE_MACHINE, "`[page] machine`")] if app else [],
        "SOCKET_PAGE": _chemin("la socket de la page", reglages.SOCKET_PAGE),
        "SOCKET_MACHINE": _chemin("la socket du relevé de la machine", reglages.SOCKET_MACHINE),
        "TEMOIN_VUE": reglages.TEMOIN_VUE,
        "TEMOIN_SESSION": reglages.TEMOIN_SESSION,
        "APERCU_ACTIF": _chemin("`[chemins] apercu_actif`", reglages.APERCU_ACTIF),
        "APP_AMONT": amont,
        "APERCU_PORT": APERCU_PORT if type(APERCU_PORT) is int and 0 < APERCU_PORT < 65536 else port_main,
        "PAGES": _chemin("le dossier des pages de secours", pages or reglages.INSTALLATION + "/courant/pages"),
        "JOURNAUX": _chemin("les journaux de nginx", journaux or f"/var/log/nginx/{reglages.PREFIXE}."),
        "CACHE": _chemin("le dossier des verdicts de session", cache or f"/run/{reglages.PREFIXE}-nginx-session"),
    }


# ── Ce qui est rendu ───────────────────────────────────────────────────────────────────────────


def unites():
    """{nom de l'unité : son texte}, pour cette installation."""
    # Dans une unité, « % » annonce un champ de systemd : une valeur qui en porte un le double.
    valeurs = {nom: valeur.replace("%", "%%") if isinstance(valeur, str) else valeur for nom, valeur in valeurs_des_unites().items()}
    rendues = {}
    for chemin in sorted(glob.glob(f"{ICI}/systemd/*")):
        nom = os.path.basename(chemin)
        rendues[f"{reglages.PREFIXE}-{nom}"] = rendre(_lire(chemin), valeurs, traits(), f"systemd/{nom}")
    return rendues


def plafond():
    """(frein, limite) de la mémoire des agents, tels que systemd les lit, ou None si les réglages n'en posent pas (`[charge] memoire`). Au
    frein, le noyau les ralentit et leur reprend ce qu'il peut ; à la limite, un dixième plus haut, il arrête ce qui dépasse."""
    if not reglages.MEMOIRE_AGENTS:
        return None
    lue = re.fullmatch(r"([1-9]\d{0,6})([MGT%])", reglages.MEMOIRE_AGENTS)
    if not lue or lue[2] == "%" and int(lue[1]) > 100:
        raise Erreur(f"`[charge] memoire` : « {reglages.MEMOIRE_AGENTS} » n'est ni une taille (« 6G », « 6144M ») ni une part de la machine (« 75% »)")
    if lue[2] == "%":
        part = int(lue[1])
        return f"{part}%", f"{min(100, part + max(1, part // 10))}%"
    mo = int(lue[1]) * MO[lue[2]]
    return f"{mo}M", f"{mo + mo // 10}M"


def fichier_du_plafond():
    """Où systemd le lit, dans le dossier des unités : un ajout à la tranche des agents, au nom de cette installation."""
    return f"{reglages.SLICE}.d/{reglages.PREFIXE}.conf"


def tranche():
    """{nom : texte} de ce que cette installation ajoute à la tranche des agents : leur plafond, ou rien."""
    pose = plafond()
    if not pose:
        return {}
    return {fichier_du_plafond(): f"# Posé par l'installation « {reglages.PREFIXE} » d'Atboard : [charge] memoire, dans ses réglages.\n[Slice]\nMemoryHigh={pose[0]}\nMemoryMax={pose[1]}\n"}


def pages():
    """{nom du fichier : son texte} des pages de secours que nginx sert quand le service ne répond pas."""
    return {os.path.basename(chemin): rendre(_lire(chemin), valeurs_des_pages(), traits(), f"pages/{os.path.basename(chemin)}") for chemin in sorted(glob.glob(f"{ICI}/pages/*.html"))}


def nginx(pages=None, journaux=None, cache=None):
    """La configuration de nginx de cette installation : un fichier à inclure dans son bloc `http`."""
    return rendre(_lire(f"{ICI}/nginx.conf"), valeurs_du_nginx(pages, journaux, cache), traits(), "nginx.conf")


def site():
    """Le nom du fichier de cette installation chez nginx."""
    return f"{reglages.PREFIXE}.conf"


def ecrire(sortie, avec_nginx=False, **nginx_ou):
    """Rend tout dans ce dossier (systemd/, pages/, et nginx.conf s'il est demandé) ; les chemins écrits."""
    rendus = {**{f"systemd/{nom}": texte for nom, texte in {**unites(), **tranche()}.items()}, **{f"pages/{nom}": texte for nom, texte in pages().items()}}
    if avec_nginx:
        rendus["nginx.conf"] = nginx(**nginx_ou)
    for relatif, texte in rendus.items():
        chemin = os.path.join(sortie, relatif)
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(texte)
        os.chmod(chemin, 0o644)
    return sorted(rendus)


def main(argv=None):
    p = argparse.ArgumentParser(prog="rendre.py", description="Rend les unités systemd, les pages de secours et la configuration de nginx d'une installation (ATBOARD_CONFIG).")
    p.add_argument("--sortie", metavar="DOSSIER", help="où écrire : systemd/, pages/, nginx.conf")
    p.add_argument("--nginx", action="store_true", help="rendre aussi la configuration de nginx")
    p.add_argument("--pages", metavar="CHEMIN", help="d'où nginx servira les pages de secours (défaut : la version en service)")
    p.add_argument("--journaux", metavar="PREFIXE", help="le début du nom des journaux de nginx")
    p.add_argument("--cache", metavar="CHEMIN", help="le dossier de nginx pour les verdicts de session")
    p.add_argument("--lister", action="store_true", help="dire ce qui serait rendu, sans rien écrire")
    a = p.parse_args(argv)
    try:
        if a.lister or not a.sortie:
            print("\n".join([*(f"systemd/{nom}" for nom in (*unites(), *tranche())), *(f"pages/{nom}" for nom in pages()), *(["nginx.conf"] if a.nginx else [])]))
            return 0
        for relatif in ecrire(a.sortie, a.nginx, pages=a.pages, journaux=a.journaux, cache=a.cache):
            print(os.path.join(a.sortie, relatif))
    except Erreur as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

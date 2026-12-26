#!/usr/bin/python3
"""Cette machine peut-elle faire tourner l'outil ? Ce que lancent `install.sh --verifier`, avant d'installer, et `atboard verifier`, après.

    ATBOARD_CONFIG=/etc/atboard/<nom>.toml python3 installation/verifier.py [--nginx]

Dans l'ordre : ce qu'il faut à la machine (prerequis.py) ; ce que l'outil lui demandera, essayé pour de vrai (epreuves.py) ; ce que ses
réglages y laissent tourner à la fois ; les comptes, chaque programme disant lui-même s'il est connecté ; et, une fois l'outil installé, ses services et sa page, à son adresse. Rien n'est
posé, rien n'est changé. Sort avec 1 s'il reste une croix.
"""

import argparse
import json
import os
import socket
import ssl
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))

from atboard.socle import comptes, connecteurs, reglages  # noqa: E402
from installation import epreuves, installer, machine, prerequis, rendre  # noqa: E402
from installation.prerequis import ATTENTION, BLOQUE, OK  # noqa: E402

NEUTRE = "·"  # ce qui se dit sans être ni bon ni mauvais
FIN_PROCHE = 10  # jours ; un certificat se renouvelle un mois avant sa fin : à dix jours, c'est que rien ne le renouvelle
ETATS = {"arrete": "est arrêté", "echec": "est en échec", "absent": "n'est pas posé"}
# Ce que la page montre, demandé au même code qu'elle.
SERVICES = "import json\nfrom atboard.outil import nouveaute\nprint(json.dumps(nouveaute.services()))"
CONNEXIONS = """import json
from atboard.versions import connexions
print(json.dumps([{k: x.get(k) for k in ("id", "connecte", "absent", "inconnu")} for x in connexions.tous()]))"""


def _demander(m, programme, delai):
    code, sortie, erreur = m.sonder([rendre.PYTHON, "-B", "-c", programme], env=epreuves.environnement(), cwd=reglages.OUTIL, delai=delai)
    if code:
        raise ValueError(epreuves.raison(erreur))
    return json.loads(sortie)


def les_comptes(m):
    """Chaque compte est-il connecté ? Son programme le dit, dans son unité à lui ; rien de ce qui le connecte n'est lu."""
    if os.geteuid() != 0:
        yield NEUTRE, "la connexion des comptes ne se demande qu'en root"
        return
    for vu in _demander(m, CONNEXIONS, 180):
        compte = vu["id"]
        if vu["absent"] or compte not in comptes.tous():  # GitHub, et les programmes absents : prerequis.py l'a dit
            continue
        qui = f"« {compte} » ({connecteurs.CONNECTEURS[comptes.connecteur(compte)].agent})"
        if vu["connecte"]:
            yield OK, f"{qui} est connecté"
        elif vu["inconnu"]:
            yield NEUTRE, f"{qui} : son programme ne dit pas s'il est connecté — sinon, `{installer.connexion(compte)}`"
        else:
            yield ATTENTION, f"{qui} n'est pas connecté : `{installer.connexion(compte)}`"


def en_service(m):
    """Les services de l'installation, et les deux qui doivent répondre."""
    vus = _demander(m, SERVICES, 60)
    for x in vus:
        if x["etat"] != "ok":
            yield BLOQUE if x["etat"] == "absent" else ATTENTION, f"« {x['nom']} » {ETATS.get(x['etat'], x['etat'])} (`systemctl list-units --all '{reglages.PREFIXE}-*'`)"
    if vus and all(x["etat"] == "ok" for x in vus):
        yield OK, f"ses {len(vus)} services tournent"
    for quoi, chemin, demande, unite in (("la page", reglages.SOCKET_PAGE, "/", reglages.PAGE_UNITE), ("le relevé de la machine", reglages.SOCKET_MACHINE, "/traitements.json", reglages.MACHINE_UNITE)):
        if epreuves.repond(m.ici(chemin), demande, 6):
            yield OK, f"{quoi} répond"
        else:
            yield BLOQUE, f"{quoi} ne répond pas (`journalctl -u {unite}`)"


def _tranche(m):
    """(frein, limite) que systemd applique à la tranche des agents, d'où que cela vienne : des octets, ou None s'il n'y en a pas."""
    lu = dict(x.strip().partition("=")[::2] for x in m.sonder(["systemctl", "show", "--property=MemoryHigh,MemoryMax", reglages.SLICE], delai=20)[1].splitlines())
    return tuple(int(lu[cle]) if lu.get(cle, "").isdigit() else None for cle in ("MemoryHigh", "MemoryMax"))


def _tenus(frein, limite):
    """« freinés à 6144 Mo et arrêtés à 6758 Mo » : ce que ces deux seuils (en octets) font des agents."""
    if frein and limite:
        return f"freinés à {frein >> 20} Mo et arrêtés à {limite >> 20} Mo"
    if frein:
        return f"freinés à {frein >> 20} Mo, sans limite"
    return f"sans frein, arrêtés à {limite >> 20} Mo" if limite else "sans frein ni limite"


def la_charge(m, installe):
    """Ce que les réglages laissent tourner à la fois, en face de ce qu'a la machine : c'est à son propriétaire d'en juger (`[charge]`)."""
    total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    des = lambda n, mots: f"{n} " + (" ".join(f"{mot}s" for mot in mots.split()) if n > 1 else mots)  # noqa: E731
    sessions = f"{des(reglages.SESSIONS_MAX, 'session')} de tâche au plus" if reglages.SESSIONS_MAX else "autant de sessions que de tâches"
    yield NEUTRE, f"{total >> 20} Mo de mémoire et {des(os.cpu_count(), 'cœur')}, pour {sessions} et {des(reglages.LOURDS, 'traitement lourd')} à la fois (`[charge] sessions`, `lourds`)"
    try:
        voulus = rendre.plafond()
    except rendre.Erreur:  # prerequis.py l'a dit, d'une croix
        return
    poses = _tranche(m)
    if not voulus:
        yield (OK, f"les agents sont {_tenus(*poses)}, posés hors de ces réglages") if any(poses) else (NEUTRE, "rien ne limite la mémoire des agents : `[charge] memoire` (« 75% ») garde la machine debout quand ils s'emballent")
        return
    attendus = [total * int(x[:-1]) // 100 if x.endswith("%") else int(x[:-1]) << 20 for x in voulus]
    if not installe:
        yield NEUTRE, f"les agents seront {_tenus(*attendus)}"
    elif all(pose and abs(pose - attendu) <= attendu // 50 for pose, attendu in zip(poses, attendus, strict=True)):  # les deux : le frein seul n'arrête personne
        yield OK, f"les agents sont {_tenus(*poses)}"
    else:
        yield ATTENTION, f"les agents sont {_tenus(*poses)}, et `[charge] memoire` les demande {_tenus(*attendus)} : relance install.sh, ou `systemctl cat {reglages.SLICE}` dit qui passe devant"


def adresse(hote, port=443):
    """La page à son adresse, demandée d'ici : le nom mène quelque part, nginx y répond, son certificat vaut encore."""
    ou = f"https://{hote}"
    try:
        with socket.create_connection((hote, port), timeout=8) as nu, ssl.create_default_context().wrap_socket(nu, server_hostname=hote) as s:
            jours = int((ssl.cert_time_to_seconds(s.getpeercert()["notAfter"]) - time.time()) // 86400)
            s.sendall(f"GET / HTTP/1.1\r\nHost: {hote}\r\nConnection: close\r\n\r\n".encode())
            code = (s.recv(64).split(b" ")[1:2] or [b"rien"])[0].decode("ascii", "replace")
    except socket.gaierror:
        return ATTENTION, f"{hote} ne mène nulle part depuis cette machine : il lui faut un enregistrement DNS"
    except ssl.SSLCertVerificationError as exc:
        return ATTENTION, f"le certificat de {hote} n'est pas reconnu ({exc.verify_message}) : un navigateur préviendra de même"
    except OSError as exc:
        return ATTENTION, f"{ou} ne répond pas d'ici ({exc.strerror or type(exc).__name__}) : nginx, le DNS ou un pare-feu"
    if jours < FIN_PROCHE:
        return ATTENTION, f"le certificat de {hote} finit dans {jours} jour(s), et rien ne l'a renouvelé"
    if code == "403":
        return OK, f"{ou} répond ; pas à cette machine, que `[page] reseaux` ne nomme pas"
    return (OK, f"{ou} répond ; son certificat vaut encore {jours} jours") if code in ("200", "302", "303") else (BLOQUE, f"{ou} répond « {code} »")


def _sans_casser(quoi, constats):
    """Ces constats ; et si l'un d'eux ne se fait pas, on le dit, et la suite se fait."""
    try:
        yield from constats
    except (OSError, ValueError, KeyError, TypeError, rendre.Erreur) as exc:
        yield ATTENTION, f"{quoi} : la vérification n'a pas pu finir ({type(exc).__name__} : {str(exc)[:200]})"


def verifier(m, avec_nginx=False):
    """Dit tout ; 0 si la machine peut faire tourner l'outil, 1 sinon."""
    installe, croix = m.existe(f"{reglages.INSTALLATION}/courant"), 0
    servie = bool(reglages.CHEZ) or m.existe(installer.site_nginx(m)[0])  # nginx a la configuration de cette page
    etapes = [("Ce qu'il faut à la machine", iter(prerequis.verifier(m, avec_nginx or installe and servie and not reglages.CHEZ))),
              ("Ce que l'outil lui demandera, essayé pour de vrai", epreuves.jouer(m)), ("Ce qu'elle portera à la fois", _sans_casser("la charge", la_charge(m, installe))), ("Les comptes", _sans_casser("les comptes", les_comptes(m)))]  # fmt: skip
    if installe:
        etapes.append(("Ce qui est en service", _sans_casser("les services", en_service(m))))
    if installe and servie and reglages.HOTE != "localhost":
        etapes.append(("Son adresse", iter([adresse(reglages.HOTE)])))
    m.sortie(f"Atboard {reglages.VERSION} — cette machine, pour l'installation « {reglages.PREFIXE} » du projet {reglages.PROJET} ({os.path.abspath(reglages.CONFIG)})")
    if os.geteuid() != 0:
        m.sortie("Sans root : la tranche des agents, le groupe de la page et les comptes ne s'essaient pas (`sudo`).")
    for titre, constats in etapes:
        m.titre(titre)
        for niveau, texte in constats:
            m.dit(f"{niveau} {texte}")
            croix += niveau == BLOQUE
    m.sortie(f"\n✗ {croix} chose(s) à régler (les « ✗ » plus haut) : sans cela, l'outil ne marcherait pas ici." if croix else "\n✓ Cette machine peut faire tourner l'outil." + (" Rien n'a été installé." if not installe else ""))
    return 1 if croix else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="verifier.py", description="Vérifie que cette machine peut faire tourner Atboard, sans rien changer (les réglages : ATBOARD_CONFIG).")
    p.add_argument("--nginx", action="store_true", help="vérifie aussi ce qu'il faut à nginx")
    a = p.parse_args(argv)
    if not reglages.CONFIG:
        print(f"✗ aucun fichier de réglages (`--config {reglages.DOSSIER_CONFIG}/<nom>.toml`).", file=sys.stderr)
        return 2
    return verifier(machine.Machine(sortie=lambda texte: print(texte, flush=True)), a.nginx)


if __name__ == "__main__":
    sys.exit(main())

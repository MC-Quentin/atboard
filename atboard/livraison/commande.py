"""`atboard livraison noter | journal | liste | ranger` : ce qu'un agent, un script ou un module du projet dit de sa livraison (registre.py, journal.py)."""

import argparse
import json
import sys
import time

from atboard.livraison import journal as ecrits, ranger, registre
from atboard.socle import commun, reglages

DITS = {"preparation": "en préparation", "accord": "attend l'accord", "en_cours": "en cours", "reussie": "réussie", "partielle": "partielle", "echouee": "échouée", "retour": "revenue en arrière", "abandonnee": "abandonnée"}


def _controle(texte):
    """« tests=ok », « santé=echec: 502 » : (nom, réussi, détail)."""
    nom, _, reste = texte.partition("=")
    verdict, _, detail = reste.partition(":")
    if not nom.strip() or verdict.strip().lower() not in ("ok", "echec", "échec"):
        raise argparse.ArgumentTypeError("« nom=ok » ou « nom=echec: détail »")
    return nom.strip(), verdict.strip().lower() == "ok", detail.strip()


def noter(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard livraison noter"), description="Dit où en est une livraison ; Atboard le garde, hors du dépôt.")
    p.add_argument("commit")
    p.add_argument("etat", choices=[x.replace("_", "-") for x in registre.ETATS])
    p.add_argument("--composant", action="append", default=[], help="obligatoire pour « reussie » et « retour » s'il y en a plusieurs ; se répète")
    p.add_argument("--version", default="", help="la version qui tourne maintenant")
    p.add_argument("--livre", default="", help="le commit réellement en production, si ce n'est pas celui-ci")
    p.add_argument("--vers", default="", help="retour : le commit qui tourne de nouveau ; sinon celui d'avant")
    p.add_argument("--controle", action="append", default=[], type=_controle, help="« nom=ok » ou « nom=echec: détail » ; se répète")
    p.add_argument("--accord", default="", help="qui a donné l'accord ; sans lui, rien n'est « en-cours »")
    p.add_argument("--message", default="", help="une phrase, sans secret")
    p.add_argument("--identite", default="", help="reussie, retour : ce qui tourne pour de bon, l'empreinte d'une image par exemple")
    p.add_argument("--intacte", action="store_true", help="echouee : la production n'a pas bougé")
    p.add_argument("--nouveau", action="store_true", help="un composant qu'Atboard n'a jamais vu")
    a = p.parse_args(argv)
    op = registre.noter(a.commit, a.etat, a.composant, a.version, a.livre, a.vers, a.controle, a.accord, a.message, a.intacte, nouveau=a.nouveau, identite=a.identite)
    print(_ligne(op))
    return 0


def _ligne(op):
    siens = " ; ".join(f"{nom} {DITS[c['etat']]}{' ' + c['version'] if c.get('version') else ''}" for nom, c in op["composants"].items())
    return f"{op['commit'][:12]} {'(retour en arrière) ' if registre.est_un_retour(op) else ''}{DITS[registre.etat_de(op)]} : {siens} (accord : {(op['accord'] or {}).get('par', 'non noté')})"


def journal(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard livraison journal"), description="Lit le journal technique d'une livraison, ou y ajoute ; Atboard le garde, hors du dépôt.")
    p.add_argument("livraison", nargs="?", default="", help="son commit, ou son identifiant ; sans lui, la dernière qui en a un")
    p.add_argument("--etape", default="", help="une étape commence, sous ce titre")
    p.add_argument("--ajouter", action="store_true", help="y copie ce qui arrive sur l'entrée, et le laisse passer : make test 2>&1 | … --ajouter")
    a = p.parse_args(argv)
    ops, ecrire = registre.toutes(), bool(a.etape or a.ajouter)
    if ecrire and not a.livraison:
        raise ValueError("pour y écrire, dis de quelle livraison : son commit")
    siennes = [op for op in ops if a.livraison in (op["id"], op["commit"]) or len(a.livraison) >= 7 and op["commit"].startswith(a.livraison)] if a.livraison else [op for op in ops if ecrits.ecrit_le(op["id"])]
    if not siennes:
        raise ValueError("aucune livraison de ce commit au registre" if a.livraison else "aucune livraison n'a de journal")
    ident = siennes[0]["id"]
    if a.etape:
        ecrits.etape(ident, a.etape)
    if a.ajouter:
        ecrits.copier(ident, sys.stdin.buffer, sys.stdout.buffer)
    if ecrire:
        return 0
    vu = ecrits.lire(ident)
    for x in vu["entrees"] if vu else ():
        print(f"\n{time.strftime('%H:%M:%S', time.localtime(x['t']))}  {x['etape']}" if "etape" in x else x.get("texte") or f"[… {x.get('coupe', 0) // 1000} ko retirés]")
    if not vu:
        print("Rien n'est écrit dans son journal.")
    return 0


def liste(argv):
    ops = registre.toutes()
    if "--json" in argv:
        print(json.dumps([{**op, "etat": registre.etat_de(op)} for op in ops], ensure_ascii=False, indent=1))
        return 0
    for op in ops[:20]:
        print(f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(op['maj']))}  {_ligne(op)}")
    if not ops:
        print(f"Aucune livraison notée ({reglages.LIVRAISONS or 'pas de registre'}).")
    return 0


SOUS_COMMANDES = {"noter": noter, "journal": journal, "liste": liste, "ranger": ranger.commande}

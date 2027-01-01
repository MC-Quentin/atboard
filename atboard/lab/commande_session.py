"""`atboard lab session` : demander au propriétaire de se servir de l'app, puis lire ce que ça a coûté. Court et exact : le verdict, les problèmes
et leur cause, les postes de dépense, ce qui a été fait, ce que l'appareil n'a pas donné. Codes de sortie : ceux de lab/commande.py."""

import argparse
import json
import sys

from atboard.lab import cibles, classer, commande_profil, demande, profils, sessions, synthese_session
from atboard.lab.metriques import PAGE
from atboard.lab.noms import GROUPES
from atboard.socle import commun, reglages

GESTES = ("faire", "voir", "liste", "effacer")
LIGNES = 25  # ce qui a été fait, sans `--tout`
ETATS = {"faite": "faite", "passee": "passée", "pas_faite": "pas faite"}


def _sortir(a, donnees, lignes):
    print(json.dumps(donnees, ensure_ascii=False) if a.json else "\n".join(lignes))


def _faits(vue, tout):
    """Ce qui a été fait, dans l'ordre : les gestes réunis ; avec `tout`, moment par moment, repos compris."""
    if tout:
        lus = [(m["heure"], [m["n"]], m["dit"], m["ou"]) for m in vue["moments"]]
    else:
        lus = [(g["heure"], g["moments"], g["dit"], g["ou"]) for g in vue["gestes"] if not g["calme"]]
    vus, lignes, page = lus if tout else lus[:LIGNES], [], ""
    for heure, l, dit, ou in vus:
        lignes.append(f"  {heure:>5}  {'#' + str(l[0]) + (f' à #{l[-1]}' if len(l) > 1 else ''):<12} {dit}" + (f"   ({ou})" if ou != page else ""))
        page = ou
    return lignes + ([f"  et {len(lus) - len(vus)} autres (--tout)"] if len(lus) > len(vus) else [])


def _probleme(k, p):
    yield f"  {k}. {p['titre']} : {p['perdu_dit']} d'attente, {p['quand']}" + (f", pendant {p['pendant']}" if p["pendant"] else "")
    yield f"     {'Cause : ' + p['cause_dit'] + '. ' if p['cause_dit'] else ''}{p['appui']}"
    if p["indice"]:
        yield f"     {p['indice']}"
    if p["manque"]:
        yield f"     Il manque {p['manque']} : {p['comment']}."
    yield f"     Le pire moment : --moment {p['pire']}"


def _depenses(d):
    if fil := d["fil"]:
        yield "Le fil principal : " + ", ".join(f"{titre.lower()} {part}" for titre, _, part in fil["parts"]) + (f" ; expliqué : {fil['expliquee_dit']} de ce qui n'est pas libre" if fil["expliquee_dit"] else "") + "."
    for p in d["pistes"]:
        yield f"{p['titre']}{' (déclaré par l’app)' if p['declare'] else ''} : ".replace("’", "'") + ", ".join(f"{x['nom']} {x['dit']}" for x in p["postes"]) + "."


def _montrer(s, vue, tout):
    etapes = [f"  {k}. {c['texte']} : {ETATS[c['etat']]}" + (f", en {sessions.heure(c['duree'])}" if c["duree"] is not None else "") for k, c in enumerate(vue["consignes"], 1)]
    dit = vue["synthese"]
    lignes = [f"Session : {sessions.en_clair(s)}" + (f" · {vue['finie']}" if vue["finie"] else " · finie sans au revoir : l'app s'est fermée"), dit["verdict"]]
    lignes += ["Les problèmes, le plus coûteux en tête :", *(x for k, p in enumerate(dit["problemes"], 1) for x in _probleme(k, p))] if dit["problemes"] else []
    lignes += [f"  et {dit['autres']} plus petits (--json)"] if dit["autres"] else []
    lignes += _depenses(dit["depenses"])
    lignes += [*(["Les étapes :", *etapes] if etapes else []), "Ce qui a été fait :", *_faits(vue, tout)]
    lignes += [f"  {sessions.heure(a)} à {sessions.heure(b)} : {quoi}" for a, b, quoi in vue["pauses"] if tout or b - a >= 2000]
    if erreurs := sum(m["erreurs"] for m in vue["moments"]):
        lignes.append(f"Erreurs de l'app : {erreurs}, aux moments {', '.join('#' + str(m['n']) for m in vue['moments'] if m['erreurs'])[:120]}.")
    lignes += ["Absent, l'appareil ne l'a pas donné :", *(f"  {titre} : {raison}" for titre, raison in vue["manque"])] if vue["manque"] else []
    lignes += [f"Attention : {x}." for x in vue["avertissements"]]
    pire = dit["problemes"][0]["pire"] if dit["problemes"] else 1
    return [*lignes, f"Un moment : {reglages.NOM} lab session voir {s['id']} --moment {pire}   (--moment 0 : toute la session ; --arbre : les appels)", f"Session {s['id']}"]


def _un_moment(a, s, vue):
    """Ce moment, et où part son temps : le même classement que celui d'un profil."""
    classer.verifier(a.par, a.tri)
    m = vue["moments"][sessions.moment(s, a.moment)["n"] - 1] if a.moment else None
    try:
        arbre = sessions.arbre(s, a.moment)
    except RuntimeError as exc:
        if not m:
            raise
        arbre, rien = None, str(exc)
    tete = [f"Moment #{m['n']} à {m['heure']}, {m['dit']} ({m['ou']})", *(f"  {titre} : {valeur}" for titre, valeur in m["chiffres"]), *([f"  L'image la plus longue : {m['pourquoi']}"] if m["pourquoi"] else [])] if m else []
    classement = commande_profil.classement(a, arbre) if arbre else []
    _sortir(a, {"moment": m, "classement": classement, "absents": arbre["absents"] if arbre else []}, [*tete, *(commande_profil.montrer(a, arbre, classement)[:-1] if arbre else [rien[:1].upper() + rien[1:] + "."]), f"Session {s['id']}"])
    return demande.FAIT


def _rendre(a, s):
    vue = synthese_session.montree(s)
    if a.moment is not None:
        return _un_moment(a, s, vue)
    _sortir(a, {"session": vue}, _montrer(s, vue, a.tout))
    return demande.FAIT


def cmd_faire(a):
    consignes = sessions.consignes(a.etape)
    cible, _ = cibles.choisir(a.cible)
    if cible.genre != PAGE:
        raise RuntimeError(f"une session se fait dans une page web ; « {cible.nom} » se mesure par `{reglages.NOM} lab mesurer {cible.nom}`")
    s = demande.session(a, cible, consignes)
    return _rendre(a, s) if s else demande.PROPRIETAIRE


def cmd_voir(a):
    return _rendre(a, sessions.trouver(a.session))


def cmd_liste(a):
    vues = sessions.liste(a.cible)
    _sortir(a, {"sessions": vues}, [f"{s['id']}  {sessions.en_clair(s)}" for s in vues] or ["Aucune session."])


def cmd_effacer(a):
    s = sessions.trouver(a.session)
    sessions.effacer(s["id"])
    _sortir(a, {"efface": s["id"]}, [f"Effacée : {sessions.en_clair(s)}"])


class _Analyseur(argparse.ArgumentParser):
    def parse_args(self, argv=None, namespace=None):
        """Sans geste nommé, c'est une demande : `session --etape "…"` vaut `session faire app --etape "…"`."""
        argv = list(sys.argv[1:] if argv is None else argv)
        return super().parse_args(argv if argv and argv[0] in (*GESTES, "-h", "--help") else ["faire", *argv], namespace)


def analyser():
    p = _Analyseur(prog=commun.nommer("atboard lab session"), description="Le propriétaire se sert de l'app, le Lab enregistre ce que chaque geste coûte (docs/lab.md).",
                   epilog=f"Sans geste nommé, demande une session : {reglages.NOM} lab session --etape \"Ouvre la carte\" --etape \"Zoome deux fois\" --attendre 1800")  # fmt: skip
    sous = p.add_subparsers(dest="geste", metavar="<cible> ou <geste>", parser_class=argparse.ArgumentParser)

    def geste(nom, fonction, aide, lecture=True):
        s = sous.add_parser(nom, help=aide, description=aide)
        s.add_argument("--json", action="store_true")
        s.set_defaults(faire=fonction, moment=None, tout=False, piste="", par="nom", tri="propre", chercher="", nombre=classer.DIX, arbre=False)
        if lecture:
            s.add_argument("--moment", type=int, help="un seul moment, et où part son temps ; 0 : toute la session")
            s.add_argument("--tout", action="store_true", help="tout ce qui a été fait, repos compris")
            s.add_argument("--piste", help=f"avec --moment : une seule piste, ou une ressource ({', '.join(profils.RESSOURCES)})")
            s.add_argument("--par", choices=GROUPES, help="avec --moment : regrouper")
            s.add_argument("--tri", choices=classer.TRIS, help="avec --moment : classer")
            s.add_argument("--chercher", help="avec --moment : un nom")
            s.add_argument("--nombre", type=int, help=f"avec --moment : combien de postes par piste ({classer.DIX})")
            s.add_argument("--arbre", action="store_true", help="avec --moment : aussi les appels, en retrait")
        return s

    s = geste("faire", cmd_faire, "demande une session au propriétaire (code 3 tant qu'elle n'est pas finie)")
    s.add_argument("cible", nargs="?", default=cibles.APP)
    s.add_argument("--etape", action="append", default=[], metavar="PHRASE", help="ce qu'il doit faire, une phrase claire ; à répéter, dans l'ordre. Sans elle : un usage libre")
    s.add_argument("--etiquette", default="", help="ce que tu veux retrouver")
    s.add_argument("--attendre", type=int, default=0, help="combien de secondes attendre la fin ; l'avancement se dit à mesure")
    s.add_argument("--main", action="store_true", help=f"depuis une tâche : sur {reglages.BRANCHE} au lieu du commit de la tâche")
    geste("voir", cmd_voir, "une session déjà faite").add_argument("session", nargs="?", default="dernier")
    geste("liste", cmd_liste, "les sessions gardées, la plus récente en tête", lecture=False).add_argument("--cible", default="")
    geste("effacer", cmd_effacer, "en retire une", lecture=False).add_argument("session")
    return p

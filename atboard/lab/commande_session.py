"""`atboard lab session` : relire une session enregistrée par une version d'avant (lab/sessions.py). Court et exact : ce qui a été fait, les moments
les plus coûteux et leurs causes, ce que l'appareil n'a pas donné. Codes de sortie : ceux de lab/commande.py."""

import argparse
import json

from atboard.lab import classer, commande_profil, demande, profils, sessions
from atboard.lab.noms import GROUPES
from atboard.socle import commun, reglages

LIGNES = 25  # ce qui a été fait, sans `--tout`
ETATS = {"faite": "faite", "passee": "passée", "pas_faite": "pas faite"}


def _sortir(a, donnees, lignes):
    print(json.dumps(donnees, ensure_ascii=False) if a.json else "\n".join(lignes))


def _faits(vue, tout):
    """Ce qui a été fait, dans l'ordre. Sans `tout`, le repos ne s'y lit pas, ni les suites d'un même geste."""
    lus = vue["moments"] if tout else [m for m in vue["moments"] if not m["calme"] and not m["dit"].endswith("(suite)")]
    vus, lignes, page = lus if tout else lus[:LIGNES], [], ""
    for m in vus:
        lignes.append(f"  {m['heure']:>5}  #{m['n']:<4} {m['dit']}" + (f"   ({m['ou']})" if m["ou"] != page else ""))
        page = m["ou"]
    return lignes + ([f"  et {len(lus) - len(vus)} autres (--tout)"] if len(lus) > len(vus) else [])


def _montrer(s, vue, tout):
    etapes = [f"  {k}. {c['texte']} : {ETATS[c['etat']]}" + (f", en {sessions.heure(c['duree'])}" if c["duree"] is not None else "") for k, c in enumerate(vue["consignes"], 1)]
    lignes = [f"Session : {sessions.en_clair(s)}" + (f" · {vue['finie']}" if vue["finie"] else " · finie sans au revoir : l'app s'est fermée"), *(["Les étapes :", *etapes] if etapes else []), "Ce qui a été fait :", *_faits(vue, tout)]
    lignes += [f"  {sessions.heure(a)} à {sessions.heure(b)} : {quoi}" for a, b, quoi in vue["pauses"] if tout or b - a >= 2000]
    lignes.append("Les moments les plus coûteux :" if vue["couteux"] else "Aucun moment n'a fait attendre l'écran.")
    for n in vue["couteux"]:
        m = vue["moments"][n - 1]
        quoi = ", ".join(f"{titre.lower()} {valeur}" for titre, valeur in m["chiffres"])
        lignes.append(f"  #{n} à {m['heure']}, {m['dit']} ({m['ou']}" + (f", étape {m['etape'] + 1}" if m["etape"] is not None else "") + f") : {quoi}")
        if m["pourquoi"]:
            lignes.append(f"      l'image la plus longue : {m['pourquoi']}")
    if erreurs := sum(m["erreurs"] for m in vue["moments"]):
        lignes.append(f"Erreurs de l'app : {erreurs}, aux moments {', '.join('#' + str(m['n']) for m in vue['moments'] if m['erreurs'])[:120]}.")
    lignes += ["Absent, l'appareil ne l'a pas donné :", *(f"  {titre} : {raison}" for titre, raison in vue["manque"])] if vue["manque"] else []
    lignes += [f"Attention : {x}." for x in vue["avertissements"]]
    return [*lignes, f"Un moment : {reglages.NOM} lab session voir {s['id']} --moment {vue['couteux'][0] if vue['couteux'] else 1}   (--moment 0 : toute la session ; --arbre : les appels)", f"Session {s['id']}"]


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
    vue = sessions.montree(s)
    if a.moment is not None:
        return _un_moment(a, s, vue)
    _sortir(a, {"session": vue}, _montrer(s, vue, a.tout))
    return demande.FAIT


def cmd_voir(a):
    return _rendre(a, sessions.trouver(a.session))


def cmd_liste(a):
    vues = sessions.liste(a.cible)
    _sortir(a, {"sessions": vues}, [f"{s['id']}  {sessions.en_clair(s)}" for s in vues] or ["Aucune session."])


def cmd_effacer(a):
    s = sessions.trouver(a.session)
    sessions.effacer(s["id"])
    _sortir(a, {"efface": s["id"]}, [f"Effacée : {sessions.en_clair(s)}"])


def analyser():
    p = argparse.ArgumentParser(prog=commun.nommer("atboard lab session"), description="Les sessions qu'une version d'avant a enregistrées. Pour en savoir plus sur l'app d'aujourd'hui : atboard lab trace (docs/profileur.md).")
    sous = p.add_subparsers(dest="geste", metavar="<geste>")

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

    geste("voir", cmd_voir, "une session déjà faite").add_argument("session", nargs="?", default="dernier")
    geste("liste", cmd_liste, "les sessions gardées, la plus récente en tête", lecture=False).add_argument("--cible", default="")
    geste("effacer", cmd_effacer, "en retire une", lecture=False).add_argument("session")
    return p

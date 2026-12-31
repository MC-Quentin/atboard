"""Ce que Discord dit d'une livraison, à partir de ce que le registre vient de noter et de rien d'autre : prête, réussie, échouée, revenue en
arrière. Une réussite est du genre « livraison », le reste du genre « echec », qui sonne (discord/niveaux.py).

Un retour en arrière demandé depuis la page se dit sous son nom : il a son résultat à lui.

Prête, elle attend l'accord : c'est une question, posée avec les autres (pr/questions.py), qui se rappelle et s'efface une fois répondue ;
d'ici ne vient que ce qui lui manque (`reserves`). L'accord, lui, se donne toujours dans la page."""

import subprocess

from atboard.discord import niveaux
from atboard.livraison import controles
from atboard.livraison.etats import ECHOUEE, RETOUR, REUSSIE, est_un_retour
from atboard.pr import controles as de_pr
from atboard.pr import github
from atboard.socle import commun

RECENTE = 86400  # s : une livraison d'avant, qu'un module note après coup, n'est pas une nouvelle


def reserves(op, etat):
    """Ce qui manque à cette livraison, en trois mots chacun ; vide si rien ne manque, ou si GitHub ne répond pas."""
    try:
        prs = github.github_prs() if any(x["numero"] for x in op["part"]) else []
        return de_pr.reserves(controles.de(op, prs, etat))
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:  # l'annonce part sans elles
        commun.dire(f"réserves d'une livraison : {type(exc).__name__}")
        return []


def _porte(op):
    numeros = [f"#{x['numero']}" for x in op["part"] if x["numero"]]
    return f" ({', '.join(numeros[:6])}{f' et {len(numeros) - 6} de plus' if len(numeros) > 6 else ''})" if numeros else ""


def dire(op, etat, noms, message, age=0):
    """`noms` : les composants dont l'état vient de changer ; aucun, il n'y a rien de neuf à dire. `age` : depuis quand c'est arrivé, en secondes."""
    if not noms or age > RECENTE or etat not in (REUSSIE, ECHOUEE, RETOUR):
        return
    if etat == REUSSIE:
        siens = [f"{n} {op['composants'][n].get('version') or ''}".strip() for n in noms]
        manque = reserves(op, etat)
        texte = f"✅ {'Retour en arrière réussi' if est_un_retour(op) else 'Livraison réussie'} : {', '.join(siens)}{_porte(op)}{' ; réserves : ' + ', '.join(manque) if manque else ''}"
    else:
        intacte = " ; la production n'a pas bougé" if etat == ECHOUEE and all(op["composants"][n].get("intacte") for n in noms) else ""
        quoi = "Retour en arrière échoué" if est_un_retour(op) else f"Livraison {'échouée' if etat == ECHOUEE else 'revenue en arrière'}"
        texte = f"⚠ {quoi} : {', '.join(noms)}{f', {message}' if message else ''}{intacte}"
    niveaux.signaler("livraison" if etat == REUSSIE else "echec", texte, detache=True)  # sans agent pour le dire, personne d'autre ne préviendrait

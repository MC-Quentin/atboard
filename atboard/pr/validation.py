"""Ce que le propriétaire a validé (`[pr] validation`) : il essaie d'abord une PR en brouillon, la valide, et sa CI passe une seule fois.

    1. L'agent laisse sa PR en brouillon ; quand il a fini, elle est « à essayer » (pr/decider.py).
    2. « Valider » la passe en prête, pour CE commit (versions/valider.py) : la CI part. Ce qui s'en note est ici.
    3. CI verte : « Fusionner », un second geste. L'aperçu qu'il a déjà ouvert ne lui est plus conseillé (pr/rendu.py).
    4. CI en échec : l'agent en est averti, une fois (pr/suivi.py), et corrige sur la PR prête.
    5. Un changement repart à l'essai : la poussée qui l'apporte remet d'abord la PR en brouillon (pr/pousser.py).

C'est l'ordre ordinaire ; `validation = false` l'éteint. Une PR passée en prête autrement n'a rien ici : elle se fusionne sans tout cela."""

import os
import time

from atboard.socle import ajustes, commun, reglages

GARDEES, TETES = 300, 20


def _fichier():
    return f"{reglages.STATE}/validees.json"


def de(numero):
    """{branche, sha, t, vu} de cette PR, avec `tetes`, `averti` et `repare` s'il y a lieu ; vide : pas validée. `vu` : l'aperçu de ce commit
    avait été ouvert ; `tetes` : celles d'après que sa validation couvre encore ; `averti` : l'agent sait que la CI a échoué ; `repare` : il a
    poussé une correction de cette CI."""
    return (commun.lire_json(_fichier()).get(str(numero)) or {}) if ajustes.valeur("pr.validation") else {}


def de_la_branche(branche):
    """(numéro, ce qui est noté) de la PR validée de cette branche, ou None."""
    siennes = [(int(n), v) for n, v in commun.lire_json(_fichier()).items() if v.get("branche") == branche] if ajustes.valeur("pr.validation") else []
    return max(siennes, key=lambda x: x[0], default=None)


def _ecrire(changer):
    os.makedirs(reglages.STATE, exist_ok=True)
    with commun.verrou(reglages.STATE, ".validees"):
        toutes = commun.lire_json(_fichier())
        changer(toutes)
        commun.ecrire_json(_fichier(), dict(sorted(toutes.items(), key=lambda kv: kv[1]["t"])[-GARDEES:]))


def noter(numero, branche, sha, vu):
    _ecrire(lambda toutes: toutes.update({str(numero): {"branche": branche, "sha": sha, "t": int(time.time()), "vu": bool(vu)}}))


def couvertes(validee):
    """Les têtes que cette validation couvre, la plus récente en dernier : le commit qu'il a vu, puis celles où pr/pousser.py n'a rien trouvé de neuf."""
    return [validee["sha"], *(validee.get("tetes") or [])]


def couvrir(numero, tete):
    """Cette tête n'apporte rien qu'il n'ait vu : main reprise, une CI corrigée."""
    def changer(toutes):
        if str(numero) in toutes:
            toutes[str(numero)]["tetes"] = [*(toutes[str(numero)].get("tetes") or []), tete][-TETES:]

    _ecrire(changer)


def ajouter(numero, **faits):
    """Un fait de plus sur une PR validée ; rien si elle ne l'est plus."""
    _ecrire(lambda toutes: toutes[str(numero)].update(faits) if str(numero) in toutes else None)


def oublier(numero):
    _ecrire(lambda toutes: toutes.pop(str(numero), None))

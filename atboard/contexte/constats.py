"""Ce que l'outil constate d'une tâche sans croire personne : la CI de sa PR, une relecture, la validation du propriétaire.

Rien n'en est écrit tant que la tâche vit : une CI verte hier ne l'est peut-être plus. À la fin de la tâche, ce qui était vrai alors
reste dans sa fiche (archives.py)."""

from atboard.pr import regles, validation
from atboard.relecture import points
from atboard.socle import reglages

CI, RELECTURE, LUI = "ci", "relecture", "proprietaire"


def de(pr):
    """[{par, dit, ok}] de cette PR ; vide si la tâche n'en a pas, ou que personne n'y a encore rien vérifié."""
    if not pr:
        return []
    tete, numero, out = pr.get("headRefOid") or "", pr["number"], []
    ici = f" au commit {tete[:8]}" if tete else ""
    if any(etat == "SUCCESS" or regles.rate(etat) for etat, _, _ in regles.latest_checks(pr)):  # sans contrôle joué, « verte » ne prouve rien
        etat = regles.ci_state(pr)
        if etat in ("ok", "echec"):
            out.append({"par": CI, "ok": etat == "ok", "dit": f"CI de la PR #{numero} {'réussie' if etat == 'ok' else 'en échec : ' + ', '.join(c['nom'] or '?' for c in regles.failed_checks(pr))}{ici}"})
    relue = points.review_of(pr)
    if relue:
        reste = relue["bloquantes"] + relue["importantes"] + relue["mineures"]
        quoi = f"{reste} point{'s' if reste > 1 else ''} encore ouvert{'s' if reste > 1 else ''}" if reste else "aucun point ouvert"
        out.append({"par": RELECTURE, "ok": not reste and relue["a_jour"], "dit": f"relecture de la PR #{numero} : {quoi}" + ("" if relue["a_jour"] else ", sur une version d'avant")})
    if validee := validation.de(numero):
        couverte = tete in validation.couvertes(validee)
        out.append({"par": LUI, "ok": couverte or pr.get("state") == "MERGED", "dit": f"PR #{numero} essayée et validée par le propriétaire au commit {validee['sha'][:8]}" + ("" if couverte or not tete else ", elle a changé depuis")})
    if pr.get("state") == "MERGED":
        out.append({"par": LUI, "ok": True, "dit": f"PR #{numero} fusionnée dans {reglages.BRANCHE}"})
    return out

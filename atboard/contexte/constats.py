"""Ce que l'outil constate d'une tâche sans croire personne : la CI de sa PR, une relecture, la validation du propriétaire.

Rien n'en est écrit tant que la tâche vit : une CI verte hier ne l'est peut-être plus. À la fin de la tâche, ce qui était vrai alors
reste dans sa fiche (archives.py).

`de` : ce que lira un autre agent, en phrases. `controles` : la liste que voit le propriétaire avant de décider, chacun avec son état."""

from atboard.contexte import fiche
from atboard.pr import controles as de_pr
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
        etat, ailleurs = regles.ci_state(pr), regles.hors_de_github(pr)
        if etat in ("ok", "echec"):
            out.append({"par": CI, "ok": etat == "ok", "dit": f"{'tests' if ailleurs else 'CI'} de la PR #{numero} {('réussis hors de GitHub' if ailleurs else 'réussie') if etat == 'ok' else 'en échec : ' + ', '.join(c['nom'] or '?' for c in regles.failed_checks(pr))}{ici}"})
    relue = points.review_of(pr)
    if relue:
        reste = relue["bloquantes"] + relue["importantes"] + relue["mineures"]
        quoi = f"{reste} point{'s' if reste > 1 else ''} encore ouvert{'s' if reste > 1 else ''}" if reste else "aucun point ouvert"
        out.append({"par": RELECTURE, "ok": not reste and relue["a_jour"], "dit": f"relecture de la PR #{numero} : {quoi}" + ("" if relue["a_jour"] else ", sur une version d'avant") + (" ; ses corrections ont été vérifiées sur celle-ci" if relue["verifiee"] else "")})
    if validee := validation.de(numero):
        couverte = tete in validation.couvertes(validee)
        out.append({"par": LUI, "ok": couverte or pr.get("state") == "MERGED", "dit": f"PR #{numero} essayée et validée par le propriétaire au commit {validee['sha'][:8]}" + ("" if couverte or not tete else ", elle a changé depuis")})
    if pr.get("state") == "MERGED":
        out.append({"par": LUI, "ok": True, "dit": f"PR #{numero} fusionnée dans {reglages.BRANCHE}"})
    return out


def controles(pr, nom=None):
    """Les contrôles d'une PR (pr/controles.py), et ceux que porte la fiche de sa tâche : des nombres, jamais ses mots, que seul le propriétaire lit."""
    points = fiche.lire(nom)["points"] if pr and nom else []
    return [*de_pr.de(pr), *_de_la_fiche([p for p in points if not p.get("regle")], (pr or {}).get("headRefOid") or "")]


def _de_la_fiche(points, tete):
    faits, out = [p for p in points if p["genre"] == "verifie"], []
    tests = [p["verifie"] for p in faits if (p.get("verifie") or {}).get("par") == "test"]
    ici = [t for t in tests if t.get("commit") == tete and not t.get("modifie")]
    if tests:
        rates, avant = sum(t.get("code") != 0 for t in ici), len(tests) - len(ici)
        etat, dit = ((de_pr.ECHOUE, f"{rates} en échec sur {len(ici)}") if rates else (de_pr.A_REFAIRE, f"{de_pr.nombre(avant, 'test')} d'avant le dernier changement") if avant
                     else (de_pr.REUSSI, f"{de_pr.nombre(len(ici), 'test')} lancé{'s' if len(ici) > 1 else ''} par Atboard sur cette version"))  # fmt: skip
        out.append(de_pr.controle("tests", etat, dit, {de_pr.ECHOUE: "tests en échec", de_pr.A_REFAIRE: "tests à refaire"}.get(etat, ""), "Tests de la tâche"))
    if dits := sum(not p.get("verifie") for p in faits):
        out.append(de_pr.controle("dits", de_pr.DECLARE, f"{de_pr.nombre(dits, 'contrôle')} que personne n'a vérifié{'s' if dits > 1 else ''}", nom="Dits faits par l'agent"))
    if restent := sum(p["genre"] == "reste" for p in points):
        out.append(de_pr.controle("reste", de_pr.NON_FAIT, f"{de_pr.nombre(restent, 'point')} noté{'s' if restent > 1 else ''} dans la fiche", f"{de_pr.nombre(restent, 'point')} à vérifier", "Reste à vérifier"))
    return out

"""Revenir à la version d'avant, un composant à la fois : laquelle est-ce, et qu'est-ce que cela retire ? Rien n'est changé ici ; le geste est dans
versions/revenir.py, et la bascule au module du projet.

« D'avant » se lit dans ce qui a tourné, rejoué dans l'ordre : ce que dit le registre, ce que dit le projet, et ce que la page a vu en production à chaque
préparation. Remettre une version efface celles d'après : revenir une seconde fois recule donc encore, au lieu de remettre ce qu'on vient de retirer.

Dans le doute, rien n'est proposé, et la raison est dite : une version d'avant sans commit connu, un commit que ni le dépôt ni GitHub n'ont plus, ou deux
dires contraires sur ce qui tourne. Une seule exception : une bascule échouée en route. Ce qui tournait avant elle est sûr, et c'est là qu'on en a besoin ; si
c'est un retour en arrière qui a échoué ainsi, le même se propose de nouveau."""

from atboard.livraison import contenu, registre
from atboard.socle import depot


def _lignes(nom, livraisons, ops):
    vues = [x for op in ops for x in op.get("production") or ()] + list(livraisons if isinstance(livraisons, list) else ()) + registre.lignes(ops, identites=True)
    siennes = [x for x in vues if isinstance(x, dict) and x.get("composant") == nom and not x.get("doute") and isinstance(x.get("date"), (int, float))]
    return sorted(siennes, key=lambda x: x["date"])


def _meme(a, b):
    """Deux dires parlent-ils de la même version ? Le commit tranche ; l'un des deux ne le dit pas, le numéro."""
    return a["livre"] == b["livre"] if a["livre"] and b["livre"] else bool(a["version"]) and a["version"] == b["version"]


def _dit(x):
    livre = x.get("livre") if isinstance(x.get("livre"), str) else ""
    return {"livre": contenu.reel(x) or livre, "version": str(x.get("version") or ""), "date": x["date"], "identite": x.get("identite") or ""}


def histoire(nom, livraisons, ops):
    """Ce qui a tourné et compte encore, la plus récente à la fin : [{livre, version, date, identite}]."""
    pile = []
    for x in map(_dit, _lignes(nom, livraisons, ops)):
        rang = next((i for i, y in enumerate(pile) if _meme(x, y)), None)
        if rang is None:
            pile.append(x)
            continue
        del pile[rang + 1 :]
        pile[rang].update({k: x[k] for k in ("livre", "version", "identite") if x[k] and (k == "identite" or not pile[rang][k])})
    return pile


def _apres_un_echec(nom, doute, pile, ops):
    """Ce qu'il faut remettre quand la dernière bascule a échoué en route ; None : ce doute-là vient d'ailleurs, rien ne s'en déduit."""
    if next((x.get("doute") for x in reversed(registre.lignes(ops)) if x["composant"] == nom), None) != doute:
        return None
    en_route = [op for op in ops if (c := op["composants"].get(nom)) and c["etat"] == registre.ECHOUEE and not c.get("intacte")]
    ratee = max(en_route, key=lambda op: op["composants"][nom]["t"])
    return [{"date": 0, "identite": "", **ratee["vers"]}] if registre.est_un_retour(ratee) else pile[-1:]


def _retire(vers, ici, prs):
    """Ce que la version qui tourne a de plus que celle qui revient : {prs : [{numero, titre}], sans : les sujets des commits sans PR}, le plus récent d'abord."""
    titres = {pr["number"]: pr["title"] for pr in prs or []}
    de_la_pr = {oid: pr["number"] for pr in prs or [] if (oid := (pr.get("mergeCommit") or {}).get("oid"))}
    siennes, sans = {}, []
    for c in reversed(contenu.comparer(vers, ici, prs)[0]):
        if n := contenu.numero(c.sujet) or de_la_pr.get(c.sha):
            siennes.setdefault(n, {"numero": n, "titre": titres.get(n) or c.sujet})
        else:
            sans.append(c.sujet)
    return {"prs": list(siennes.values()), "sans": sans}


def proposer(nom, etat, livraisons, ops, prs):
    """{composant, remplace, vers, retire} ; {composant, refus} : pourquoi ce n'est pas possible. `ops` : le registre, la plus ancienne d'abord.

    `vers` et `remplace` : {livre, version, date} ; le commit de `remplace` est None, et `retire` aussi, quand ce qui tourne n'est pas sûr."""
    ici = next((x for x in etat["production"] if x["composant"] == nom), None)
    if not ici:
        return {"composant": nom, "refus": "ce composant n'est pas en production"}
    pile = histoire(nom, livraisons, ops)
    if ici["livre"]:
        rang = next((i for i, y in enumerate(pile) if y["livre"] == ici["livre"]), None)
        avant = (pile[:rang] if rang is not None else pile)[-1:]
    elif not ici.get("doute") or (avant := _apres_un_echec(nom, ici["doute"], pile, ops)) is None:
        return {"composant": nom, "refus": f"on ne sait pas ce qui tourne ({ici.get('doute') or 'son commit est inconnu'}) : la version d'avant ne peut donc pas s'en déduire"}
    if not avant or not avant[0]["livre"]:
        quoi = f"la version d'avant, {avant[0]['version']}, n'a pas dit son commit" if avant and avant[0]["version"] else "la version d'avant n'est pas connue : aucune n'a été notée avant celle-ci"
        return {"composant": nom, "refus": quoi}
    vers = avant[0]
    if not depot.has_commit(vers["livre"]):
        return {"composant": nom, "refus": f"le commit de la version d'avant ({' '.join(x for x in (vers['version'], vers['livre'][:7]) if x)}) n'existe plus, ni ici, ni sur GitHub"}
    return {"composant": nom, "vers": vers, "remplace": {k: ici.get(k) for k in ("livre", "version", "date", "doute")}, "retire": _retire(vers["livre"], ici["livre"], prs) if ici["livre"] else None}

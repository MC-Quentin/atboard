"""`--comparer` : la branche principale, puis la version de la tâche, dans le même onglet, avec les mêmes gestes et le même nombre de passages. Chaque passage
recharge la page. Le verdict est celui du Lab (lab/comparer.py) : un écart plus petit que le bruit des passages n'en est pas un."""

from atboard.lab import comparer, metriques
from atboard.socle import reglages
from atboard.tester import essais, resume

PASSAGES = 3  # comptés, de chaque côté ; un de plus, avant eux, remplit la mémoire du navigateur
DE_CHARGEMENT = ("requetes", "octets")
SOURCES = "l'onglet du propriétaire"


def _noms(b, suite):
    """{nom: (mesure du catalogue, valeur)} de ce passage : son chargement, toute la suite, puis chaque geste."""
    faites = {}
    for cle, v in (b["chargement"]["mesures"] if b["chargement"] else {}).items():
        m = metriques.de(cle)
        if cle in DE_CHARGEMENT:
            faites[f"chargement_{cle}"] = m._replace(titre=f"{m.titre}, au chargement"), v
        elif cle in ("ttfb", "fcp", "lcp") or not b["mesure"]:
            faites[cle] = m, v
    if not b["mesure"]:
        return faites
    for cle, v in b["mesure"]["mesures"].items():
        faites[cle] = metriques.de(cle) or metriques.Metrique("reponse", "Réponse à un geste, au pire", "ms", plancher=16), v
    for x in b["mesure"]["gestes"] if len(suite) > 1 else ():
        for cle in ("cadence", "image_p95"):
            if x[cle] is not None:
                m = metriques.de(cle)
                faites[f"geste{x['n'] + 1}_{cle}"] = m._replace(titre=f"Geste {x['n'] + 1}, {suite[x['n']]['sorte']} : {m.titre[0].lower()}{m.titre[1:]}"), x[cle]
    return faites


def _releve(ident, passages, suite):
    """Ces passages, tels que `comparer` lit un relevé. Rien n'en est rangé dans le Lab."""
    lus = [_noms(b, suite) for b in passages]
    mesures = {}
    for cle, (m, _) in (lus[-1] if lus else {}).items():
        mesures[cle] = metriques.resumer(m, [x[cle][1] if cle in x else None for x in lus], SOURCES)
    dits = {d.removeprefix("Attention : ").rstrip(".") for b in passages for d in resume.avertir(b, b["mesure"])}
    return {"id": ident, "cible": "app", "empreinte": "", "scenario": "tester", "protocole": {"duree": 0, "passages": len(passages)}, "conditions": passages[-1]["conditions"] or {}, "avertissements": sorted(dits), "mesures": mesures}


def _erreurs(passages):
    return {x["dit"]: None for b in passages for m in (b["chargement"], b["mesure"]) if m for x in m["erreurs"]["dites"]}


def jouer(passer, suite, dire):
    """{avant, apres} : les passages de chaque côté. `passer(côté, garder)` en fait un : son bilan."""
    cotes = {}
    for cote, quoi in ((essais.MAIN, reglages.BRANCHE), (essais.VERSION, "ta version")):
        dire(f"{quoi} : {PASSAGES} passages")
        passer(cote, None, False)
        cotes[cote] = [passer(cote, suite, cote == essais.VERSION and k == PASSAGES - 1) for k in range(PASSAGES)]
    return cotes[essais.MAIN], cotes[essais.VERSION]


def comparaison(avant, apres, suite):
    """Ce que dit `comparer`, et les erreurs que la version ajoute."""
    dit = comparer.comparer(_releve("avant", avant, suite), _releve("apres", apres, suite))
    deja = _erreurs(avant)
    return {**dit, "erreurs_en_plus": [x for x in _erreurs(apres) if x not in deja], "passages": PASSAGES}


def _ligne(x):
    m = metriques.du_releve(x["mesure"], x)
    dire = lambda v: metriques.dire(v, x["unite"], m.decimales)  # noqa: E731
    return f"  {x['titre']} : {dire(x['avant'])} → {dire(x['apres'])}" + (f" ({x['pourcent']:+g} %)" if x["pourcent"] is not None else "") + f", bruit {dire(x['bruit'])}"


def en_clair(dit, avant, apres, suite, details=False):
    """Le même résumé, d'un côté à l'autre : ce qui est moins bien, ce qui est mieux, et ce qui ne se distingue pas du bruit."""
    fin = apres[-1]
    lignes = [resume.tete(fin), f"{reglages.BRANCHE} → {fin['version']}, {PASSAGES} passages de chaque côté, page rechargée à chaque fois"]
    if not dit["comparable"]:
        return [*lignes, f"Ces deux côtés ne se comparent pas : {', '.join(dit['obstacles'])}."]
    for x in {m["raison"]: m for b in (*avant, *apres) for m in (b["mesure"] or {"gestes": ()})["gestes"] if m["etat"] != "fait"}.values():
        lignes.append(f"Attention : geste {x['n'] + 1} manqué, {x['raison']}.")
    lignes += [f"Attention, {x}." for x in dit["reserves"]]
    par = {v: [x for x in dit["lignes"] if x["verdict"] == v] for v in (comparer.MOINS_BIEN, comparer.MIEUX, comparer.PAREIL, comparer.SANS_AVIS)}
    for v, titre in ((comparer.MOINS_BIEN, "Moins bien, au-delà du bruit :"), (comparer.MIEUX, "Mieux, au-delà du bruit :")):
        if par[v]:
            lignes += [titre, *map(_ligne, par[v] if details else par[v][:8])]
    autres = [*par[comparer.PAREIL], *par[comparer.SANS_AVIS]]
    if details:
        lignes += ["Sans écart net :", *map(_ligne, autres)]
    elif autres:
        lignes.append(f"Sans écart net : {', '.join(x['titre'] for x in autres[:8])}" + (f", et {len(autres) - 8} de plus" if len(autres) > 8 else ""))
    if dit["absents"]:
        lignes.append("Absent d'un côté : " + ", ".join(f"{x['titre']} ({'avant' if x['manque'] == 'avant' else 'après'})" for x in dit["absents"][:6]))
    if dit["erreurs_en_plus"]:
        lignes += ["Erreurs que ta version ajoute :", *resume.cite(dit["erreurs_en_plus"][:5])]
    if fin["mesure"]:
        lignes += resume.lourdes(fin["mesure"], resume.LOURDES)
    if fin["vu"]:
        lignes += resume.image(fin["vu"], fin["image"])
    return [*lignes, "Verdict : au moins une mesure est moins bonne." if par[comparer.MOINS_BIEN] else "Verdict : rien n'est nettement moins bon."]

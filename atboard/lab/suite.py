"""La suite rapide : quelques scénarios courts d'une page, en une seule demande. Ce qui la compose, ce qui est déjà mesuré, et son bilan.

Elle tient en trois minutes environ par version. Le verdict d'une comparaison est celui de lab/comparer.py, scénario par scénario, tel quel."""

import time

from atboard.lab import cibles, comparer, metriques, missions, releves, visee
from atboard.lab.metriques import PAGE
from atboard.socle import depot, reglages

DE_BASE = ("chargement", "repos")
SECONDES = 180  # par version, chauffe comprise
PASSAGES = 3  # de quoi connaître le bruit ; au-delà, la suite n'est plus rapide
RECENT = 7200  # s : au-delà, l'appareil a trop pu changer (chaleur, batterie, autres pages) pour reprendre ses passages
MOINS_BIEN, RIEN, INCOMPARABLE = "moins_bien", "rien_de_moins_bien", "incomparable"


# ── Ce qui la compose ──────────────────────────────────────────────────────────────────────────


def composer(cible):
    """([{"scenario", "protocole"}], [(scénario laissé de côté, raison)]). Le projet choisit (`[lab] suite`) ; sinon : au chargement, au repos, et
    ceux que ses modules y déclarent (`suite=True`). Trop longue, ses passages raccourcissent ; puis les derniers scénarios n'y tiennent plus."""
    if cible.genre != PAGE:
        raise RuntimeError(f"la suite vaut pour une page ; « {cible.nom} » se mesure par `{reglages.NOM} lab mesurer {cible.nom}`")
    siens = cibles.scenarios(PAGE)
    voulus = list(dict.fromkeys(str(x) for x in reglages.LAB_SUITE)) or [*DE_BASE, *(s.nom for s in siens.values() if s.suite)]
    laisses = [(nom, "scénario inconnu pour une page") for nom in voulus if nom not in siens]
    choisis = [siens[nom] for nom in voulus if nom in siens]
    if not choisis:
        raise RuntimeError(f"la suite est vide : `[lab] suite` n'y met aucun scénario qui vaille pour une page ({', '.join(siens)})")
    regles = [cibles.protocole(s) for s in choisis]
    longue = lambda: sum(map(cibles.secondes, choisis, regles)) > SECONDES  # noqa: E731
    for cle, haut in (("passages", PASSAGES), ("duree", cibles.DUREE_MIN)):
        if longue():
            regles = [{**p, cle: min(p[cle], haut)} for p in regles]
    while longue() and len(choisis) > 1:
        laisses.append((choisis.pop().nom, "la suite tient en trois minutes"))
        regles.pop()
    return [{"scenario": s.nom, "protocole": p} for s, p in zip(choisis, regles, strict=True)], laisses


# ── Ce qui est déjà mesuré ─────────────────────────────────────────────────────────────────────


def faites(cible, etapes, vise, depuis=0):
    """Les suites déjà faites sur cette version, la plus récente en tête : [{"id", "t", "commit", "vue", "modifie", "appareil", "nom", "releves": {scénario: relevé},
    "manques"}]. Mêmes scénarios, mêmes durées, même commit ; pas plus vieilles que RECENT, ni qu'une demande de tout refaire (`depuis`)."""
    commit, trouvees = vise["commit"] or releves.commit_de(reglages.MAIN)["commit"], []
    for d in sorted(missions.toutes(), key=lambda d: -d["maj"]):
        if d["etat"] != missions.FINIE or not d["suite"] or (d["cible"], d["etapes"]) != (cible.nom, etapes) or d["maj"] < max(depuis, time.time() - RECENT):
            continue
        vus = [releves.lire(x) for x in d["releves"]]
        if not all(vus) or any(r["version"]["commit"] != commit or r["empreinte"] != cible.empreinte for r in vus) or not commit:
            continue
        trouvees.append({"id": d["id"], "t": d["maj"], "commit": commit, "vue": vus[0]["version"]["vue"], "modifie": any(r["version"]["modifie"] for r in vus),
                         "appareil": vus[0]["conditions"]["appareil"], "nom": vus[0]["conditions"]["nom"], "releves": {r["scenario"]: r for r in vus}, "manques": d["manques"]})  # fmt: skip
    return trouvees


def paire(avant, apres):
    """(avant, après) du même appareil, les plus récentes ; ou ce qui manque pour en avoir une : (None, l'appareil où finir). Celui qui a
    mesuré en dernier décide : c'est celui que le propriétaire a en main."""
    toutes_ = sorted([*avant, *apres], key=lambda f: -f["t"])
    if not toutes_:
        return None, None
    ici = toutes_[0]["appareil"]
    a, b = (next((f for f in l if f["appareil"] == ici), None) for l in (avant, apres))
    return ((a, b), None) if a and b else (None, toutes_[0])


# ── Le bilan ───────────────────────────────────────────────────────────────────────────────────


def _titre(scenario):
    connus = cibles.scenarios(PAGE)
    return connus[scenario].titre if scenario in connus else scenario


def _manques(faite, quoi=""):
    return [f"Pas mesuré{quoi} : {_titre(m['scenario'])} ({m['raison']})." for m in faite["manques"]]


def _version(faite):
    nom = reglages.BRANCHE if faite["vue"] == visee.MAIN else "la tâche"
    return f"{nom} {faite['commit'][:8]}{' modifié' if faite['modifie'] else ''}"


def bilan(faite, laisses=()):
    """(données, lignes) d'une suite : par scénario, ce qui est à surveiller, ce qui va, ce qui pèse."""
    dits, lignes = [], [f"Suite sur {_version(faite)}, {faite['nom']}"]
    for nom, r in faite["releves"].items():
        dit = comparer.synthese(r)
        dits.append({"scenario": nom, "titre": _titre(nom), "releve": r["id"], "mesures": {k: {c: m[c] for c in ("valeur", "min", "max", "unite")} for k, m in r["mesures"].items()},
                     "surveiller": dit["surveiller"], "va": dit["va"], "pese": dit["pese"], "avertissements": r["avertissements"]})  # fmt: skip
        lignes.append(f"{_titre(nom)} (relevé {r['id']}) : {len(dit['surveiller'])} à surveiller, {len(dit['va'])} qui {'vont' if len(dit['va']) > 1 else 'va'}")
        lignes += [f"  ! {x['texte']}" for x in dit["surveiller"]] + [f"  {x}" for x in dit["pese"]] + [f"  Attention : {x}." for x in r["avertissements"]]
    lignes += [*_manques(faite), *(f"Laissé de côté : {nom} ({raison})." for nom, raison in laisses)]
    return {"etat": "finie", "version": {"commit": faite["commit"], "vue": faite["vue"], "modifie": faite["modifie"]}, "appareil": faite["nom"], "scenarios": dits,
            "manques": faite["manques"], "laisses": [{"scenario": n, "raison": r} for n, r in laisses]}, lignes  # fmt: skip


def _ecart(x):
    m = metriques.du_releve(x["mesure"], x)
    avant, apres = (metriques.dire(v, x["unite"], m.decimales) for v in (x["avant"], x["apres"]))
    return f"{x['titre']}, {avant} → {apres}" + (f" ({x['pourcent']:+.0f} %)" if x["pourcent"] else "")


def confronter(avant, apres, laisses=()):
    """(données, lignes, verdict) de deux suites du même appareil."""
    dits, lignes = [], [f"Suite : {_version(avant)} → {_version(apres)}, {apres['nom']}"]
    for nom in [n for n in avant["releves"] if n in apres["releves"]]:
        a, b = avant["releves"][nom], apres["releves"][nom]
        dit = comparer.comparer(a, b)
        dits.append({"scenario": nom, "titre": _titre(nom), "avant": a["id"], "apres": b["id"], "comparaison": dit})
        if not dit["comparable"]:
            lignes.append(f"{_titre(nom)} : ne se compare pas ({', '.join(dit['obstacles'])})")
            continue
        mal, bien = ([x for x in dit["lignes"] if x["verdict"] == v] for v in (comparer.MOINS_BIEN, comparer.MIEUX))
        lignes.append(f"{_titre(nom)} : {len(mal)} moins bien, {len(bien)} mieux, {len(dit['lignes']) - len(mal) - len(bien)} sans différence nette ou sans avis")
        lignes += [f"  moins bien : {_ecart(x)}" for x in mal] + [f"  mieux : {_ecart(x)}" for x in bien] + [f"  À garder en tête : {x}." for x in dit["reserves"]]
        lignes.append(f"  Le détail : {reglages.NOM} lab comparer {a['id']} {b['id']}")
    comparables = [x["comparaison"] for x in dits if x["comparaison"]["comparable"]]
    pire = any(x["verdict"] == comparer.MOINS_BIEN for c in comparables for x in c["lignes"])
    verdict = MOINS_BIEN if pire else RIEN if comparables and len(comparables) == len(dits) else INCOMPARABLE
    reserves = []
    if avant["vue"] != apres["vue"]:
        reserves.append(f"{reglages.BRANCHE} sort du serveur de développement, la tâche de son aperçu : s'ils ne construisent pas l'app pareil, une part de l'écart vient de là")
    if not depot.est_ancetre(avant["commit"], apres["commit"]):
        reserves.append(f"{reglages.BRANCHE} a avancé depuis le départ de la tâche : l'écart compte aussi ce qu'elle n'a pas encore")
    if avant["modifie"]:
        reserves.append(f"l'arbre de {reglages.BRANCHE} avait des changements non commités")
    lignes += [*_manques(avant, f" sur {reglages.BRANCHE}"), *_manques(apres, " sur la tâche"), *(f"Laissé de côté : {nom} ({raison})." for nom, raison in laisses), *(f"À garder en tête : {x}." for x in reserves)]
    lignes.append({MOINS_BIEN: f"Verdict : au moins une mesure est moins bien que sur {reglages.BRANCHE}.", RIEN: f"Verdict : rien de moins bien que sur {reglages.BRANCHE}.",
                   INCOMPARABLE: "Verdict : aucun, tout ne se compare pas."}[verdict])  # fmt: skip
    cote = lambda f: {"commit": f["commit"], "vue": f["vue"], "modifie": f["modifie"], "manques": f["manques"]}  # noqa: E731
    return {"etat": "finie", "verdict": verdict, "appareil": apres["nom"], "avant": cote(avant), "apres": cote(apres), "scenarios": dits, "reserves": reserves,
            "laisses": [{"scenario": n, "raison": r} for n, r in laisses]}, lignes, verdict  # fmt: skip

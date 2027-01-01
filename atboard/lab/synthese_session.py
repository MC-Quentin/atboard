"""Ce qu'une session apprend (docs/lab.md, « Lire une session ») : le verdict, ses problèmes regroupés, ses postes de dépense, ses gestes réunis.

La page, le terminal et `--json` montrent la même chose : tout se calcule ici. Rien n'y est certain de ce qui n'est pas mesuré : une nature est
« probable », et chaque phrase dit sur quoi elle s'appuie.

Une baisse régulière et un à-coup isolé ne se ressemblent pas. La première fait attendre chaque image un peu : souvent la carte graphique, ou un
appareil qui se bride. Le second en fait attendre une seule, longtemps : souvent un calcul sur le fil principal. Quand la sonde a vu si ce fil était
pris ou libre (lab/fil.js), c'est lui qui tranche ; sinon la forme seule, et la phrase le dit."""

from atboard.lab import classer, metriques, profils, recevoir_profil, sessions
from atboard.lab.noms import PETITS
from atboard.lab.recevoir_session import TRANCHE

ECRAN = 1000 / 60  # ms : ce que prend une image quand tout va bien
SOUTENUE = 45  # images par seconde, la pire mise à part : en dessous, c'est lent sans interruption
BREVE, TROU = 1500, 1500  # ms : plus court, ce n'est pas une baisse ; un répit plus court ne la coupe pas
COURTE = 300  # ms : une tranche plus courte ne dit rien d'une cadence
LONGUE = 50  # ms : un à-coup
PERDU = 100  # ms : en dessous, ce n'est pas un problème
COMBIEN = 5
PRIS, LIBRE = 0.6, 0.5  # de ce temps : au-delà, le fil principal explique ; ou il est hors de cause
NOMMEE = 0.25  # de ce temps : un poste plus petit n'est pas la cause
CARTE = 0.5
OUVERTURE, BAISSE, A_COUPS, REPONSES = "ouverture", "baisse", "a_coups", "reponses"
FIL, HORS_FIL, FORME_FIL, FORME_DESSIN, PARTAGEE = "fil", "hors_fil", "forme_fil", "forme_dessin", "partagee"
DOIGTS = {"glisser": "Glisser", "pincer": "Pincer", "toucher": "Toucher", "defiler": "Faire défiler"}
VOISINS = 2000  # ms entre deux temps d'un même geste

NATURES = {  # {nature: (en un mot, ce qui manque pour savoir, comment l'obtenir)}
    FIL: ("le fil principal", "le nom de ce qui l'occupait",
          "nomme ce qui tourne à ce moment-là : `atboardLab.suivre('mon calcul', …)` (docs/modules.md). Sans toucher au code : le même geste dans Chrome, l'app répondant avec l'en-tête `Document-Policy: js-profiling`"),
    HORS_FIL: ("hors du fil principal : le dessin, ou l'appareil", "ce que coûte le dessin",
               "refais ce geste avec moins à l'écran : si la cadence remonte, c'est le dessin. Pour un chiffre, chronomètre la carte graphique et envoie la piste `gpu` (docs/modules.md)"),
    FORME_FIL: ("le fil principal, d'après la seule forme du retard", "si le fil principal était pris", "refais une session avec cette version du Lab : elle le mesure, sur iPhone aussi"),
    FORME_DESSIN: ("le dessin, d'après la seule forme du retard", "si le fil principal était libre", "refais une session avec cette version du Lab : elle le mesure, sur iPhone aussi"),
    PARTAGEE: ("aucune ne domine", "une cause qui domine", "nomme ce qui tourne à ce moment-là (`atboardLab.suivre`) et chronomètre le dessin (piste `gpu`, docs/modules.md)"),
}  # fmt: skip


def _ms(x):
    return classer.dire(1000 * x, profils.TEMPS)


def _secondes(ms):
    return metriques.dire(ms / 1000, "s", 0 if ms >= 9_500 else 1)


def _pour_cent(x):
    return f"{round(100 * x)}\u00a0%"


# ── Seconde par seconde ────────────────────────────────────────────────────────────────────────


def tranches(s):
    """[{debut, fin, images, pire, retard, occupe, libre, m}] : une seconde chacune ; un moment entier pour une sonde d'avant, qui n'en disait pas plus."""
    dites = []
    for m in s["moments"]:
        f = m["fluidite"]
        if m.get("trame"):
            for k, (images, pire, retard, occupe, libre) in enumerate(m["trame"]):
                debut = m["debut"] + k * TRANCHE
                if (fin := min(m["fin"], debut + TRANCHE)) > debut:
                    dites.append({"debut": debut, "fin": fin, "images": images, "pire": pire, "retard": retard, "occupe": occupe, "libre": libre, "m": m})
        elif f and m["fin"] > m["debut"]:
            dites.append({"debut": m["debut"], "fin": m["fin"], "images": round(f["cadence"] * (m["fin"] - m["debut"]) / 1000), "pire": f["pire"], "retard": f["retard"], "occupe": None, "libre": None, "m": m})
    return dites


def _lente(x):
    """Lente de bout en bout, et pas à cause d'une seule image ?"""
    duree = x["fin"] - x["debut"]
    if duree < COURTE or x["images"] < 2:
        return False
    reste = duree - max(0, x["pire"] - ECRAN)
    return reste >= COURTE and 1000 * (x["images"] - 1) / reste < SOUTENUE and x["retard"] > x["pire"] - ECRAN + PERDU * duree / TRANCHE


def _baisses(dites):
    """Les suites de tranches lentes, chacune un seul problème."""
    suites, ici = [], []
    for x in dites:
        if _lente(x):
            if ici and x["debut"] - ici[-1]["fin"] > TROU:
                suites.append(ici)
                ici = []
            ici.append(x)
    suites.append(ici)
    entieres = []
    for suite in suites:
        if suite and sum(x["fin"] - x["debut"] for x in suite) >= BREVE:
            entieres.append([x for x in dites if suite[0]["debut"] <= x["debut"] < suite[-1]["fin"]])
    return entieres


# ── Un problème ────────────────────────────────────────────────────────────────────────────────


def _moments(dites):
    return list({x["m"]["n"]: x["m"] for x in dites}.values())


def _cause(moments, temps, images=False):
    """{nom, famille, part, carte} de ce qui est nommé et qui pèse assez dans ce `temps` (ms), ou None. `images` : d'après l'image la plus longue seulement."""
    sommes = {}
    for m in moments:
        postes = [(nom, famille, ms) for nom, famille, _, ms in (m["causes"] or {"postes": []})["postes"]] if images else [(nom, famille, ms) for nom, famille, ms, _ in m["postes"]]
        for nom, famille, ms in postes:
            if nom not in recevoir_profil.MUETS and nom != PETITS:
                sommes[nom, famille] = sommes.get((nom, famille), 0) + ms
    carte = 0 if images else sum(m["carte"] or 0 for m in moments)
    (nom, famille), ms = max(sommes.items(), key=lambda x: x[1], default=(("", ""), 0))
    if carte > ms and temps and carte / temps >= CARTE:
        return {"nom": "la carte graphique, d'après l'app", "famille": "", "part": round(min(1, carte / temps), 2), "carte": True}
    return {"nom": nom, "famille": famille, "part": round(min(1, ms / temps), 2), "carte": False} if nom and temps and ms / temps >= NOMMEE else None


def _nature(sorte, occupe, libre):
    """La nature probable, et sur quoi elle s'appuie. `occupe`, `libre` : des parts du temps, ou None."""
    quand = {A_COUPS: "pendant ces images", REPONSES: "pendant ces gestes"}.get(sorte, "pendant ce temps")
    if occupe is not None and occupe >= PRIS:
        return FIL, f"Le fil principal était pris {_pour_cent(occupe)} du temps {quand} : du calcul, ou un dessin qui le faisait attendre."
    if libre is not None and libre >= LIBRE:
        return HORS_FIL, f"Le fil principal était libre {_pour_cent(libre)} du temps {quand} : sans doute pas un calcul de l'app, plutôt la carte graphique, ou un appareil qui se bride (chaleur, économie d'énergie)."
    if occupe is not None:
        return PARTAGEE, f"Le fil principal était pris {_pour_cent(occupe)} du temps {quand} et libre {_pour_cent(libre)} : ni l'un ni l'autre ne suffit à l'expliquer."
    if sorte == BAISSE:
        return FORME_DESSIN, "Une baisse régulière, sans image très longue : souvent la carte graphique, ou un appareil qui se bride."
    return FORME_FIL, "Des images isolées très longues : souvent un calcul, ou un chargement, sur le fil principal."


def _pendant(moments):
    """Ce qui se faisait : les deux gestes qui reviennent le plus."""
    combien = {}
    for m in moments:
        if m["genre"] not in ("calme", "debut", "etape"):
            dit = _geste(m)
            combien[dit] = combien.get(dit, 0) + m["fin"] - m["debut"]
    return ", ".join(sorted(combien, key=combien.get, reverse=True)[:2])


def _probleme(sorte, titre, dites, perdu, occupe, libre, cause, indice=""):
    nature, appui = _nature(sorte, occupe, libre)
    if cause and cause["carte"]:
        nature, appui = HORS_FIL, f"L'app dit que la carte graphique travaillait {_pour_cent(cause['part'])} de ce temps."
    mot, manque, comment = NATURES[nature]
    moments = _moments(dites)
    debut, fin = dites[0]["debut"], dites[-1]["fin"]
    return {
        "sorte": sorte, "titre": titre, "debut": debut, "fin": fin, "quand": sessions.heure(debut) + (f" à {sessions.heure(fin)}" if sessions.heure(fin) != sessions.heure(debut) else ""), "pendant": _pendant(moments),
        "perdu": round(perdu), "perdu_dit": _secondes(perdu) if perdu >= 1000 else _ms(round(perdu)), "nature": nature, "nature_dit": mot, "appui": appui, "indice": indice,
        "cause": cause, "cause_dit": f"{cause['nom']}{f' ({f})' if (f := cause['famille']) else ''}, {_pour_cent(cause['part'])} de ce temps" if cause else "",
        "manque": "" if cause else manque, "comment": "" if cause else comment, "moments": [m["n"] for m in moments], "pire": max(moments, key=sessions.cout)["n"],
    }  # fmt: skip


def _parts(dites):
    """(part du temps où le fil était pris, où il était libre), ou (None, None)."""
    sues = [x for x in dites if x["occupe"] is not None]
    duree = sum(x["fin"] - x["debut"] for x in sues)
    return (min(1, sum(x["occupe"] for x in sues) / duree), min(1, sum(x["libre"] for x in sues) / duree)) if duree else (None, None)


def _cadence(dites):
    return 1000 * sum(x["images"] for x in dites) / max(1, sum(x["fin"] - x["debut"] for x in dites))


def _une_periode(sorte, dites, toutes):
    duree, cadence = dites[-1]["fin"] - dites[0]["debut"], _cadence(dites)
    titre = f"{_secondes(duree)} {'à l’ouverture, ' if sorte == OUVERTURE else 'de suite '}à {cadence:.0f} images par seconde".replace("’", "'")
    indice = ""
    suivante = next((x for x in toutes if x["debut"] >= dites[-1]["fin"] and x["fin"] - x["debut"] >= COURTE), None)
    if sorte == BAISSE and suivante and suivante["debut"] - dites[-1]["fin"] < 500 and _cadence([suivante]) >= 50:
        indice = f"La cadence est revenue d'un coup{f' après « {g} »' if (g := _pendant([suivante['m']])) else ''} : cela désigne plutôt ce qui était à l'écran qu'un appareil qui chauffe."
    moments = _moments(dites)
    occupe, libre = _parts(dites)
    return _probleme(sorte, titre, dites, sum(x["retard"] for x in dites), occupe, libre, _cause(moments, sum(m["fin"] - m["debut"] for m in moments)) or (_cause(moments, sum((m["fluidite"] or {}).get("pire", 0) for m in moments), images=True) if sorte == OUVERTURE else None), indice)


def _des_a_coups(dites):
    """Les à-coups isolés : ceux d'une même cause font un problème ; ceux que rien ne nomme, un seul."""
    par = {}
    for x in dites:
        if x["pire"] > LONGUE:
            m = x["m"]
            sien = m["fluidite"] and x["pire"] >= m["fluidite"]["pire"] - 1  # les causes d'un moment sont celles de sa pire image
            cause = _cause([m], m["fluidite"]["pire"], images=True) if sien else None
            par.setdefault((cause or {}).get("nom", ""), []).append((x, cause, m.get("pire_fil") if sien else None))
    for siens in par.values():
        vus, fils = [x for x, _, _ in siens], [(f, x["pire"]) for x, _, f in siens if f]
        temps = sum(pire for _, pire in fils)
        parts = [min(1, sum(f[k] for f, _ in fils) / temps) for k in (0, 1)] if temps else [None, None]
        pire, n = max(x["pire"] for x in vus), len(vus)
        causes = [c for _, c, _ in siens if c]
        cause = {**causes[0], "part": round(sum(c["part"] for c in causes) / len(causes), 2)} if causes else None
        yield _probleme(A_COUPS, f"{n} à-coups isolés, jusqu'à {_ms(pire)}" if n > 1 else f"Un à-coup de {_ms(pire)}", vus, sum(x["retard"] for x in vus), *parts, cause)


def problemes(s):
    """Tout ce qui a fait attendre, le plus coûteux en tête. Un temps n'est que dans un problème."""
    dites, trouves, prises = tranches(s), [], set()
    prendre = lambda l: prises.update(id(x) for x in l)  # noqa: E731
    for genre in ("debut", "arrivee"):
        siennes = [x for x in dites if x["m"]["genre"] == genre and (_lente(x) or x["pire"] > LONGUE)]
        for n in dict.fromkeys(x["m"]["n"] for x in siennes):
            ici = [x for x in siennes if x["m"]["n"] == n]
            if sum(x["retard"] for x in ici) >= PERDU:
                trouves.append(_une_periode(OUVERTURE, [x for x in dites if ici[0]["debut"] <= x["debut"] < ici[-1]["fin"]], dites))
                prendre(ici)
    for suite in _baisses([x for x in dites if id(x) not in prises]):
        trouves.append(_une_periode(BAISSE, suite, dites))
        prendre(suite)
    trouves += _des_a_coups([x for x in dites if id(x) not in prises])
    deja = {n for p in trouves for n in p["moments"]}
    if lentes := [m for m in s["moments"] if (m["reponse"] or 0) > sessions.VIVE and m["n"] not in deja]:
        vus = [{"debut": m["debut"], "fin": m["fin"], "m": m} for m in lentes]
        pire = _ms(max(m["reponse"] for m in lentes))
        fils = [m["fil"] for m in lentes if m.get("fil")]
        temps = sum(m["reponse"] for m in lentes)
        trouves.append(_probleme(REPONSES, f"{len(lentes)} réponses lentes, jusqu'à {pire}" if len(lentes) > 1 else f"Une réponse en {pire}", vus, sum(m["reponse"] - sessions.VIVE for m in lentes),
                                 min(1, sum(f["occupe"] for f in fils) / temps) if fils else None, 0 if fils else None, _cause(lentes, temps)))  # fmt: skip
    return sorted((p for p in trouves if p["perdu"] >= PERDU), key=lambda p: -p["perdu"])


# ── Toute la session ───────────────────────────────────────────────────────────────────────────


def expliquee(fil, duree):
    """La part EXPLIQUÉE d'un temps : ce qui porte un nom, sur tout ce qui n'est pas du temps libre. L'inconnu n'est pas expliqué. None : il n'y avait
    rien à expliquer, ou la sonde ne le dit pas."""
    a_dire = duree - fil["libre"] - fil["sonde"] if fil else 0
    return min(1, max(fil["nomme"], fil.get("piles") or 0) / a_dire) if a_dire >= LONGUE else None


def _fil(moments):
    """Le fil principal sur ces moments, en ms, et en mots ; None pour une sonde d'avant."""
    sus = [m for m in moments if m.get("fil")]
    duree = sum(m["fin"] - m["debut"] for m in sus)
    if not duree:
        return None
    dit = {cle: sum(m["fil"].get(cle) or 0 for m in sus) for cle in ("occupe", "libre", "inconnu", "nomme", "sonde", "piles")}
    part = expliquee(dit, duree)
    return {**dit, "duree": duree, "expliquee": None if part is None else round(part, 3), "expliquee_dit": "" if part is None else _pour_cent(part),
            "parts": [[titre, round(dit[cle] / duree, 4), _pour_cent(dit[cle] / duree)] for cle, titre in (("occupe", "Occupé"), ("libre", "Libre, estimé"), ("inconnu", "Inconnu"))]}  # fmt: skip


def depenses(s):
    """{fil, pistes: [{titre, total, postes}]} : ce qui a pris du temps sur toute la session. Une piste est un fil : rien ne s'additionne de l'une à l'autre."""
    try:
        entier = sessions.arbre(s)
    except RuntimeError:
        entier = {"pistes": []}
    pistes = []
    for p in entier["pistes"]:
        if p["unite"] == profils.TEMPS and (postes := [x for x in classer.postes(entier, p) if x["nom"] not in recevoir_profil.MUETS][:COMBIEN]):
            pistes.append({"id": p["id"], "titre": p["titre"], "declare": p["declare"], "postes": [{"nom": x["nom"], "famille": x["famille"], "ms": round(x["propre"] / 1000, 1), "dit": classer.dire(x["propre"], profils.TEMPS), "part": classer.part(x["part"])} for x in postes]})
    return {"fil": _fil(s["moments"]), "pistes": pistes}


def _geste(m):
    return sessions.nommer({**m, "fois": 1, "suite": False, "dit": "", "vers": ""})


def _cible(m):
    return ("" if m["sorte"] in sessions.SANS_NOM else m["sorte"]), m["id"], m["nom"], m["page"], m["etape"]


def gestes(s):
    """Les moments réunis : les temps d'un même geste sur la même chose n'en font qu'un, repos compris s'il est bref. [{dit, debut, fin, moments, …}]"""
    faits = []
    for m in s["moments"]:
        d = faits[-1] if faits else None
        calme = m["genre"] == "calme" and m["fin"] - m["debut"] < VOISINS
        if d and d["doigts"] and m["debut"] - d["fin"] < VOISINS and (calme or m["genre"] in DOIGTS and _cible(m) == d["cible"] and not m["dit"]):
            d["liste"].append(m)
        else:
            faits.append({"liste": [m], "doigts": m["genre"] in DOIGTS and not m["dit"], "cible": _cible(m)})
        faits[-1]["fin"] = m["fin"]
        faits[-1]["doigts"] = faits[-1]["doigts"] and not m["vers"]
    return [_reuni(d["liste"]) for d in faits]


def _reuni(l):
    vrais = [m for m in l if m["genre"] != "calme"] or l
    genres = [DOIGTS[g] for g in DOIGTS if any(m["genre"] == g for m in vrais)]
    dit = sessions.nommer(vrais[0])
    if len(vrais) > 1:
        seul = sessions.nommer({**vrais[0], "genre": "glisser", "fois": 1, "suite": False, "dit": "", "vers": ""}).removeprefix("Glisser sur").removeprefix("Glisser").strip()
        vers = next((m["vers"] for m in reversed(vrais) if m["vers"]), "")
        dit = ", ".join([genres[0], *(g.lower() for g in genres[1:])]) + (f" : {seul}" if seul else "") + f" ({len(vrais)} fois)" + (f" → {vers}" if vers else "")
    images = [m["fluidite"] for m in l if m["fluidite"]]
    return {"dit": dit, "debut": l[0]["debut"], "fin": l[-1]["fin"], "heure": sessions.heure(l[0]["debut"]), "ou": sessions.ou(l[0]), "moments": [m["n"] for m in l], "calme": all(m["genre"] == "calme" for m in l),
            "cout": round(sum(map(sessions.cout, l))), "pire": max((f["pire"] for f in images), default=None), "erreurs": sum(m["erreurs"] for m in l)}  # fmt: skip


def _verdict(s, trouves, fil):
    """Deux phrases : combien ça a fait attendre ; le plus gros, et si on sait pourquoi."""
    dites = tranches(s)
    duree = sum(x["fin"] - x["debut"] for x in dites)
    if not duree:
        return "L'app n'est pas restée à l'écran : rien à dire de sa fluidité. Refais une session en la gardant ouverte."
    lent = min(duree, sum(x["fin"] - x["debut"] for p in trouves if p["sorte"] in (OUVERTURE, BAISSE) for x in dites if p["debut"] <= x["debut"] < p["fin"]) + sum(p["perdu"] for p in trouves if p["sorte"] == A_COUPS))
    if not trouves:
        return f"Fluide d'un bout à l'autre de ces {_secondes(duree)}. Rien n'a fait attendre l'écran."
    n, p = len(trouves), trouves[0]
    debut = f"Fluide {_pour_cent(1 - lent / duree)} du temps : {_secondes(sum(x['perdu'] for x in trouves))} d'attente, en {n} problème{'s' if n > 1 else ''}."
    gros = f"Le plus gros : {p['titre'][0].lower() + p['titre'][1:]}" if n > 1 else f"C'est {p['titre'][0].lower() + p['titre'][1:]}"
    if p["cause"]:
        return f"{debut} {gros}, à cause de {p['cause_dit']}."
    rien = " ; l'app ne nomme encore rien" if not fil or not (fil["nomme"] or fil["piles"]) else ""
    return f"{debut} {gros}, cause probable : {p['nature_dit']}{rien}."


def faire(s):
    trouves, sorties = problemes(s), depenses(s)
    return {"verdict": _verdict(s, trouves, sorties["fil"]), "problemes": trouves[:COMBIEN], "autres": max(0, len(trouves) - COMBIEN), "depenses": sorties}


def montree(s):
    """Tout ce que la page et le terminal montrent d'une session : sa synthèse, ses gestes réunis, puis chaque moment."""
    vue = sessions.montree(s)
    for vu, m in zip(vue["moments"], s["moments"], strict=True):
        vu["fil"] = _fil([m])
    return {**vue, "synthese": faire(s), "gestes": gestes(s)}

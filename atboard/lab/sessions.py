"""Les sessions en direct : le propriétaire se sert de l'app, et ce que chaque geste coûte s'enregistre (docs/lab.md, « Se servir de l'app »).

Trois fichiers chacune, à part des relevés et des profils : `<id>.json`, ce qu'elle est, le seul qui se réécrit pendant l'enregistrement ;
`<id>.moments.jsonl`, une ligne par moment ; `<id>.arbres.jsonl`, l'arbre de ceux où quelque chose est nommé. Les deux derniers ne font que grandir.
Le premier format (v1) avait ses moments dans `<id>.json` : il se lit toujours.

Une session dit ce qu'un usage a coûté, moment par moment ; lab/synthese_session.py en dit les problèmes. Elle ne se compare pas à une autre : deux
usages libres ne sont jamais les mêmes. Pour cela, les passages courts et répétés (`mesurer`, `suite`)."""

import contextlib
import json
import os
import re

from atboard.lab import classer, menage, metriques, profils, recevoir_profil, recevoir_session, releves
from atboard.lab.arbre import Arbre
from atboard.lab.noms import OCCUPE, REPOS, SONDE, Nom
from atboard.socle import commun

VERSION, D_AVANT = 2, 1
SCENARIO, TITRE = "session", "En me servant de l'app"
PROTOCOLE = {"chauffe": 0, "duree": 0, "passages": 1}  # sans durée prévue
GARDEES = 20
MOMENTS_MAX, OCTETS_MAX = 1500, 12 << 20  # par session
MORCEAUX = 40  # les derniers reçus : un envoi répété ne compte qu'une fois
CONSIGNES_MAX, CONSIGNE = 12, 140
POSTES = 3  # ce qu'un moment nomme de lui-même ; le reste est dans son arbre
LENTE, VIVE = 35, 200  # images par seconde jamais dépassées : l'appareil se bride peut-être ; ms : au-delà, une réponse se sent (repère de l'INP)
TITRES = {"debut": "Début", "arrivee": "La page se charge", "retour": "Retour dans l'app", "toucher": "Toucher", "glisser": "Glisser sur", "pincer": "Pincer", "defiler": "Faire défiler", "saisir": "Saisir dans",
          "clavier": "Clavier", "geste": "Dans l'app", "ecran": "Écran", "etape": "Étape suivante", "calme": "Sans geste"}  # fmt: skip
SANS_NOM = "div span section main article body html svg g path p li ul img presentation none group".split()  # une balise de mise en page ne dit pas ce qui a été touché
RESSOURCES = [(r, titre) for _, r, titre, _ in recevoir_profil.CE_QUI_MANQUE] + [(profils.PROCESSEUR, recevoir_profil.NOMME)]
SEULS = {"glisser": "Glisser", "saisir": "Saisir"}  # quand rien ne dit sur quoi
FINS = {"arret": "terminée dans l'app", "etapes": "étapes finies", "borne": "arrêtée à 30 minutes", "page": "terminée depuis Atboard", "ailleurs": "terminée depuis Atboard"}


def dossier():
    ici = releves.dossier() + "/sessions"
    os.makedirs(ici, exist_ok=True)
    return ici


def _chemin(ident, sorte=".json"):
    return f"{dossier()}/{ident}{sorte}"


def consignes(textes):
    """Les étapes à afficher dans l'app, une phrase chacune ; RuntimeError si ce n'en est pas."""
    faites = ["".join(c for c in " ".join(str(t).split()) if c.isprintable()) for t in textes]
    if len(faites) > CONSIGNES_MAX or any(not t or len(t) > CONSIGNE for t in faites):
        raise RuntimeError(f"{CONSIGNES_MAX} étapes au plus, d'une phrase chacune ({CONSIGNE} caractères au plus)")
    return faites


# ── Ranger ─────────────────────────────────────────────────────────────────────────────────────


def _plus_gros(arbre):
    """[[nom, famille, ms, part du temps]] : les postes qui prennent le plus dans ce moment, sur le fil principal. Ce que l'app nomme d'abord."""
    piste = next((p for ident in ("fil", "piles") for p in arbre["pistes"] if p["id"] == ident), None)
    return [[x["nom"], x["famille"], round(x["propre"] / 1000, 1), round(x["part"], 4)] for x in classer.postes(arbre, piste)[:POSTES]] if piste else []


def _carte(arbre):
    """Les ms de carte graphique que l'app a déclarées pendant ce moment ; None : elle n'en a rien dit."""
    siennes = [p for p in arbre["pistes"] if p["ressource"] == profils.CARTE]
    return round(sum(sum(c[1:]) for p in siennes for c in p["propre"]) / 1000, 1) if siennes else None


def _occupation(range_, dit, duree):
    """Ce que le fil principal a fait pendant ce moment, en ms (`recevoir_profil.occupation`), et ce que les piles du navigateur en nomment."""
    fil = next((p for p in dit["pistes"] if p.id == "fil"), None)
    vu = recevoir_profil.occupation(fil, 1000 * duree) if fil else None
    piles = next((p for p in range_["pistes"] if p["id"] == "piles"), None)
    return vu and {**vu, "piles": round(sum(sum(c[1:]) for c in piles["propre"]) / 1000) if piles else None}


def _parle(range_):
    return recevoir_profil.parle([(p["id"], [profils.nom_de(range_, x).nom for x in p["noms"][1:]]) for p in range_["pistes"]])


def _ecrire_a_la_suite(ident, sorte, lignes):
    if lignes:
        with open(os.open(_chemin(ident, sorte), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n" for x in lignes))


def ajouter(ident, envoi, *, cible, consignes, version, change, note, quand):
    """Ce qu'est la session, avec ce morceau de plus ; `combien` : ses moments. `ident` : None au premier. ValueError : il est illisible, rien n'a
    changé. `change` : la version servie n'est plus celle du départ."""
    dit = recevoir_session.refaire(envoi, len(consignes))
    s = _tete(ident) if ident else None
    s = s or {"v": VERSION, "id": releves.neuf(quand), "t": int(quand), "cible": cible.nom, "etiquette": releves.etiquette(note), "version": {"commit": None, "modifie": False, "vue": "", **version}, "conditions": dit["conditions"],
              "consignes": consignes, "etapes": [], "etape": 0, "duree": 0, "fin": None, "pleine": False, "perdus": 0, "change": False, "couts": [], "octets": 0, "morceaux": [], "combien": 0, "nomme": False, "absents": {}}  # fmt: skip
    if dit["morceau"] in s["morceaux"]:
        return s
    moments, arbres = [], []
    for m, arbre in sorted(dit["moments"], key=lambda x: x[0]["debut"]):
        if s["combien"] >= MOMENTS_MAX or s["octets"] > OCTETS_MAX:
            s["pleine"] = True
            break
        s["combien"] += 1
        m |= {"n": s["combien"], "postes": [], "carte": None, "pistes": [], "fil": None}
        if arbre:
            range_ = profils.construire(cible.nom, SCENARIO, PROTOCOLE, genre=cible.genre, quand=quand, version=version, note=note, **arbre)
            s["absents"] |= {x["titre"]: x["raison"] for x in range_["absents"]}
            m["fil"] = _occupation(range_, arbre, m["fin"] - m["debut"])
            if _parle(range_):  # sinon il n'explique rien : ses chiffres sont dans le moment
                m |= {"postes": _plus_gros(range_), "carte": _carte(range_), "pistes": [p["titre"] for p in range_["pistes"]]}
                s["nomme"] = s["nomme"] or any(nom not in recevoir_profil.MUETS for nom, *_ in m["postes"])
                arbres.append({"n": m["n"], **{k: range_[k] for k in ("noms", "pistes", "avertissements")}})
                s["octets"] += len(str(arbres[-1]))
        moments.append(m)
    s["etapes"] = max(s["etapes"], dit["etapes"], key=len)
    s["couts"] = [*s["couts"], dit["cout"]][-500:] if dit["cout"] is not None else s["couts"]
    s.update(etape=len(s["etapes"]), duree=max([s["duree"], *(m["fin"] for m in moments)]), fin=dit["raison"] or s["fin"], perdus=max(s["perdus"], dit["perdus"]), change=s["change"] or change,
             morceaux=[*s["morceaux"], dit["morceau"]][-MORCEAUX:])  # fmt: skip
    if not s["combien"]:  # un avancement seul : rien à garder encore
        return s
    _ecrire_a_la_suite(s["id"], ".arbres.jsonl", arbres)
    _ecrire_a_la_suite(s["id"], ".moments.jsonl", moments)
    commun.ecrire_json(_chemin(s["id"]), s, indent=None, mode=0o600)
    if not ident:
        for ancien in identifiants()[GARDEES:]:
            effacer(ancien)
    if not ident or s["fin"]:
        menage.tenir(s["id"])
    return s


def effacer(ident):
    if releves.ID_RE.match(ident):
        for sorte in (".json", ".moments.jsonl", ".arbres.jsonl"):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(_chemin(ident, sorte))


# ── Relire ─────────────────────────────────────────────────────────────────────────────────────


def identifiants():
    return sorted((nom[:-5] for nom in os.listdir(dossier()) if nom.endswith(".json") and releves.ID_RE.match(nom[:-5])), reverse=True)


def _tete(ident):
    """Ce qu'est cette session, sans ses moments ; None : inconnue, ou d'un format que ce code ne connaît pas."""
    dit = commun.lire_json(_chemin(ident)) if releves.ID_RE.match(ident or "") else {}
    if dit.get("v") == D_AVANT:
        return {**dit, "combien": len(dit["moments"])}
    return dit if dit.get("v") == VERSION else None


def _jsonl(ident, sorte, n=0):
    """Les lignes de ce fichier, ou celle de ce moment seul. Une session s'écrit pendant qu'elle se lit : sa dernière ligne peut être coupée."""
    with contextlib.suppress(FileNotFoundError), open(_chemin(ident, sorte), encoding="utf-8") as f:
        for ligne in f:
            if not n or ligne.startswith(f'{{"n":{n},'):
                with contextlib.suppress(ValueError):
                    yield json.loads(ligne)


def lire(ident):
    s = _tete(ident)
    if s and s["v"] == VERSION:
        dits = {m["n"]: m for m in _jsonl(ident, ".moments.jsonl") if m["n"] <= s["combien"]}  # le dernier écrit : un morceau coupé en route est revenu
        s["moments"] = [dits[n] for n in sorted(dits)]
    return s


def trouver(dit):
    """La session que nomme ce mot : son identifiant (ou son début), ou « dernier ». RuntimeError sinon."""
    idents = identifiants()
    idents = idents[:1] if dit == releves.DERNIER else [x for x in idents if dit and x.startswith(dit)]
    if len(idents) != 1 or not (s := lire(idents[0])):
        raise RuntimeError("aucune session pour l'instant" if dit == releves.DERNIER else f"session {'ambiguë' if len(idents) > 1 else 'inconnue'} : {str(dit)[:40]!r}")
    return s


def resume(s):
    return {**{k: s[k] for k in ("id", "t", "cible", "etiquette", "version", "duree", "fin", "etape")}, "nom": s["conditions"]["nom"], "moments": s["combien"], "etapes": len(s["consignes"])}


def liste(cible=""):
    return [resume(s) for x in identifiants() if (s := _tete(x)) and (not cible or s["cible"] == cible)]


def prevoir(agent, cible):
    """Avant d'enregistrer : ce que ce navigateur et cette app permettront d'expliquer, en une ligne. `agent` : ce que le navigateur dit être."""
    chrome = re.search(r"Chrom(e|ium)/", agent or "") and not re.search(r"iPhone|iPad", agent)
    dit = "Ici, tu sauras quand l'app ralentit, et si son fil principal était pris ou libre" + (" ; la mémoire aussi. " if chrome else ". ")
    d_avant = next((s for x in identifiants() if (s := _tete(x)) and s["cible"] == cible), None)
    if not d_avant or "nomme" not in d_avant:
        return dit + "Si l'app nomme ses calculs, la cause aura un nom."
    return dit + ("L'app nomme ses calculs : la cause aura un nom." if d_avant["nomme"] else "L'app ne nomme encore rien : la cause restera probable, sans nom.")


def _arbres(s, n=0):
    """(moment, son arbre) de ceux où quelque chose est nommé."""
    if s["v"] == VERSION:
        yield from ((x["n"], x) for x in _jsonl(s["id"], ".arbres.jsonl", n) if x["n"] <= s["combien"])
        return
    for k, x in enumerate(_jsonl(s["id"], ".arbres.jsonl"), 1):
        if x and n in (0, k) and _parle(x):
            yield k, x


def moment(s, n):
    """Ce moment de la session, ou RuntimeError."""
    if not 1 <= n <= len(s["moments"]):
        raise RuntimeError(f"moment inconnu : {n}. Cette session en a {len(s['moments'])}")
    return s["moments"][n - 1]


def arbre(s, n=0):
    """Où part le temps pendant ce moment, au format d'un profil ; 0 : la session entière. RuntimeError s'il n'y a rien à montrer."""
    vu = next((_profil(s, p) for _, p in _arbres(s, n)), None) if n else _entier(s)
    if not vu:
        raise RuntimeError("aucune cause connue ici : l'app n'a rien nommé, et ce navigateur ne donne pas les piles (docs/modules.md, « Nommer ce qui prend du temps »)")
    quoi = nommer(moment(s, n)) if n else "Toute la session"
    return {**vu, "id": f"{s['id']}:{n}", "t": s["t"], "etiquette": quoi, "conditions": s["conditions"], "version": s["version"], "session": s["id"], "moment": n}


def _profil(s, p):
    """L'arbre d'un moment, tel qu'il se garde, redevenu un profil entier."""
    vus = {x["titre"] for x in p["pistes"]}
    absents = [{"ressource": r, "titre": titre, "raison": s["absents"][titre]} for r, titre in RESSOURCES if titre in s["absents"] and titre not in vus and not any(v.startswith(titre.rstrip("s") + " ") for v in vus)]
    return {"v": profils.VERSION, "origine": "mesure", "genre": metriques.PAGE, "cible": s["cible"], "scenario": SCENARIO, "empreinte": "", "protocole": PROTOCOLE, "cout": None, "absents": absents, **p}


def _entier(s):
    """Tous les moments réunis, piste par piste. La mémoire ne s'additionne pas d'un moment à l'autre : c'est la dernière connue."""
    pistes, absents, avertissements, dits_par = {}, {}, {}, set()
    for n, p in _arbres(s):
        p = _profil(s, p)
        if any(x["id"] == "fil" for x in p["pistes"]):
            dits_par.add(n)
        absents |= {x["titre"]: (x["ressource"], x["titre"], x["raison"]) for x in p["absents"]}
        avertissements |= dict.fromkeys(p["avertissements"])
        for x in p["pistes"]:
            if x["unite"] == profils.OCTETS or x["id"] not in pistes:
                pistes[x["id"]] = [x, Arbre(), 0, 0]
            dit, vers = pistes[x["id"]], [0]
            for k, parent in enumerate(x["parents"]):
                if k:
                    vers.append(dit[1].enfant(vers[parent], profils.nom_de(p, x["noms"][k])))
                dit[1].propre[vers[k]] += sum(c[k] for c in x["propre"])
                dit[1].appels[vers[k]] += x["appels"][k] if x["appels"] else 0
            dit[2] += sum(x["durees"])
            dit[3] += sum(x["images"] or ())
    if not pistes:
        return None
    if "fil" in pistes:  # ce que disent du fil les moments qui n'ont pas d'arbre
        _, a, duree, _ = pistes["fil"]
        for m in s["moments"]:
            if (fil := m.get("fil")) and m["n"] not in dits_par:
                for nom, v in ((OCCUPE, fil["occupe"] - fil["sonde"]), (REPOS, fil["libre"]), (SONDE, fil["sonde"])):
                    a.propre[a.enfant(0, Nom(nom))] += 1000 * v
                a.propre[0] += 1000 * fil["inconnu"]
                duree += 1000 * (m["fin"] - m["debut"])
        pistes["fil"][2] = duree
    ecoule, images = 1000 * sum(m["fin"] - m["debut"] for m in s["moments"]), sum(m["demandees"] or 0 for m in s["moments"])
    faites = []
    for x, a, duree, _ in pistes.values():
        temps = x["unite"] == profils.TEMPS
        if temps and duree < ecoule:  # les moments où cette piste n'a rien dit
            a.propre[0] += ecoule - duree
        faites.append(profils.Piste(x["id"], x["titre"], x["ressource"], x["source"], [(a, max(duree, ecoule) if temps else 0, images if temps else None)], x["unite"], x["declare"], x["pas"], x["cumule"]))
    vus = {p.titre for p in faites}
    # Un avertissement compté moment par moment n'a pas de somme ici ; le moment le dit.
    return profils.construire(s["cible"], SCENARIO, PROTOCOLE, pistes=faites, absents=[x for titre, x in absents.items() if titre not in vus], conditions=s["conditions"], quand=s["t"], version=s["version"],
                              avertissements=[x for x in avertissements if not x[:1].isdigit()], genre=metriques.PAGE)  # fmt: skip


# ── Dire ───────────────────────────────────────────────────────────────────────────────────────


def nommer(m):
    """Ce qui a été fait, en une ligne : « Toucher button #jouer → /partie »."""
    sorte = "" if m["sorte"] in SANS_NOM else m["sorte"]
    sur = f"« {m['nom']} »" if m["nom"] else " ".join(x for x in (sorte, f"#{m['id']}" if m["id"] else "") if x)
    titre = TITRES[m["genre"]] if sur or m["genre"] not in SEULS else SEULS[m["genre"]]
    if m["genre"] == "ecran":
        sur = f"« {m['lieu']} »" if m["lieu"] else m["page"]
    elif m["genre"] == "arrivee":
        sur = m["page"]
    dit = f"{titre} {sur}".strip() + (f" ×{m['fois']}" if m["fois"] > 1 else "") + (f" : {m['dit']}" if m["dit"] else "")
    return dit + (f" → {m['vers']}" if m["vers"] else "") + (" (suite)" if m["suite"] else "")


def ou(m):
    return f"{m['page']} « {m['lieu']} »" if m["lieu"] else m["page"]


def cout(m):
    """Ce que ce moment a fait attendre, en ms : le retard de ses images, et ce que la réponse à un geste a pris de trop."""
    return (m["fluidite"] or {}).get("retard", 0) + max(0, (m["reponse"] or 0) - VIVE)


def couteux(s, combien=5):
    """Les moments qui ont le plus fait attendre, le pire en tête. Un moment fluide n'en est pas un, même s'il est le moins fluide de tous."""
    return sorted((m for m in s["moments"] if cout(m) >= 50), key=lambda m: -cout(m))[:combien]


def pourquoi(m):
    """Les causes de l'image la plus longue, nommées ; ou pourquoi rien ne les nomme."""
    f, c = m["fluidite"], m["causes"]
    if not f or f["pire"] <= 50:
        return ""
    if not c:
        return "cause absente : l'app ne nomme rien ici, et ce navigateur ne dit pas ce qui l'a occupé"
    ms = lambda x: metriques.dire(x, "ms", 0 if x >= 10 else 1)  # noqa: E731
    dit = ", ".join(f"{nom} {ms(v)}" for nom, _, _, v in c["postes"])
    source = {"noms": "", "piles": " (d'après les piles)", "scripts": " (d'après le navigateur)"}[c["source"]]
    return dit + source + (f", et {ms(f['pire'] - c['nomme'])} que rien ne nomme" if c["nomme"] < f["pire"] / 2 else "")


def chiffres(m, avant=None):
    """[(titre, valeur)] de ce moment, telles qu'elles se lisent. `avant` : le moment d'avant, pour dire ce que la mémoire a pris."""
    dire, f, dits = metriques.dire, m["fluidite"], []
    if f:
        dits += [("Images par seconde", dire(f["cadence"], "/s", 1)), ("Image la plus longue", dire(f["pire"], "ms")), ("Images de plus de 50 ms", dire(f["longues"])), ("Attente", dire(f["retard"], "ms"))]
    if m["reponse"] is not None:
        dits.append(("Réponse au geste", dire(m["reponse"], "ms")))
    elif m["signale"] and m["genre"] in ("toucher", "saisir", "clavier"):
        dits.append(("Réponse au geste", "moins de 16\u00a0ms"))
    if m["bloque"] is not None:
        dits.append(("Fil principal bloqué", dire(m["bloque"], "ms")))
    if m["carte"] is not None:
        dits.append(("Carte graphique, d'après l'app", dire(m["carte"], "ms", 1)))
    for cle, titre in (("memoire", "Mémoire de JavaScript"), ("memoire_app", "Mémoire, d'après l'app")):
        if m[cle] is not None:
            ecart = m[cle] - avant[cle] if avant and avant[cle] is not None else 0
            dits.append((titre, dire(m[cle], "Mo", 1) + (f" ({'+' if ecart > 0 else '−'}{dire(abs(ecart), 'Mo', 1)})" if abs(ecart) >= 1 else "")))
    if m["requetes"]:
        dits.append(("Requêtes", dire(m["requetes"]) + (f", {dire(m['octets'] / 1000, 'Ko')}" if m["octets"] else "")))
    if m["erreurs"]:
        dits.append(("Erreurs de l'app", dire(m["erreurs"])))
    return dits + [(x["titre"], dire(x["valeur"], x["unite"], 2)) for x in m["app"].values()]


def a_un_arbre(m):
    """Cet arbre apprend-il quelque chose ? Une sonde d'avant en gardait qui ne nommaient que ce qu'elle prenait elle-même."""
    return bool(set(m["pistes"]) - {"Fil principal", "Mémoire, vue du navigateur"}) or any(nom != SONDE for nom, *_ in m["postes"])


def manque(s):
    """[(ce que l'appareil n'a donné à aucun moment, pourquoi)]. Jamais un zéro."""
    jamais = lambda cle: all(m[cle] is None for m in s["moments"])  # noqa: E731
    dits = [(metriques.de(nom).titre, metriques.de(nom).absente) for nom, non in (("memoire_js", jamais("memoire")), ("fil_bloque", jamais("bloque")), ("inp", not any(m["signale"] for m in s["moments"]))) if non]
    if jamais("fluidite"):
        dits.append(("Fluidité", "l'app n'est pas restée à l'écran"))
    vues = {t for m in s["moments"] for t in m["pistes"]}
    if not any(nom not in recevoir_profil.MUETS for m in s["moments"] for nom, *_ in m["postes"]):
        dits.append((recevoir_profil.NOMME, recevoir_profil.SANS_NOM))
    for ident, _, titre, raison in recevoir_profil.CE_QUI_MANQUE:
        if ident not in ("fil", "memoire", "projet:") and not any(v == titre or v.startswith({"worker:": "Worker ", "gpu": "Carte graphique,"}.get(ident, titre)) for v in vues):
            dits.append((titre, s["absents"].get(titre, raison)))
    return dits


def avertissements(s):
    dits, fluides = [], [m["fluidite"]["cadence"] for m in s["moments"] if m["fluidite"] and m["fin"] - m["debut"] >= 1000]
    if fluides and max(fluides) < LENTE:
        dits.append(f"jamais plus de {max(fluides):.0f} images par seconde, même sans geste : l'app est lente partout, ou l'appareil se bride (économie d'énergie)")
    if s["change"]:
        dits.append("la version servie a changé pendant la session")
    if s["version"]["modifie"]:
        dits.append("l'arbre servi avait des changements non commités")
    if s["perdus"]:
        dits.append(f"{s['perdus']} moment{'s' if s['perdus'] > 1 else ''} perdu{'s' if s['perdus'] > 1 else ''} en route : réseau coupé")
    if s["pleine"]:
        dits.append("la session était pleine : la fin n'est pas gardée")
    return dits


def pauses(s):
    """[(début, fin, pourquoi)] : ce qui sépare deux moments, l'app n'étant pas à l'écran ou la page se chargeant."""
    deux = zip(s["moments"], s["moments"][1:], strict=False)
    return [(a["fin"], b["debut"], "une page se charge" if b["genre"] == "arrivee" else "hors de l'écran") for a, b in deux if b["debut"] - a["fin"] >= 500]


def heure(ms):
    return f"{ms // 60_000}:{ms // 1000 % 60:02d}"


def montree(s):
    """Tout ce que la page montre d'une session, les mots compris : elle ne refait aucun de ces calculs."""
    avant = [None, *s["moments"]]
    return {
        **{k: s[k] for k in ("id", "t", "cible", "etiquette", "version", "conditions", "duree", "fin")}, "finie": FINS.get(s["fin"], ""),
        "consignes": [{"texte": t, "etat": s["etapes"][k][0] if k < len(s["etapes"]) else "pas_faite", "duree": (s["etapes"][k][1] - (s["etapes"][k - 1][1] if k else 0)) if k < len(s["etapes"]) else None} for k, t in enumerate(s["consignes"])],
        "moments": [{"n": m["n"], "debut": m["debut"], "fin": m["fin"], "heure": heure(m["debut"]), "dit": nommer(m), "ou": ou(m), "etape": m["etape"], "calme": m["genre"] == "calme", "pire": m["fluidite"] and m["fluidite"]["pire"],
                     "memoire": m["memoire"] if m["memoire"] is not None else m["memoire_app"], "cout": round(cout(m)), "erreurs": m["erreurs"], "chiffres": chiffres(m, avant[k]), "pourquoi": pourquoi(m),
                     "postes": [[nom, famille, classer.dire(1000 * ms, profils.TEMPS), classer.part(part)] for nom, famille, ms, part in m["postes"]], "arbre": a_un_arbre(m)} for k, m in enumerate(s["moments"])],
        "couteux": [m["n"] for m in couteux(s)], "pauses": pauses(s), "manque": manque(s), "avertissements": avertissements(s), "cout": round(metriques.mediane(s["couts"]), 2) if s["couts"] else None,
    }  # fmt: skip


def en_clair(s):
    """Une ligne : sur quoi, avec quoi, quelle version, combien de temps."""
    v = s["version"]
    commit = f"{'aperçu ' if v['vue'] == 'apercu' else ''}{v['commit'][:12]}{' modifié' if v['modifie'] else ''}" if v["commit"] else "version non connue"
    combien = s["moments"] if isinstance(s["moments"], int) else len(s["moments"])
    return " · ".join(x for x in (s["cible"], s.get("nom") or s.get("conditions", {}).get("nom") or "", commit, s["etiquette"], heure(s["duree"]) + " min", f"{combien} moment{'s' if combien > 1 else ''}") if x)

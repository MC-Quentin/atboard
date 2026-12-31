"""Les minutes de CI du compte GitHub qui porte le projet : utilisées, restantes, et quand elles reviennent.

Le vrai compteur est celui de la facturation de GitHub, si le jeton de `gh` a le droit de le lire. Sinon une estimation, dite comme telle : les
travaux du mois dans les dépôts privés que ce compte voit, chacun arrondi à la minute. La page dit le droit qui manque et la commande qui l'ajoute ;
l'outil ne l'ajoute jamais. Un dépôt public ne consomme aucune minute, et le dit.

GitHub compte le forfait en dollars, au tarif de chaque machine : une minute de Windows ou de macOS en vaut plusieurs de Linux. Tout est rendu ici
en minutes de Linux, celles qu'annoncent les formules (2 000 pour « Free »). Il ne donne par l'API ni le forfait ni sa remise à zéro : le premier vient de
la formule du compte, la seconde est le 1er du mois, à minuit UTC.

Relevé par le suivi des PR (pr/suivi.py), une fois par heure au plus, dans `minutes.json` ; la page ne fait que le lire."""

import concurrent.futures
import json
import math
import os
import re
import subprocess
import time
from datetime import date, datetime, timedelta, timezone

from atboard.socle import ajustes, commun, reglages

COMPTEUR, ESTIMATION, PUBLIC = "compteur", "estimation", "public"
LINUX = 0.006  # dollars la minute de la machine Linux ordinaire : l'unité de tout ce qui se compte ici
TARIFS = (("windows", 0.010), ("macos", 0.062), ("slim", 0.002), ("arm", 0.005))  # le premier mot trouvé dans les étiquettes d'un travail
FORMULES = {"free": 2000, "pro": 3000, "team": 3000, "enterprise": 50_000}
GROSSES = re.compile(r"(?:^|\D)(?:[4-9]|\d\d+)[ _-]?cores?|gpu|large", re.I)  # des machines que le forfait ne couvre jamais
CHAQUE, SUITE = 3600, 170  # secondes entre deux relevés ; quand il reste des passages à lire
DEPOTS, PAGES = 30, 5  # dépôts privés lus, les derniers poussés ; pages de 100 dépôts publics
PAR_TOUR, DUREE, ENSEMBLE = 60, 25, 4  # passages lus par relevé, ses secondes au plus (le tour du suivi attend), et combien de lectures à la fois
DEPOT = re.compile(r"[\w.-]+/[\w.-]+")


def _fichier():
    return f"{reglages.STATE}/{reglages.A_PART}/minutes.json"


def _mois(t=None):
    return datetime.fromtimestamp(time.time() if t is None else t, timezone.utc).strftime("%Y-%m")


def remise(mois):
    """L'instant où le compte repart de zéro après ce mois."""
    annee, m = map(int, mois.split("-"))
    return datetime(annee + m // 12, m % 12 + 1, 1, tzinfo=timezone.utc).timestamp()


def _demander(chemin):
    """(code HTTP, en-têtes, corps) de cette lecture ; code 0 : GitHub n'a pas répondu."""
    try:
        fait = subprocess.run(["gh", "api", "-i", chemin], capture_output=True, text=True, errors="replace", timeout=30, cwd="/")
    except (OSError, subprocess.SubprocessError):
        return 0, {}, None
    tete, _, corps = fait.stdout.replace("\r\n", "\n").partition("\n\n")
    code = re.match(r"HTTP/[\d.]+ (\d{3})", tete)
    try:
        dit = json.loads(corps or "null")
    except ValueError:
        dit = None
    return int(code[1]) if code else 0, {k.lower(): v.strip() for k, _, v in (x.partition(":") for x in tete.splitlines()[1:])}, dit


def _liste(chemin, cle=None):
    """Une liste de GitHub, ou None s'il ne la donne pas."""
    code, _, dit = _demander(chemin)
    dit = dit.get(cle) if cle and isinstance(dit, dict) else dit
    return dit if code == 200 and isinstance(dit, list) else None


def _portees(entetes, cle):
    return [x.strip() for x in entetes.get(cle, "").split(",") if x.strip()]


# ── Le vrai compteur ───────────────────────────────────────────────────────────────────────────


def _publics(proprio, orga):
    """Les noms de ses dépôts publics : leurs passages paraissent dans la facturation, et ne coûtent rien."""
    noms = set()
    for page in range(1, PAGES + 1):
        lus = _liste(f"orgs/{proprio}/repos?type=public&per_page=100&page={page}" if orga else f"users/{proprio}/repos?type=owner&per_page=100&page={page}") or []
        noms |= {str(x.get("name")).lower() for x in lus if not x.get("private")}
        if len(lus) < 100:
            break
    return noms


def _somme(lignes, publics):
    """(dollars pris sur le forfait, dollars facturés en plus) de ces lignes de facturation."""
    forfait = facture = 0.0
    for x in lignes:
        if str(x.get("product")).lower() != "actions" or not str(x.get("unitType")).lower().startswith("minute") or str(x.get("repositoryName")).split("/")[-1].lower() in publics:
            continue
        facture += float(x.get("netAmount") or 0)
        if not GROSSES.search(str(x.get("sku"))):
            forfait += float(x.get("grossAmount") or 0)
    return forfait, facture


def _compteur(proprio, orga, mois):
    """({utilisees, facture}, None), ou (None, ce qui manque pour le lire : {droit, commande, dit})."""
    annee, m = mois.split("-")
    code, entetes, dit = _demander(f"{'organizations' if orga else 'users'}/{proprio}/settings/billing/usage?year={annee}&month={int(m)}")
    if code == 200 and isinstance(dit, dict) and isinstance(dit.get("usageItems"), list):
        forfait, facture = _somme(dit["usageItems"], _publics(proprio, orga))
        return {"utilisees": round(forfait / LINUX), "facture": round(facture, 2)}, None
    voulues, siennes = _portees(entetes, "x-accepted-oauth-scopes"), _portees(entetes, "x-oauth-scopes")
    if "x-oauth-scopes" not in entetes:
        return None, {"droit": None, "commande": None, "dit": "le jeton de gh n'est pas de ceux à qui GitHub montre sa facturation" if code else "GitHub ne répond pas"}
    if voulues and not set(voulues) & set(siennes):
        return None, {"droit": voulues[0], "commande": f"gh auth refresh -h github.com -s {voulues[0]}", "dit": "il manque un droit au jeton de gh"}
    return None, {"droit": None, "commande": None, "dit": "il faut être propriétaire de l'organisation, ou gérer sa facturation" if orga else "GitHub ne le donne pas pour ce compte"}


def _formule(proprio, orga):
    """Le nom de la formule du compte, si GitHub la dit à ce jeton."""
    code, _, dit = _demander(f"orgs/{proprio}" if orga else "user")
    if code != 200 or not isinstance(dit, dict) or str(dit.get("login")).lower() != proprio.lower():
        return None
    nom = str((dit.get("plan") or {}).get("name") or "").lower()
    return nom if nom in FORMULES else None


# ── L'estimation ───────────────────────────────────────────────────────────────────────────────


def cout(travaux):
    """Les dollars de ces travaux, au tarif ordinaire. Un travail sauté ou jamais lancé, ou une machine du propriétaire, ne coûte rien."""
    total = 0.0
    for t in travaux:
        debut, fin = commun.epoch(t.get("started_at")), commun.epoch(t.get("completed_at"))
        etiquettes = " ".join(map(str, t.get("labels") or [])).lower()
        if not t.get("steps") or not debut or not fin or t.get("conclusion") == "skipped" or "self-hosted" in etiquettes:
            continue
        total += max(1, math.ceil((fin - debut) / 60)) * next((prix for mot, prix in TARIFS if mot in etiquettes), LINUX)
    return total


def _passages(depot, debut, fin, fils):
    """[(n°, tentative)] des passages finis entre ces deux jours, ou None. GitHub n'en montre que 1 000 par recherche : au-delà, elle se coupe en deux."""
    chemin = f"repos/{depot}/actions/runs?status=completed&created={debut}..{fin}&per_page=100&page="
    code, _, dit = _demander(f"{chemin}1")
    if code != 200 or not isinstance(dit, dict) or not isinstance(dit.get("workflow_runs"), list):
        return None
    total = dit.get("total_count") or 0
    if total > 1000 and debut < fin:
        milieu = debut + (fin - debut) // 2
        moities = [_passages(depot, *jours, fils) for jours in ((debut, milieu), (milieu + timedelta(days=1), fin))]
        return None if None in moities else moities[0] + moities[1]
    pages = [dit["workflow_runs"], *fils.map(lambda n: _liste(f"{chemin}{n}", "workflow_runs"), range(2, min(10, math.ceil(total / 100)) + 1))]
    if None in pages:
        return None
    # Sauté en entier du premier coup, il n'a rien coûté : pas de quoi demander ses travaux.
    return [(str(x["id"]), x.get("run_attempt") or 1) for page in pages for x in page if x.get("id") and not (x.get("conclusion") == "skipped" and (x.get("run_attempt") or 1) == 1)]


def _estimer(proprio, mois, sus):
    """{utilisees, depots, reste, passages} d'après les travaux du mois. `sus` : ceux déjà lus, {n°: [tentative, dollars]} ; un passage fini ne change
    plus, sauf relancé. Bornée : le reste se lit au relevé suivant, et la page le dit. None : GitHub ne répond pas."""
    prives = _liste("user/repos?visibility=private&affiliation=owner,collaborator,organization_member&sort=pushed&per_page=100")
    if prives is None:
        return None
    siens = [x["full_name"] for x in prives if DEPOT.fullmatch(str(x.get("full_name"))) and str((x.get("owner") or {}).get("login")).lower() == proprio.lower()][:DEPOTS]
    debut = date.fromisoformat(f"{mois}-01")
    fin = datetime.fromtimestamp(remise(mois) - 1, timezone.utc).date()
    limite, reste, gardes, neufs = time.monotonic() + DUREE, 0, {}, []

    def travaux(neuf):
        return _liste(f"repos/{neuf[0]}/actions/runs/{neuf[1]}/jobs?filter=all&per_page=100", "jobs") if time.monotonic() < limite else None

    with concurrent.futures.ThreadPoolExecutor(ENSEMBLE) as fils:
        for depot in siens:
            trouves = _passages(depot, debut, fin, fils) if time.monotonic() < limite else None
            if trouves is None:
                gardes.update({n: x for n, x in sus.items() if x[2:] == [depot]})  # ce qu'on en savait déjà
                reste += 1
            for n, tentative in dict(trouves or []).items():
                connu = sus.get(n)
                if connu and connu[0] == tentative:
                    gardes[n] = connu
                else:
                    neufs.append((depot, n, tentative))
        for (depot, n, tentative), lus in zip(neufs[:PAR_TOUR], fils.map(travaux, neufs[:PAR_TOUR])):
            if lus is not None:
                gardes[n] = [tentative, round(cout(lus), 4), depot]
    reste += sum(n not in gardes for _, n, _ in neufs)
    return {"utilisees": round(sum(x[1] for x in gardes.values()) / LINUX), "depots": len(siens), "reste": reste, "passages": gardes}


# ── Le relevé ──────────────────────────────────────────────────────────────────────────────────


def lire():
    return commun.lire_json(_fichier())


def _relever(garde, mois):
    """Ce que ce relevé apprend, ou {dit} seul si GitHub n'a pas répondu."""
    muet = {"dit": "GitHub ne répond pas"}
    code, _, depot = _demander(f"repos/{reglages.DEPOT_GITHUB}")
    if code != 200 or not isinstance(depot, dict):
        return muet
    proprio, orga = str((depot.get("owner") or {}).get("login") or ""), (depot.get("owner") or {}).get("type") == "Organization"
    if not re.fullmatch(r"[\w.-]+", proprio):
        return muet
    if not depot.get("private"):
        return {"source": PUBLIC, "compte": proprio, "vu": time.time(), "dit": ""}
    compteur, manque = _compteur(proprio, orga, mois)
    base = {"compte": proprio, "formule": _formule(proprio, orga), "vu": time.time(), "dit": ""}
    if compteur:
        return {**base, "source": COMPTEUR, **compteur}
    estime = _estimer(proprio, mois, garde.get("passages") or {})
    return {**base, "source": ESTIMATION, "manque": manque, **estime} if estime else muet


def relever(force=False):
    """Relit ce qu'il faut, si le dernier relevé a une heure ; `force` : tout de suite, le propriétaire le demande."""
    if reglages.ESSAI or not DEPOT.fullmatch(reglages.DEPOT_GITHUB or ""):
        return
    os.makedirs(f"{reglages.STATE}/{reglages.A_PART}", exist_ok=True)
    demande = time.time()
    with commun.verrou(f"{reglages.STATE}/{reglages.A_PART}", ".minutes"):
        garde, mois = lire(), _mois()
        if garde.get("lu", 0) > demande or not force and garde.get("mois") == mois and demande - garde.get("lu", 0) < (SUITE if garde.get("reste") else CHAQUE):
            return
        memes = garde if garde.get("mois") == mois else {"prevenu": garde.get("prevenu")}
        neuf = _relever(memes, mois)
        commun.ecrire_json(_fichier(), {**(memes if "source" not in neuf else {"prevenu": memes.get("prevenu")}), **neuf, "mois": mois, "lu": time.time()}, mode=0o600)


def montrer():
    """Ce que la page en montre ; vide : jamais relevé, ou d'un mois fini."""
    vu = lire()
    if not vu.get("source") or vu.get("mois") != _mois():
        return {"dit": vu["dit"]} if vu.get("dit") else {}
    if vu["source"] == PUBLIC:
        return {k: vu.get(k) for k in ("source", "compte", "vu")}
    incluses = FORMULES.get(vu.get("formule")) or ajustes.valeur("minutes.incluses")
    part = round(100 * vu["utilisees"] / incluses)
    return {**{k: vu.get(k) for k in ("source", "compte", "vu", "dit", "utilisees", "facture", "formule", "depots", "reste", "manque")}, "incluses": incluses,
            "restantes": max(0, incluses - vu["utilisees"]), "part": part, "remise": remise(vu["mois"]), "alerte": bool(ajustes.valeur("minutes.alerte")) and part >= ajustes.valeur("minutes.alerte")}  # fmt: skip


def en_mots(vu):
    """« Minutes de CI : 82 % du mois utilisées … » ; sans dire qu'une estimation est un compteur."""
    environ = "environ " if vu["source"] == ESTIMATION else ""
    return (f"Minutes de CI du compte {vu['compte']} : {environ}{vu['part']} % du mois utilisées ({vu['utilisees']} sur {vu['incluses']}), "
            f"remises à zéro le {datetime.fromtimestamp(vu['remise'], timezone.utc).strftime('%d/%m')} à 0 h UTC")  # fmt: skip


def a_dire():
    """L'alerte à publier, une seule fois par mois ; None : rien à dire."""
    vu = montrer()
    if reglages.ESSAI or not vu.get("alerte"):
        return None
    with commun.verrou(f"{reglages.STATE}/{reglages.A_PART}", ".minutes"):
        garde = lire()
        if garde.get("prevenu") == garde.get("mois"):
            return None
        commun.ecrire_json(_fichier(), {**garde, "prevenu": garde["mois"]}, mode=0o600)
    return f"🟡 {en_mots(vu)}. Les tests des PR peuvent passer ailleurs : « Réglages », « Tests »."

"""Ce qui se mesure (les cibles), comment (les scénarios), et ce que le projet ne veut pas dépasser (les budgets).

Tout vient des réglages de l'installation (`[lab]`) ou d'un module du projet (`modules.lab`, docs/modules.md) : la page et l'app
n'en nomment jamais que par leur nom."""

import hashlib
import json
import re
import typing

from atboard.lab import metriques
from atboard.lab.metriques import COMMANDE, CONTENEUR, GENRES, PAGE, PROCESSUS, PROGRAMMES, SERVICE
from atboard.socle import commun, modules, reglages

APP = "app"  # la page web du projet, si Atboard la sert
NOM_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
UNITE_RE = re.compile(r"^[A-Za-z0-9@_.\\:-]{1,120}\.(service|scope)$")
CHEMIN_RE = re.compile(r"^/[A-Za-z0-9/_.~-]{0,100}$")
DUREE_MIN, DUREE_MAX, PASSAGES_MAX, CHAUFFE_MAX = 10, 60, 9, 30
CHAUFFE = 5
CE_QUI_DESIGNE = {SERVICE: ("unite",), CONTENEUR: ("nom",), PROCESSUS: ("motif",), COMMANDE: ("commande", "dossier"), PAGE: ("chemin",)}


class Cible(typing.NamedTuple):
    nom: str
    genre: str
    titre: str
    unite: str = ""
    conteneur: str = ""
    motif: str = ""
    commande: tuple = ()
    dossier: str = ""  # celui d'où la commande se lance, dans le dépôt
    chemin: str = ""  # la page à ouvrir ; vide : n'importe laquelle

    @property
    def empreinte(self):
        """Change quand la cible désigne autre chose : deux relevés de part et d'autre ne se comparent pas."""
        quoi = [self.genre, self.unite, self.conteneur, self.motif, list(self.commande), self.dossier, self.chemin]
        return hashlib.sha256(json.dumps(quoi).encode()).hexdigest()[:12]


class Scenario(typing.NamedTuple):
    nom: str
    titre: str
    consigne: str  # ce que le propriétaire doit faire pendant ce temps
    genres: tuple
    duree: int = 0  # 0 : celle des réglages
    passages: int = 0
    chauffe: int = CHAUFFE
    sans_gestes: bool = False  # un geste gâche le passage, et la cadence ne s'y mesure pas
    recharge: bool = False  # une page : elle se recharge à chaque passage
    agir: str = ""  # un programme : « module:fonction » qui s'en sert à la place du propriétaire
    suite: bool = False  # une page : il fait partie de la suite rapide (lab/suite.py)


FOURNIS = (
    Scenario("repos", "Au repos", "Laisse l'app ouverte et n'y touche pas.", (PAGE, *PROGRAMMES), sans_gestes=True),
    Scenario("usage", "Pendant que je m'en sers", "Sers-toi de l'app comme d'habitude.", (PAGE, *PROGRAMMES)),
    Scenario("chargement", "Au chargement", "La page se recharge seule à chaque passage. N'y touche pas.", (PAGE,), duree=10, sans_gestes=True, recharge=True),
    Scenario("execution", "Une exécution", "", (COMMANDE,), chauffe=0),
)


def _cible(nom, dit):
    """La cible que disent ces réglages, ou ValueError avec ce qui n'y va pas."""
    if not isinstance(nom, str) or not NOM_RE.match(nom):
        raise ValueError("un nom en minuscules, chiffres et tirets")
    if not isinstance(dit, dict):
        raise ValueError("une table est attendue")
    genre = dit.get("genre")
    if genre not in GENRES:
        raise ValueError(f"genre inconnu ({', '.join(GENRES)})")
    if inconnues := set(dit) - {"genre", "titre", *CE_QUI_DESIGNE[genre]}:
        raise ValueError(f"réglage inconnu : {', '.join(sorted(inconnues))}")
    texte = lambda cle: dit[cle].strip() if isinstance(dit.get(cle), str) else ""  # noqa: E731
    cible = Cible(nom, genre, texte("titre")[:60] or nom, dossier=texte("dossier").strip("/"))
    if genre == SERVICE:
        if not UNITE_RE.match(texte("unite")):
            raise ValueError("`unite` : le nom entier d'une unité, « mon-api.service »")
        return cible._replace(unite=texte("unite"))
    if genre == CONTENEUR:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,120}", texte("nom")):
            raise ValueError("`nom` : celui du conteneur")
        return cible._replace(conteneur=texte("nom"))
    if genre == PROCESSUS:
        try:
            re.compile(texte("motif"))
        except re.error as exc:
            raise ValueError(f"`motif` : {exc}") from None
        if not texte("motif"):
            raise ValueError("`motif` : une expression régulière sur la ligne de commande")
        return cible._replace(motif=texte("motif"))
    if genre == COMMANDE:
        commande = dit.get("commande")
        if not isinstance(commande, (list, tuple)) or not commande or not all(isinstance(x, str) and x for x in commande):
            raise ValueError("`commande` : une liste, le programme puis ses arguments")
        if ".." in cible.dossier.split("/"):
            raise ValueError("`dossier` : dans le dépôt")
        return cible._replace(commande=tuple(commande))
    if texte("chemin") and not CHEMIN_RE.match(texte("chemin")):
        raise ValueError("`chemin` : celui de la page, sans paramètres")
    return cible._replace(chemin=texte("chemin"))


def _scenario(nom, dit):
    if not isinstance(nom, str) or not NOM_RE.match(nom):
        raise ValueError("un nom en minuscules, chiffres et tirets")
    if inconnues := set(dit) - set(Scenario._fields):
        raise ValueError(f"réglage inconnu : {', '.join(sorted(inconnues))}")
    genres = tuple(dit.get("genres") or ())
    if not genres or set(genres) - {PAGE, *PROGRAMMES}:
        raise ValueError(f"`genres` : parmi {', '.join((PAGE, *PROGRAMMES))}")
    if dit.get("recharge") and genres != (PAGE,):
        raise ValueError("`recharge` ne vaut que pour une page")
    if dit.get("suite") and PAGE not in genres:
        raise ValueError("`suite` ne vaut que pour une page")
    if dit.get("agir") and PAGE in genres:
        raise ValueError("`agir` vaut pour un programme ; dans une page, c'est l'app qui joue le scénario (docs/lab.md)")
    s = Scenario(nom, str(dit.get("titre") or nom)[:60], str(dit.get("consigne") or "")[:200], genres, dit.get("duree", 0), dit.get("passages", 0),
                 dit.get("chauffe", CHAUFFE), dit.get("sans_gestes") is True, dit.get("recharge") is True, str(dit.get("agir") or ""), dit.get("suite") is True)  # fmt: skip
    if not all(type(x) is int for x in (s.duree, s.passages, s.chauffe)):
        raise ValueError("`duree`, `passages` et `chauffe` sont des nombres entiers")
    return s


_dits = set()  # une faute dans les réglages se dit une fois par programme, pas à chaque lecture


def _retenir(quoi, declares, faire):
    """{nom: fait} de ce qui se lit ; ce qui ne se lit pas est dit et laissé de côté, le reste marche."""
    faits = {}
    for nom, dit in declares:
        try:
            faits[nom] = faire(nom, dit)
        except (ValueError, TypeError) as exc:
            faute = f"Lab, {quoi} « {str(nom)[:40]} » laissé de côté : {exc}"
            if faute not in _dits:
                _dits.add(faute)
                commun.dire(faute)
    return faits


def toutes():
    """{nom: Cible}. Les réglages l'emportent sur un module qui prendrait le même nom."""
    ecrites = [*modules.du_lab("cible"), *reglages.LAB_CIBLES.items()]
    faites = _retenir("la cible", ecrites, _cible)
    if not reglages.APP_MAIN:  # rien ne se sert : aucune page à ouvrir
        return {nom: c for nom, c in faites.items() if c.genre != PAGE}
    return {APP: Cible(APP, PAGE, "L'app"), **faites}


def scenarios(genre=None):
    """{nom: Scenario}, ceux de l'outil d'abord ; `genre` : ceux qui valent pour une cible de ce genre."""
    faits = {s.nom: s for s in FOURNIS}
    faits.update({nom: s for nom, s in _retenir("le scénario", modules.du_lab("scenario"), _scenario).items() if nom not in faits})
    return {nom: s for nom, s in faits.items() if genre is None or genre in s.genres}


def choisir(cible, scenario=""):
    """(Cible, Scenario) de ces noms, ou RuntimeError qui dit ceux qui existent. Sans scénario : le premier qui vaut pour la cible."""
    connues = toutes()
    if cible not in connues:
        raise RuntimeError(f"cible inconnue : {cible[:40]!r}. Celles de ce projet : {', '.join(connues) or 'aucune ([lab.cibles] dans les réglages)'}")
    siens = scenarios(connues[cible].genre)
    if scenario and scenario not in siens:
        raise RuntimeError(f"scénario inconnu pour « {cible} » : {scenario[:40]!r}. Ceux qui valent : {', '.join(siens)}")
    return connues[cible], siens[scenario or next(iter(siens))]


def protocole(scenario, duree=0, passages=0):
    """{chauffe, duree, passages}, dans leurs bornes quoi qu'on ait demandé."""
    borne = lambda x, bas, haut: max(bas, min(haut, x))  # noqa: E731
    return {"chauffe": borne(scenario.chauffe, 0, CHAUFFE_MAX), "duree": borne(duree or scenario.duree or reglages.LAB_DUREE, DUREE_MIN, DUREE_MAX),
            "passages": borne(passages or scenario.passages or reglages.LAB_PASSAGES, 1, PASSAGES_MAX)}  # fmt: skip


def secondes(scenario, p):
    """Ce que dure cette mesure d'une page, chauffe et rechargements compris, si aucun passage n'est refait."""
    return 8 + p["passages"] * (p["duree"] + 2) if scenario.recharge else p["chauffe"] + p["passages"] * (p["duree"] + 1)


def budget(cible, scenario, mesure):
    """Ce que le projet s'est fixé pour cette mesure, ou None. Le plus précis gagne ; les réglages l'emportent sur un module."""
    regles = {**dict(modules.du_lab("budget")), **reglages.LAB_BUDGETS}
    for cle in (f"{cible}.{scenario}.{mesure}", f"{cible}.{mesure}", mesure):
        if (borne := metriques.nombre(regles.get(cle))) is not None:
            return borne
    return None


def mesures_du_projet(genre):
    """[(Metrique, « module:fonction », cumul)] que les modules ajoutent à la mesure d'un programme."""
    def faire(nom, dit):
        lire, genres = dit.get("lire"), tuple(dit.get("genres") or PROGRAMMES)
        if not isinstance(lire, str) or ":" not in lire:
            raise ValueError("`lire` : « module:fonction »")
        return metriques.ajoutee(nom, dit.get("unite", ""), dit.get("sens", ""), str(dit.get("titre") or "")[:60], dit.get("plancher", 0)), lire, dit.get("cumul") is True, genres

    return [(m, lire, cumul) for m, lire, cumul, genres in _retenir("la mesure", modules.du_lab("mesure"), faire).values() if genre in genres]

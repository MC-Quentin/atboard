"""Ce que le Lab sait mesurer : le nom de chaque mesure, son unité, son sens, d'où elle vient, et ce qui permet de la juger.

Un repère ne vient que d'une source publique citée. Le plancher, lui, est un choix de l'outil : l'écart sous lequel deux relevés
sont dits pareils même quand leurs passages sont très réguliers (docs/lab.md)."""

import math
import re
import typing

MOINS, PLUS = "moins", "plus"  # de quel côté c'est mieux ; vide : la mesure ne se juge pas
SENS = (MOINS, PLUS, "")
PAGE, SERVICE, CONTENEUR, PROCESSUS, COMMANDE = GENRES = ("page", "service", "conteneur", "processus", "commande")
PROGRAMMES = (SERVICE, CONTENEUR, PROCESSUS)  # ce qui tourne déjà, et se regarde pendant un temps donné


class Repere(typing.NamedTuple):
    bon: float
    mauvais: float
    nom: str
    source: str


class Metrique(typing.NamedTuple):
    nom: str
    titre: str
    unite: str = ""
    sens: str = MOINS
    plancher: float = 0  # dans son unité
    relatif: float = 0.1  # en part de la valeur d'avant ; le plus grand des deux compte
    maximum: float = 1e9  # au-delà, ce que dit un navigateur n'est pas croyable
    decimales: int = 0
    repere: Repere | None = None
    absente: str = ""  # pourquoi elle peut manquer, dit au propriétaire


def _vital(bon, mauvais, sigle):
    return Repere(bon, mauvais, "Web Vitals", f"https://web.dev/articles/{sigle}")


_TYPES = (("script", "scripts"), ("style", "styles"), ("image", "images"), ("police", "polices"), ("donnees", "données"), ("autre", "le reste"))
CATALOGUE = {m.nom: m for m in (
    # Un programme de la machine
    Metrique("processeur", "Processeur", "%", plancher=1, decimales=1),
    Metrique("memoire", "Mémoire", "Mo", plancher=5, relatif=0.05),
    Metrique("memoire_pic", "Mémoire, au plus haut", "Mo", plancher=5, relatif=0.05),
    Metrique("lectures", "Lectures du disque", "Ko/s", plancher=10, relatif=0.2),
    Metrique("ecritures", "Écritures du disque", "Ko/s", plancher=10, relatif=0.2),
    Metrique("reseau_recu", "Réseau reçu", "Ko/s", plancher=10, relatif=0.2),
    Metrique("reseau_envoye", "Réseau envoyé", "Ko/s", plancher=10, relatif=0.2),
    Metrique("processus", "Processus", plancher=1, relatif=0),
    Metrique("carte_graphique", "Carte graphique, toute la machine", "%", plancher=2, absente="cette machine ne donne pas l'usage d'une carte graphique"),
    # Une commande : une exécution entière
    Metrique("duree", "Durée", "ms", plancher=20, relatif=0.05),
    Metrique("temps_processeur", "Temps processeur", "ms", plancher=20, relatif=0.05),
    Metrique("lu", "Lu sur le disque", "Ko", plancher=100, relatif=0.1),
    Metrique("ecrit", "Écrit sur le disque", "Ko", plancher=100, relatif=0.1),
    # Une page : la fluidité
    Metrique("cadence", "Images par seconde", "/s", PLUS, plancher=2, relatif=0.03, maximum=1000, decimales=1),
    Metrique("image_p95", "Durée d'une image, 95 fois sur 100", "ms", plancher=2, maximum=60_000, decimales=1),
    Metrique("images_longues", "Images de plus de 50 ms", "/min", plancher=2, relatif=0.2, maximum=1200),
    Metrique("images_app", "Images demandées par l'app", "/s", plancher=2, maximum=1000, decimales=1),
    Metrique("animations", "Animations en cours", plancher=1, maximum=100_000),
    Metrique("fil_bloque", "Fil principal bloqué", "%", plancher=1, maximum=100, decimales=1, absente="seuls Chrome et Edge signalent les tâches longues"),
    Metrique("taches_longues", "Tâches de 50 ms et plus", "/min", plancher=2, relatif=0.2, maximum=1200, absente="seuls Chrome et Edge signalent les tâches longues"),
    # La réactivité et le chargement
    Metrique("inp", "Réactivité aux gestes (INP)", "ms", plancher=16, maximum=60_000, repere=_vital(200, 500, "inp"),
             absente="ce navigateur ne relie pas un délai à un geste : Chrome 96, Firefox 144, Safari 26.2"),
    Metrique("ttfb", "Premier octet (TTFB)", "ms", plancher=20, maximum=120_000, repere=_vital(800, 1800, "ttfb")),
    Metrique("fcp", "Premier affichage (FCP)", "ms", plancher=50, maximum=120_000, repere=_vital(1800, 3000, "fcp")),
    Metrique("lcp", "Plus grand élément affiché (LCP)", "ms", plancher=50, maximum=120_000, repere=_vital(2500, 4000, "lcp"),
             absente="ce navigateur ne le donne pas : Chrome 77, Firefox 122, Safari 26.2"),
    Metrique("cls", "Décalages de la mise en page (CLS)", plancher=0.01, maximum=1000, decimales=3, repere=_vital(0.1, 0.25, "cls"),
             absente="seuls Chrome et Edge signalent les décalages"),
    # Ce qu'elle prend
    Metrique("memoire_js", "Mémoire de JavaScript", "Mo", plancher=2, maximum=100_000, decimales=1, absente="seuls Chrome et Edge la donnent"),
    Metrique("elements", "Éléments de la page", plancher=10, relatif=0.05, maximum=10_000_000),
    Metrique("pression", "Processeur sous pression, toute la machine", "%", plancher=10, relatif=0.2, maximum=100, absente="seuls Chrome et Edge, sur un ordinateur, la donnent"),
    Metrique("requetes", "Requêtes", plancher=1, relatif=0.05, maximum=100_000),
    Metrique("octets", "Reçu du réseau", "Ko", plancher=10, relatif=0.05, maximum=10_000_000),
    *(Metrique(f"octets_{nom}", f"Reçu du réseau : {titre}", "Ko", plancher=10, relatif=0.05, maximum=10_000_000) for nom, titre in _TYPES),
)}  # fmt: skip
OCTETS = tuple(f"octets_{nom}" for nom, _ in _TYPES)

_TOURNE = ("processeur", "memoire", "memoire_pic", "processus", "lectures", "ecritures", "reseau_recu", "reseau_envoye", "carte_graphique")
_EXECUTION = ("duree", "temps_processeur", "memoire_pic", "processus", "lu", "ecrit")
_PAGE = ("images_app", "animations", "fil_bloque", "taches_longues", "cls", "memoire_js", "elements", "pression", "requetes", "octets", *OCTETS)
_FLUIDITE, _CHARGEMENT = ("cadence", "image_p95", "images_longues"), ("ttfb", "fcp", "lcp")

# Une mesure que l'app ou un module ajoute. Son nom et son unité sont les seuls textes qui viennent d'ailleurs : ni espace, ni phrase.
AJOUTEE = "app_"
NOM_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
UNITE_RE = re.compile(r"^[A-Za-zµ%°/]{0,10}$")


def attendues(genre, sans_gestes=False, recharge=False):
    """Les mesures que ce scénario cherche, dans l'ordre où elles se lisent : celle qui manque se dira absente."""
    if genre == COMMANDE:
        return _EXECUTION
    if genre != PAGE:
        return _TOURNE
    if recharge:
        return (*_CHARGEMENT, *_PAGE)
    return _PAGE if sans_gestes else (*_FLUIDITE, "inp", *_PAGE)


def ajoutee(nom, unite="", sens="", titre="", plancher=0.0):
    """La mesure qu'une app ou un module ajoute, ou ValueError. Son titre est son nom si rien d'autre n'est dit."""
    if not isinstance(nom, str) or not NOM_RE.match(nom):
        raise ValueError(f"nom de mesure refusé : {str(nom)[:40]!r} (des minuscules, des chiffres, « _ »)")
    if not isinstance(unite, str) or not UNITE_RE.match(unite):
        raise ValueError(f"unité refusée pour {nom} : {str(unite)[:20]!r}")
    if sens not in SENS:
        raise ValueError(f"sens refusé pour {nom} : « moins », « plus », ou rien")
    return Metrique(AJOUTEE + nom, titre or nom.replace("_", " "), unite, sens, plancher=nombre(plancher) or 0, decimales=2)


def nombre(x, maximum=math.inf):
    """Ce nombre s'il est croyable (fini, positif, dans sa borne), sinon None."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    try:
        return float(x) if 0 <= x <= maximum and math.isfinite(x) else None
    except OverflowError:
        return None


def mediane(valeurs):
    rang, milieu = sorted(valeurs), len(valeurs) // 2
    return rang[milieu] if len(rang) % 2 else (rang[milieu - 1] + rang[milieu]) / 2


def resumer(metrique, passages, source):
    """Une mesure du relevé : sa médiane, son étendue, chaque passage. `passages` : ce que chacun a donné, None s'il n'a rien donné."""
    vus = [round(x, 4) for x in passages if x is not None]
    return {"valeur": round(mediane(vus), 4), "min": min(vus), "max": max(vus), "passages": vus, "titre": metrique.titre, "unite": metrique.unite, "sens": metrique.sens, "source": source}


def dire(valeur, unite="", decimales=0):
    """Une valeur telle qu'elle se lit : « 1 234 Ko », « 2,5 s », « 0,08 »."""
    if unite == "ms" and valeur >= 10_000:
        valeur, unite, decimales = valeur / 1000, "s", 1
    if unite == "Ko" and valeur >= 1000:
        valeur, unite, decimales = valeur / 1000, "Mo", 1
    texte = f"{valeur:,.{decimales}f}".replace(",", "\u202f").replace(".", ",")
    if decimales and "," in texte:
        texte = texte.rstrip("0").rstrip(",")
    if valeur and not texte.strip("0,"):
        texte = f"< {10 ** -decimales:.{decimales}f}".replace(".", ",")
    return f"{texte}\u00a0{unite}" if unite and not unite.startswith("/") else texte + unite


def de(nom):
    """La mesure de ce nom ; une mesure ajoutée se lit dans le relevé qui la porte (`du_releve`)."""
    return CATALOGUE.get(nom)


def du_releve(nom, ligne):
    """La mesure derrière une ligne de relevé, celles du projet comprises."""
    return CATALOGUE.get(nom) or Metrique(nom, str(ligne.get("titre") or nom), str(ligne.get("unite") or ""), str(ligne.get("sens") or ""), decimales=2)

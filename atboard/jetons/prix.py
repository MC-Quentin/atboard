"""Ce que coûte un appel à un modèle : la seule table de prix, la seule façon de compter.

Cinq nombres décrivent un appel, ou une somme d'appels : lus pour la première fois, écrits en cache pour 5 min, écrits en
cache pour une heure, relus du cache, écrits par le modèle. Un tarif est un nom de modèle, suivi de « :long » ou
« :rapide » quand le même modèle a un autre prix."""

import re

# $ par million de jetons : lus, écrits, relus du cache. Relevés le 24/12/2026 sur platform.claude.com/docs/en/about-claude/pricing.
# Un modèle absent d'ici a un coût INCONNU, jamais nul : on montre alors ses jetons, et rien d'autre.
PRIX = {
    "claude-fable-5-2": (8, 40, 0.20),
    "claude-fable-5-1": (10, 50, 0.25),
    "claude-fable-5": (10, 50, 1),
    "claude-opus-5-6": (4, 20, 0.20),
    "claude-opus-5-5": (4, 20, 0.20),
    "claude-opus-5": (5, 25, 0.50),
    "claude-sonnet-5-6": (2, 10, 0.10),
    "claude-sonnet-5-5": (2, 10, 0.10),
    "claude-sonnet-5": (2, 10, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-haiku-5-5:long": (0.50, 2.50, 0.05),
    "claude-fable-5-2:rapide": (16, 80, 0.40),
    "claude-opus-5-6:rapide": (8, 40, 0.40),
    "claude-opus-5-5:rapide": (8, 40, 0.40),
    "claude-opus-5:rapide": (10, 50, 1),
}
CACHE_5M, CACHE_1H = 1.25, 2  # écrire en cache, en multiple du prix de lecture
LONG = 100_000  # au-delà, tout ce qui est lu compris, un appel paie le tarif « :long » du modèle qui en a un
SORTES = ("cache", "nouveaux", "ecrits")  # relus du cache, lus pour la première fois (ou réécrits en cache), écrits par le modèle


def nombres(usage):
    """Les cinq nombres d'un appel, dans le champ `usage` de l'API."""
    lu = lambda d, k: int(d.get(k) or 0)  # noqa: E731
    cache = usage.get("cache_creation") or {}
    heure = lu(cache, "ephemeral_1h_input_tokens") if cache else lu(usage, "cache_creation_input_tokens")
    return [lu(usage, "input_tokens"), lu(cache, "ephemeral_5m_input_tokens"), heure, lu(usage, "cache_read_input_tokens"), lu(usage, "output_tokens")]


def modele_de(tarif):
    return tarif.partition(":")[0]


def tarif(modele, n, vitesse=None):
    nom = re.sub(r"(\[[^\]]*\]|-\d{8})+$", "", str(modele or "inconnu"))  # « [1m] » ou une date de version : le même prix
    if vitesse == "fast":
        return f"{nom}:rapide"
    return f"{nom}:long" if sum(n[:4]) > LONG and f"{nom}:long" in PRIX else nom


def cout(tarif_, n):
    """Le coût en $ de chaque sorte ; None si le prix n'est pas connu."""
    if tarif_ not in PRIX:
        return None
    lus, ecrits, relus = PRIX[tarif_]
    return n[3] * relus / 1e6, (n[0] + n[1] * CACHE_5M + n[2] * CACHE_1H) * lus / 1e6, n[4] * ecrits / 1e6


def ajouter(compteurs, tarif_, n):
    """Ajoute un appel, ou une somme d'appels, à des compteurs {tarif: nombres}."""
    avant = compteurs.get(tarif_)
    compteurs[tarif_] = [a + b for a, b in zip(avant, n)] if avant else list(n)


def bilan(compteurs):
    """Ce que montre une somme {tarif: nombres} : les jetons, chaque sorte et sa part du coût (%), le coût en $ de ce dont le prix
    est connu (None si rien ne l'est), et les modèles dont il ne l'est pas."""
    sortes, couts, sans = [0, 0, 0], [0.0, 0.0, 0.0], set()
    for t, n in compteurs.items():
        sortes = [a + b for a, b in zip(sortes, (n[3], n[0] + n[1] + n[2], n[4]))]
        c = cout(t, n)
        if c:
            couts = [a + b for a, b in zip(couts, c)]
        elif sum(n):
            sans.add(modele_de(t))
    total = sum(couts)
    return {"traites": sum(sortes), **dict(zip(SORTES, sortes)), "part_cout": {s: round(100 * c / total) for s, c in zip(SORTES, couts)} if total > 0 else None,
            "cout": round(total, 4) if total > 0 else None, "sans_prix": sorted(sans)}  # fmt: skip


def par_modele(compteurs):
    """[{modele, traites, cache, cout}], le plus cher d'abord ; les tarifs d'un même modèle ensemble."""
    modeles = {}
    for t, n in compteurs.items():
        modeles.setdefault(modele_de(t), {})[t] = n
    lignes = [{"modele": m, **{k: b[k] for k in ("traites", "cache", "cout", "sans_prix")}} for m, c in modeles.items() if (b := bilan(c))["traites"]]
    return sorted(lignes, key=lambda x: (-(x["cout"] or 0), -x["traites"]))

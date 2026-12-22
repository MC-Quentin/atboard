"""Ce que la page sait de l'installation : le projet, les comptes, ce qui est branché. Aucune donnée, aucun secret.

La page importe `js/installation.js`. Le fichier du dépôt porte les réglages des tests (tests/config.toml) ; le service
de la page le remplace par ceux de l'installation (versions/page.py)."""

import json

from atboard.socle import modules, reglages, systeme, voisins


def pour_la_page():
    comptes = {
        nom: {
            "nom": reglages.NOMS_COMPTES[nom],
            "abonnement": reglages.ABONNEMENTS[nom],
            "modeles": list(reglages.MODELES[nom]),
            "defaut": reglages.DEFAUTS_COMPTES[nom],
            "capacite": reglages.RC_CAPACITY[nom],
        }
        for nom in reglages.PROFILS
    }
    capacites = modules.capacites()
    codex = reglages.CODEX_ACTIF and bool(systeme.codex())  # réglé ET installé : la page ne propose pas un relecteur absent
    return {
        "version": reglages.VERSION,
        "projet": reglages.PROJET,
        # Les projets de cette page, s'il y en a plusieurs ; et si celui-ci est montré chez un autre, dont l'adresse est la page nue.
        "projets": voisins.projets(),
        "chez": bool(reglages.CHEZ),
        "hote": reglages.HOTE,
        "machine": reglages.MACHINE_NOM,
        # Le préfixe nomme ce que le navigateur garde pour la page ; la commande, ce que la page écrit à un agent.
        "prefixe": reglages.PREFIXE,
        "commande": reglages.NOM,
        # L'app du projet (main, ou l'aperçu d'un commit), à son origine à elle ; vide : rien à ouvrir.
        "app": reglages.APP_SERVIE if reglages.APP_MAIN else "",
        "comptes": comptes,
        "compte_defaut": reglages.COMPTE_DEFAUT,
        "codex": {"actif": codex, "abonnement": reglages.ABONNEMENTS["codex"]},
        "relecteurs": {**({"codex": "Codex"} if codex else {}), **{nom: reglages.NOMS_COMPTES[nom] for nom in reglages.PROFILS}},
        "efforts": list(reglages.EFFORTS),
        "risque_etiquete": reglages.RISQUE_ETIQUETE,
        "acces": {"mode": reglages.ACCES_MODE, "connexion": reglages.ACCES_CONNEXION},
        # Ce que le projet a branché : la page ne montre rien de ce qui manque.
        "modules": {"apercu": "apercu" in capacites, "captures": "captures" in capacites, "outil": bool(reglages.OUTIL_INSTALLE), "discord": bool(reglages.DISCORD["salons"])},
    }


def module_js():
    """Le texte de `js/installation.js`."""
    return (
        "// Ce que la page sait de l'installation (atboard/socle/declaration.py). Ce fichier porte les réglages des tests ;\n"
        "// le service de la page le remplace par ceux de l'installation.\n"
        "export const INSTALLATION = " + json.dumps(pour_la_page(), ensure_ascii=False, indent=2) + ";\n"
    )

"""Ce que la page sait de l'installation : le projet, les comptes, ce qui est branché. Aucune donnée, aucun secret.

La page importe `js/installation.js`. Le fichier du dépôt porte les réglages des tests (tests/config.toml) ; le service
de la page le remplace par ceux de l'installation (versions/page.py)."""

import json

from atboard.socle import ajustes, comptes, connecteurs, modules, reglages, systeme


def pour_la_page():
    pret = {voulu: bool(systeme.programme(voulu)) for voulu in connecteurs.CONNECTEURS}
    dits = {
        nom: {
            "nom": reglages.NOMS_COMPTES[nom],
            "sigle": reglages.SIGLES[nom],
            "connecteur": comptes.connecteur(nom),
            "abonnement": reglages.ABONNEMENTS[nom],
            "modeles": list(comptes.modeles(nom)),
            "defaut": comptes.defaut(nom),
            "capacite": reglages.RC_CAPACITY.get(nom, 0),
            "pret": pret[comptes.connecteur(nom)],  # son programme est sur la machine : sinon la page ne lui propose rien
        }
        for nom in comptes.tous()
    }
    capacites = modules.capacites()
    return {
        "version": reglages.VERSION,
        "projet": reglages.PROJET,
        # Montré dans la page d'un autre projet : lequel ne se dit pas ici, cette réponse se lit sans session.
        "chez": bool(reglages.CHEZ),
        # Une page à l'essai ne sert pas le jumelage et ne peut pas modifier les réglages.
        "page_installee": reglages.ADRESSE_PAGE if reglages.ESSAI else "",
        "hote": reglages.HOTE,
        "machine": reglages.MACHINE_NOM,
        # Le préfixe nomme ce que le navigateur garde pour la page ; la commande, ce que la page écrit à un agent.
        "prefixe": reglages.PREFIXE,
        "commande": reglages.NOM,
        "branche": reglages.BRANCHE,  # la principale du dépôt : ce que la page appelle par son nom
        # L'app du projet (main, ou l'aperçu d'un commit), à son origine à elle ; vide : rien à ouvrir.
        "app": reglages.APP_SERVIE if reglages.APP_MAIN else "",
        # `reflexion` : son programme en prend-il une ? Celui d'un connecteur déclaré, si ses arguments ont où la mettre.
        "connecteurs": {voulu: {"nom": c.nom, "agent": c.agent, "programme": c.programme, "installer": c.installer, "pret": pret[voulu],
                                "reflexion": c.lignes is None or any("{effort}" in arg for arg in c.lignes.commencer)} for voulu, c in connecteurs.CONNECTEURS.items()},  # fmt: skip
        "comptes": dits,
        "compte_defaut": reglages.COMPTE_DEFAUT,
        # Dans l'ordre où l'outil les prend sans choix (reglages.RELECTEURS), et ceux-là seulement qui peuvent relire ici.
        "relecteurs": [nom for nom in reglages.RELECTEURS if nom in dits and dits[nom]["pret"]],
        "efforts": list(reglages.EFFORTS),
        "risque_etiquete": reglages.RISQUE_ETIQUETE,
        "toujours_pr": reglages.TOUJOURS_PR,  # « Poser sur main » n'existe pas ici
        "validation": ajustes.valeur("pr.validation"),  # une PR en brouillon s'essaie et se valide avant sa CI
        "lourds": reglages.LOURDS,  # à une seule place, la mémoire à laisser libre ne se règle pas
        "acces": {"mode": reglages.ACCES_MODE, "connexion": reglages.ACCES_CONNEXION},
        # Ce que le projet a branché : la page ne montre rien de ce qui manque.
        "modules": {"apercu": "apercu" in capacites, "apercu_gratuit": modules.gratuite("apercu"), "captures": "captures" in capacites, "outil": bool(reglages.OUTIL_INSTALLE), "discord": bool(reglages.DISCORD["salons"]), "lab": ajustes.valeur("lab.actif"), "jumelage": ajustes.valeur("jumelage.actif")},
    }


def module_js():
    """Le texte de `js/installation.js`."""
    return (
        "// Ce que la page sait de l'installation (atboard/socle/declaration.py). Ce fichier porte les réglages des tests ;\n"
        "// le service de la page le remplace par ceux de l'installation.\n"
        "export const INSTALLATION = " + json.dumps(pour_la_page(), ensure_ascii=False, indent=2) + ";\n"
    )

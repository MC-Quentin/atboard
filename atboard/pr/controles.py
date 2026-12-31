"""Ce qui a été vérifié sur une PR, contrôle par contrôle, et ce qui ne l'a pas été.

Une PR peut avoir sa CI verte et ses remarques « corrigées » sans que personne ait relu ces corrections, ni essayé quoi que ce soit : une seule
coche ne le dirait pas. Chaque contrôle a donc son état à lui :

    reussi      quelqu'un d'autre que l'agent l'a constaté, sur cette version
    echoue      il a tourné, et il dit non
    declare     l'agent le dit ; personne ne l'a vérifié
    non_fait    il n'a pas eu lieu
    a_refaire   il a eu lieu sur une version d'avant : le code a changé depuis
    en_cours    il tourne

Rien n'est écrit ici : tout se lit là où c'est déjà gardé (GitHub, la relecture, la validation), au moment de le dire. Et rien ne bloque : le
propriétaire décide en connaissance de cause. La page, Discord et les livraisons lisent cette liste ; la fiche d'une tâche y ajoute ses tests
(contexte/constats.py), une livraison les siens (livraison/controles.py).

Ceux qu'aucun programme ne fait, si le projet en associe à ce que la PR touche, viennent en dernier (a_la_main.py).

`reserve` : le manque en trois mots, là où la liste entière ne tient pas. Un contrôle sans objet (aucune remarque à corriger) n'y est pas."""

from atboard.pr import a_la_main, regles, rendu, tests, validation
from atboard.relecture import points
from atboard.socle import ajustes, reglages

REUSSI, ECHOUE, DECLARE, NON_FAIT, A_REFAIRE, EN_COURS = ETATS = ("reussi", "echoue", "declare", "non_fait", "a_refaire", "en_cours")
PIRES = (ECHOUE, A_REFAIRE, NON_FAIT, DECLARE, EN_COURS, REUSSI)  # de plusieurs, celui qui compte : le premier de la liste
CI, RELECTURE, CORRECTIONS, VERIFICATION, ESSAI = ("ci", "relecture", "corrections", "verification", "essai")
NOMS = {CI: "CI", RELECTURE: "Relecture", CORRECTIONS: "Corrections", VERIFICATION: "Corrections relues", ESSAI: "Ton essai"}


def controle(cle, etat, dit, reserve="", nom=""):
    return {"cle": cle, "nom": nom or NOMS[cle], "etat": etat, "dit": dit, **({"reserve": reserve} if reserve else {})}


def nombre(n, mot):
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _ci(pr):
    if pr["state"] != "OPEN" and "statusCheckRollup" not in pr:  # close, GitHub ne la redit pas ici (github.github_prs) : on n'en sait rien
        return []
    if regles.hors_de_github(pr):
        return [_ailleurs(pr)]
    etat, vus = regles.ci_state(pr), regles.latest_checks(pr)
    if etat == "echec":
        return [controle(CI, ECHOUE, ", ".join(c["nom"] or "?" for c in regles.failed_checks(pr)), "CI en échec")]
    if etat == "refusee":
        return [controle(CI, NON_FAIT, f"{regles.dire_refus(pr)}. Le code n'y est pour rien", "tests pas lancés par GitHub")]
    if etat == "ok" and any(x == "SUCCESS" for x, _, _ in vus):
        return [controle(CI, REUSSI, "réussie sur cette version")]
    if etat == "en_cours":
        return [controle(CI, EN_COURS, "elle tourne", "CI en cours")]
    if vus and etat == "attente":
        return [controle(CI, NON_FAIT, "un contrôle attendu n'a pas tourné", "CI incomplète")]
    # Un projet sans CI le sait : ce n'est pas une réserve de cette PR. Un brouillon à valider non plus : elle passe après.
    apres = pr["isDraft"] and ajustes.valeur("pr.validation")
    return [controle(CI, NON_FAIT, "elle passera une fois la PR validée" if apres else "aucun contrôle n'a tourné sur cette version",
                     "" if apres or not regles.attendus() else "CI pas passée")]  # fmt: skip


def _ailleurs(pr):
    """Les tests que le propriétaire fait passer hors de GitHub : où, quand, avec quelle commande. Jamais sous le nom de la CI."""
    etat, nom, dit = regles.ci_state(pr), tests.nom(pr), tests.detail(pr)
    chez_github = [c["nom"] or "?" for c in regles.failed_checks(pr) if c["nom"] != nom]
    if chez_github:
        return controle(CI, ECHOUE, f"chez GitHub, en échec sur cette version : {', '.join(chez_github)}" + (f" ; et {dit}" if dit else ""), "CI en échec", nom)
    if etat == "ok":
        return controle(CI, REUSSI, f"{dit} ; GitHub ne les a pas vérifiés", nom=nom)
    if etat in ("echec", "refusee"):
        return controle(CI, ECHOUE if etat == "echec" else NON_FAIT, dit, "tests en échec" if etat == "echec" else "tests pas passés", nom)
    if tests.etat(pr):
        return controle(CI, EN_COURS, dit, "tests en cours", nom)
    apres = pr["isDraft"] and ajustes.valeur("pr.validation")
    return controle(CI, NON_FAIT, "ils passeront une fois la PR validée" if apres else "aucun n'a tourné sur cette version", "" if apres else "tests pas passés", nom)


def _relecture(pr, vue, demande):
    """La relecture, les corrections de ses remarques, et la relecture de ces corrections."""
    en_route = bool(demande and demande["etat"] in ("demandee", "en_cours", "attente"))
    entiere = en_route and not demande.get("corriges")  # sinon, seules ses corrections sont en cours de vérification
    if not vue:
        if en_route:
            return [controle(RELECTURE, EN_COURS, "demandée", "relecture en cours")]
        if not reglages.RELECTEURS:  # personne ne relit ici
            return []
        return [controle(RELECTURE, NON_FAIT, "la dernière demande a échoué" if demande else "personne ne l'a relue", "pas relue")]
    ouvertes, resolues = vue["remarques"], vue["resolues"]
    dites, restent = [r for r in ouvertes if r["corrige"]], [r for r in ouvertes if not r["corrige"]]
    graves = [r for r in ouvertes if r["gravite"] != "mineur"]
    verifiee = vue.get("verifiee")  # les corrections, elles, l'ont été sur cette version (relecture/verification.py)
    if vue["a_jour"]:
        faite = controle(RELECTURE, ECHOUE if graves else REUSSI, f"{nombre(len(ouvertes), 'remarque')} sur cette version" if ouvertes else "rien à redire sur cette version")
    elif entiere:
        faite = controle(RELECTURE, EN_COURS, "redemandée : la précédente porte sur une version d'avant", "relecture en cours")
    elif verifiee:
        faite = controle(RELECTURE, A_REFAIRE, "faite sur une version d'avant ; depuis, seules ses corrections ont été relues", "seules les corrections relues")
    else:
        faite = controle(RELECTURE, A_REFAIRE, "faite sur une version d'avant, le code a changé depuis", "relue sur une version d'avant")
    out = [faite]
    if restent:
        bloquants = sum(r["gravite"] == "bloquant" for r in restent)
        quoi = nombre(len(restent), "remarque") + " à corriger" + (f", dont {nombre(bloquants, 'bloquante')}" if bloquants else "")
        confiees = all(r["en_cours"] for r in restent)
        out.append(controle(CORRECTIONS, EN_COURS if confiees else NON_FAIT, quoi + (f" ; {len(dites)} de plus : l'agent les dit corrigées" if dites else ""), quoi))
    elif dites:
        out.append(controle(CORRECTIONS, DECLARE, f"l'agent dit avoir corrigé {nombre(len(dites), 'remarque')}", f"{nombre(len(dites), 'correction')} seulement déclarée{'s' if len(dites) > 1 else ''}"))
    elif resolues:
        out.append(controle(CORRECTIONS, REUSSI, f"{nombre(len(resolues), 'remarque')} corrigée{'s' if len(resolues) > 1 else ''}"))
    if dites:
        out.append(controle(VERIFICATION, EN_COURS if en_route else NON_FAIT, "demandée" if en_route else "personne n'a relu ces corrections", "" if en_route else "corrections pas relues"))
    elif any(r["statut"] == "toujours ouvert" for r in ouvertes):
        out.append(controle(VERIFICATION, ECHOUE if vue["a_jour"] or verifiee else A_REFAIRE, "la dernière relecture en trouve encore d'ouvertes"))
    elif resolues:
        out.append(controle(VERIFICATION, REUSSI, "le relecteur les a vérifiées sur cette version") if vue["a_jour"] or verifiee else controle(VERIFICATION, A_REFAIRE, "vérifiées sur une version d'avant"))
    return out


def _essai(pr):
    validee, tete = validation.de(pr["number"]), pr.get("headRefOid") or ""
    if validee and tete in validation.couvertes(validee):
        sans_apercu = regles.a_un_apercu() and not validee.get("vu")
        return controle(ESSAI, REUSSI, "tu l'as validée" + (", sans ouvrir l'aperçu de cette version" if sans_apercu else "") + ("" if tete == validee["sha"] else " ; rien de neuf depuis"))
    if validee:
        return controle(ESSAI, A_REFAIRE, f"tu avais validé {validee['sha'][:7]}, le code a changé depuis", "essayée sur une version d'avant")
    if tete and tete in rendu.ouverts():
        return controle(ESSAI, NON_FAIT, "aperçu de cette version ouvert, essai non confirmé", "essai non confirmé")
    # Là où le projet ne fait pas valider ses PR, aucun geste ne dirait « essayée » : le manque n'est pas une réserve de plus à chaque PR.
    return controle(ESSAI, NON_FAIT, "aucun essai noté", "pas essayée" if ajustes.valeur("pr.validation") else "")


def _a_la_main(pr):
    """Un contrôle par geste demandé ; le manque se dit une seule fois, avec leur nombre."""
    vus, out = a_la_main.etats(pr["number"], pr.get("headRefOid") or ""), []
    manquent = sum(not x["fait"] for x in vus)
    for x in vus:
        ou = f" ({', '.join(x['composants'])})" if x.get("composants") else ""
        dit = "tu l'as fait sur cette version" if x["fait"] else "fait sur une version d'avant, le code a changé depuis" if x["avant"] else "à faire à la main"
        premier = not x["fait"] and not any(c.get("reserve") for c in out)
        out.append(controle(x["cle"], REUSSI if x["fait"] else NON_FAIT, dit + ou, f"{nombre(manquent, 'contrôle')} à la main" if premier else "", x["nom"]))
    return out


def de(pr):
    """[{cle, nom, etat, dit, reserve?}] de cette PR, dans l'ordre où ils se font ; vide si la tâche n'en a pas."""
    if not pr:
        return []
    demande = points.review_request(pr["number"]) if pr["state"] == "OPEN" else None
    return [*_ci(pr), *_relecture(pr, points.review_of(pr), demande), _essai(pr), *_a_la_main(pr)]


def reserves(liste, sauf=()):
    """Ce qui manque, en trois mots chacun ; `sauf` : les contrôles que la phrase d'à côté dit déjà."""
    return [c["reserve"] for c in liste if c.get("reserve") and c["cle"] not in sauf]


def en_mots(liste, sauf=()):
    """« réserves : pas relue, pas essayée », ou « » : là où il n'y a qu'une ligne (Discord)."""
    manque = reserves(liste, sauf)
    return f"{'réserves' if len(manque) > 1 else 'réserve'} : {', '.join(manque)}" if manque else ""

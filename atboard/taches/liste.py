"""Les tâches : les montrer, dire ce que chacune change, et si ça se voit."""

import argparse
import json

from atboard.apercu import etat, ouverts
from atboard.pr import acquis, github, regles, rendu
from atboard.socle import commun, depot, reglages, systeme
from atboard.taches import finies, nommer, registre, trouver, worktrees


def task_rows():
    procs = systeme.processes()[0]
    servis = ouverts.prets() if ouverts.ecrits() else {etat.apercu_target()}
    rows = []
    for wt in depot.worktrees():
        path, branch = wt["chemin"], wt["branche"]
        reg = registre.reg_read(wt["nom"])
        dirty = worktrees.dirty_files(path)
        ahead = depot.git("rev-list", "--count", f"{reglages.ORIGINE}..HEAD", cwd=path, check=False) or "?"
        head = depot.git("rev-parse", "HEAD", cwd=path, check=False)
        pr = github.prs().get(branch) if branch else None
        row = {
            "nom": wt["nom"], "chemin": path, "branche": branch, "compte": reg.get("compte"),
            "consigne": reg.get("titre") or reg.get("consigne"), "cree": reg.get("cree"),
            "session": systeme.session_alive(path, procs), "modifies": len(dirty),
            "commits": ahead, "apercu": bool(head) and head in servis,
        }  # fmt: skip
        if finie := finies.preuve(wt, acquis.connues(github.prs().values())):
            row["finie"] = finie["par"]
        if pr:
            row.update({"pr": pr["number"], "pr_etat": pr["state"], "brouillon": pr["isDraft"], "url": pr["url"],
                        "titre": reg.get("titre") or pr["title"], "ci": regles.ci_summary(pr), "relecture": regles.review_summary(pr),
                        "risque": regles.risk_of(pr)})  # fmt: skip
            if pr["state"] == "OPEN" and not pr["isDraft"]:
                row["a_faire"] = rendu.a_faire(pr)
        rows.append(row)
    return rows


def cmd_taches(argv):
    rows = task_rows()
    if "--json" in argv:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    if not rows:
        print(f"Aucune tâche en cours (aucun worktree dans {reglages.WT_ROOT}).")
        return 0
    for r in rows:
        bits = ["session active" if r["session"] else "session arrêtée"]
        if r.get("pr"):
            etat = {"OPEN": "brouillon" if r["brouillon"] else "ouverte", "MERGED": "fusionnée", "CLOSED": "fermée"}[r["pr_etat"]]
            bits.append(f"PR #{r['pr']} {etat}")
            if r["pr_etat"] == "OPEN":
                bits += [x for x in (r["ci"], r["relecture"], f"risque {r['risque']}" if r["risque"] else "") if x]
        else:
            bits.append(r.get("finie") or f"{r['commits']} commit(s), pas de PR")
        if r["modifies"]:
            bits.append(f"{r['modifies']} fichier(s) non commité(s)")
        if r["apercu"]:
            bits.append(f"en aperçu ({reglages.HOTE})")
        who = f" ({r['compte']})" if r.get("compte") else ""
        print(f"• {r['nom']}{who} — " + " · ".join(bits))
        if r.get("titre"):
            print(f"    {r['titre']} — {r['url']}")
        elif r.get("consigne"):
            print(f"    {r['consigne'][:120]}")
    return 0


def cmd_decrire(argv):
    """Le titre se pose une fois : une carte qui change de nom en route ne se retrouve plus. La description, elle, suit le travail."""
    p = argparse.ArgumentParser(prog=commun.nommer("atboard decrire"))
    p.add_argument("mots", nargs="*", metavar="titre, description")
    p.add_argument("--titre", help="renommer : seulement si le propriétaire le demande")
    p.add_argument("--tache")
    a = p.parse_args(argv)
    if len(a.mots) > (1 if a.titre else 2) or not (a.mots or a.titre):
        p.error("un titre et une description, ou la description seule quand la tâche a déjà son titre")
    wt = trouver.task_here(a.tache)
    pose, mots = registre.reg_read(wt["nom"]).get("titre"), [" ".join(x.split()) for x in a.mots]
    propose = " ".join(a.titre.split()) if a.titre else mots.pop(0) if len(mots) == 2 or not pose else ""
    titre, description = pose if pose and not a.titre else propose, mots[0] if mots else ""
    if titre != pose and not nommer.TITRE[0] <= len(titre) <= nommer.TITRE[1] or len(description) > 300:
        commun.die(f"titre de {nommer.TITRE[0]} à {nommer.TITRE[1]} caractères, description de 300 au plus.")
    registre.reg_write(wt["nom"], {"nom": wt["nom"], "titre": titre, **({"description": description} if description else {})})
    print(f"« {wt['nom']} » : {titre}" + (f"\nElle garde ce titre, donné une fois pour toutes ; « {propose} » n'est pas retenu." if propose and propose != titre else ""))
    return 0


def cmd_se_voit(argv):
    """`atboard se-voit non "<raison>"` : l'aperçu n'est plus conseillé au propriétaire. `oui` reprend cette déclaration."""
    p = argparse.ArgumentParser(prog=commun.nommer("atboard se-voit"))
    p.add_argument("reponse", choices=("oui", "non"))
    p.add_argument("raison", nargs="?")
    p.add_argument("--tache")
    a = p.parse_args(argv)
    raison = " ".join((a.raison or "").split()).rstrip(".")
    if a.reponse == "non" and not 12 <= len(raison) <= 140:
        commun.die(f'dis pourquoi rien ne se voit, en une phrase de 12 à 140 caractères : {reglages.NOM} se-voit non "calcul déplacé dans un worker".')
    raison = raison[:1].lower() + raison[1:] if raison[1:2].islower() else raison  # la page l'écrit après « Non, »
    wt = trouver.task_here(a.tache)
    commit = depot.git("rev-parse", "HEAD", cwd=wt["chemin"])
    if a.reponse == "oui":
        rendu.declarer(commit, "")
        print(f"{commit[:8]} : ça se voit, l'aperçu est conseillé.")
        return 0
    en_cours = [f for demande in (("diff", "--name-only", "HEAD"), ("ls-files", "--others", "--exclude-standard"))
                for f in depot.git(*demande, cwd=wt["chemin"]).splitlines() if regles.du_site(f)]  # fmt: skip
    if en_cours:
        commun.die(f"commite d'abord : la déclaration vaut pour un commit, et {en_cours[0]} n'y est pas.")
    if not rendu.site_change(commit):
        print("Rien du site ne change (hors commentaires, tests et documentation) : l'aperçu n'est pas conseillé, rien à déclarer.")
        return 0
    vues = rendu.montre(wt["branche"])
    if vues:
        commun.die(f"tes captures montrent un changement : « {' », « '.join(vues)} ». Ça se voit, ou la vue est à refaire ({reglages.NOM} capture).")
    rendu.declarer(commit, raison)
    print(f"{commit[:8]}, se voit : non, {raison}.\nÀ refaire si du code du site change ensuite, ou après un rebase.")
    return 0

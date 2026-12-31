"""Une livraison ordinaire, de la confirmation à la production, sans agent. À changer pour ton projet : les réglages, puis `construire` et `repond`.

    DOSSIER/versions/<commit>/   une version construite, prête à servir
    DOSSIER/actuelle             un lien vers celle qui tourne : le changer, c'est livrer ; le remettre, c'est revenir en arrière

Le service de la page appelle `preparer` puis `basculer`, qui rendent la main tout de suite : le travail se fait dans une unité à part, que
rien n'arrête si la page redémarre. Chaque étape finit par `registre.noter` : c'est ce que la page montre."""

import os
import subprocess
import time
import urllib.request

from atboard.livraison import registre
from atboard.socle import reglages

DOSSIER = "/var/lib/mon-projet"
COMPOSANT = "site"
CONTROLES = {"tests": ["make", "test"]}  # nom → commande, lancée dans la version construite
RELANCER = ["systemctl", "reload", "mon-projet.service"]
ADRESSE = "http://127.0.0.1:8080/"  # ce qui doit répondre 200 après la bascule


def completer(donnees):
    """Le point « donnees » : la production elle-même dit ce qui tourne, à l'instant (`vu`). Un commit que tu ne sais pas, ne le mets pas : la page
    dira « contenu inconnu », jamais une liste fausse."""
    commit = actuelle()
    if commit:
        donnees["livraisons"] = [{"composant": COMPOSANT, "version": version(commit), "sha": commit[:12], "livre": commit, "date": int(os.lstat(f"{DOSSIER}/actuelle").st_mtime), "vu": int(time.time())}]


def actuelle():
    try:
        return os.path.basename(os.readlink(f"{DOSSIER}/actuelle"))
    except OSError:
        return None


def version(commit):
    try:
        with open(f"{DOSSIER}/versions/{commit}/VERSION", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return commit[:7]


def preparer(livraison):
    """Le propriétaire a confirmé ce qui part. Rien n'est livré ici."""
    lancer("construire", livraison["commit"])
    return "Construction lancée."


def basculer(livraison):
    """Le propriétaire a donné son accord, sur la page. Une exception ici veut dire que rien n'est parti."""
    lancer("basculer", livraison["commit"])
    return "Bascule lancée."


def lancer(etape, commit):
    subprocess.run(["systemd-run", "--quiet", "--collect", "--unit=mon-projet-livraison", f"--setenv=ATBOARD_CONFIG={reglages.CONFIG}", reglages.ATBOARD, "etape-livraison", etape, commit], check=True, timeout=20)


def cmd_etape(argv):
    etape, commit = argv
    try:
        {"construire": construire, "basculer": mettre_en_service}[etape](commit)
    except Exception as exc:  # noqa: BLE001  quoi qu'il arrive, la page l'apprend
        registre.noter(commit, registre.ECHOUEE, [COMPOSANT], message=f"{etape} : {exc}", intacte=actuelle() != commit)
        return 1
    return 0


def construire(commit):
    dossier, controles = f"{DOSSIER}/versions/{commit}", []
    os.makedirs(dossier, exist_ok=True)
    archive = subprocess.run(["git", "archive", commit], cwd=reglages.MAIN, check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", dossier], input=archive, check=True)
    for nom, commande in CONTROLES.items():
        fait = subprocess.run(commande, cwd=dossier, capture_output=True, text=True)
        controles.append((nom, fait.returncode == 0, f"code {fait.returncode}" if fait.returncode else ""))
    if all(ok for _, ok, _ in controles):
        registre.noter(commit, registre.ACCORD, [COMPOSANT], controles=controles)  # prête : la page demande l'accord
    else:
        registre.noter(commit, registre.ECHOUEE, [COMPOSANT], controles=controles, message="un contrôle échoue")


def mettre_en_service(commit):
    avant = actuelle()
    panne = servir(commit)
    if not panne:
        registre.noter(commit, registre.REUSSIE, [COMPOSANT], version=version(commit), controles=[("santé", True, "")])
    elif avant:
        encore = servir(avant)
        etat, suite = (registre.ECHOUEE, f"et la version d'avant non plus ({encore})") if encore else (registre.RETOUR, "la version d'avant est revenue")
        registre.noter(commit, etat, [COMPOSANT], vers="" if encore else avant, controles=[("santé", False, panne)], message=f"la production n'a pas suivi, {suite}")
    else:
        raise RuntimeError(f"la production n'a pas suivi ({panne}), et aucune version d'avant n'est connue")


def servir(commit):
    """Met ce commit en service, et regarde si la production répond. Ce qui n'a pas marché ; vide : tout va bien."""
    os.symlink(f"versions/{commit}", f"{DOSSIER}/actuelle.neuf")
    os.replace(f"{DOSSIER}/actuelle.neuf", f"{DOSSIER}/actuelle")  # d'un seul coup : jamais un instant sans version
    try:
        subprocess.run(RELANCER, check=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:  # une relance refusée se défait comme une panne
        return f"relance : {type(exc).__name__}"
    return "" if repond() else "pas de réponse"


def repond():
    for _ in range(10):
        try:
            with urllib.request.urlopen(ADRESSE, timeout=5) as r:
                if r.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(1)
    return False

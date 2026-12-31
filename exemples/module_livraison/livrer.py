"""Une livraison ordinaire, de la confirmation à la production, sans agent. À changer pour ton projet : les réglages, puis `construire` et `repond`.

    DOSSIER/versions/<commit>/   une version construite, prête à servir ; son fichier EMPREINTE dit exactement ce qu'elle contient
    DOSSIER/actuelle             un lien vers celle qui tourne : le changer, c'est livrer ; le remettre, c'est revenir en arrière

Le service de la page appelle `preparer` puis `basculer`, et `revenir` quand le propriétaire veut retrouver la version d'avant. Ils rendent la main tout de
suite : le travail se fait dans une unité à part, que rien n'arrête si la page redémarre. Chaque étape finit par `registre.noter` : c'est ce que la page
montre. Ce qu'écrivent les commandes va au journal de la livraison (`journal.suivre`), que le propriétaire suit depuis la page : aucune ne doit y écrire un
secret, car le masque de l'outil ne les reconnaît pas tous."""

import hashlib
import os
import subprocess
import time
import urllib.request

from atboard.livraison import journal, registre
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


def dit(commit, nom):
    try:
        with open(f"{DOSSIER}/versions/{commit}/{nom}", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def version(commit):
    return dit(commit, "VERSION") or commit[:7]


def preparer(livraison):
    """Le propriétaire a confirmé ce qui part. Rien n'est livré ici."""
    lancer("construire", livraison)
    return "Construction lancée."


def basculer(livraison):
    """Le propriétaire a donné son accord, sur la page. Une exception ici veut dire que rien n'est parti."""
    lancer("basculer", livraison)
    return "Bascule lancée."


def revenir(livraison):
    """Le propriétaire veut retrouver cette version, et vient de donner son accord. Une exception ici veut dire que rien n'a bougé : la page la montre."""
    if not os.path.isdir(f"{DOSSIER}/versions/{livraison['commit']}"):
        raise RuntimeError(f"la version {livraison['version'] or livraison['commit'][:7]} n'est plus sur cette machine")
    lancer("revenir", livraison)
    return "Retour lancé."


def lancer(etape, livraison):
    subprocess.run(["systemd-run", "--quiet", "--collect", "--unit=mon-projet-livraison", f"--setenv=ATBOARD_CONFIG={reglages.CONFIG}", reglages.ATBOARD, "etape-livraison", etape, livraison["commit"], livraison["id"]], check=True, timeout=20)


def cmd_etape(argv):
    etape, commit, ident = argv
    try:
        {"construire": construire, "basculer": mettre_en_service, "revenir": mettre_en_service}[etape](commit, ident)
    except Exception as exc:  # noqa: BLE001  quoi qu'il arrive, la page l'apprend
        registre.noter(commit, registre.ECHOUEE, [COMPOSANT], message=f"{etape} : {exc}", intacte=actuelle() != commit, ident_=ident)
        return 1
    return 0


def construire(commit, ident):
    dossier, controles = f"{DOSSIER}/versions/{commit}", []
    journal.etape(ident, "Construction")
    os.makedirs(dossier, exist_ok=True)
    archive = subprocess.run(["git", "archive", commit], cwd=reglages.MAIN, check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", dossier], input=archive, check=True)
    with open(f"{dossier}/EMPREINTE", "w", encoding="utf-8") as f:
        f.write(f"sha256:{hashlib.sha256(archive).hexdigest()}")
    journal.ecrire(ident, f"{len(archive) // 1024} ko, {dit(commit, 'EMPREINTE')}")
    for nom, commande in CONTROLES.items():
        code = journal.suivre(ident, commande, titre=f"Contrôle : {nom}", cwd=dossier)
        controles.append((nom, code == 0, f"code {code}" if code else ""))
    if all(ok for _, ok, _ in controles):
        registre.noter(commit, registre.ACCORD, [COMPOSANT], controles=controles, ident_=ident)  # prête : la page demande l'accord
    else:
        registre.noter(commit, registre.ECHOUEE, [COMPOSANT], controles=controles, message="un contrôle échoue", ident_=ident)


def mettre_en_service(commit, ident):
    """Une version neuve, ou celle d'avant : le même geste. Si la production ne suit pas, celle qui tournait revient."""
    avant = actuelle()
    panne = servir(commit, ident)
    if not panne:
        registre.noter(commit, registre.REUSSIE, [COMPOSANT], version=version(commit), identite=dit(commit, "EMPREINTE"), controles=[("santé", True, "")], ident_=ident)
    elif avant and avant != commit:
        encore = servir(avant, ident)
        suite = f"et celle qui tournait non plus ({encore})" if encore else "celle qui tournait est revenue"
        note = {"etat": registre.ECHOUEE} if encore else {"etat": registre.RETOUR, "vers": avant, "version": version(avant), "identite": dit(avant, "EMPREINTE")}
        registre.noter(commit, composants=[COMPOSANT], controles=[("santé", False, panne)], message=f"la production n'a pas suivi, {suite}", ident_=ident, **note)
    else:
        raise RuntimeError(f"la production n'a pas suivi ({panne}), et aucune autre version n'est connue")


def servir(commit, ident):
    """Met ce commit en service, et regarde si la production répond. Ce qui n'a pas marché ; vide : tout va bien."""
    journal.etape(ident, f"Mise en service de {version(commit)}")
    os.symlink(f"versions/{commit}", f"{DOSSIER}/actuelle.neuf")
    os.replace(f"{DOSSIER}/actuelle.neuf", f"{DOSSIER}/actuelle")  # d'un seul coup : jamais un instant sans version
    try:
        panne = f"relance : code {code}" if (code := journal.suivre(ident, RELANCER, timeout=60)) else "" if repond() else "pas de réponse"
    except (OSError, subprocess.SubprocessError) as exc:  # une relance refusée se défait comme une panne
        panne = f"relance : {type(exc).__name__}"
    journal.ecrire(ident, panne or "La production répond.")
    return panne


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

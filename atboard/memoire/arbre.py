"""Le dépôt tel que git l'a enregistré, à un commit : ses fichiers, ce qu'ils contiennent, leur histoire.

Rien n'est lu sur le disque. Un chemin n'est jamais ouvert : c'est un nom qu'on cherche dans la liste que rend git, d'où l'on tire un numéro
d'objet. « .. », un chemin absolu ou un lien symbolique ne mènent donc nulle part, et un lien symbolique n'est pas un fichier d'ici."""

import re
import subprocess
import tempfile
from typing import NamedTuple

from atboard.socle import depot, reglages

ORDINAIRES = ("100644", "100755")
HISTOIRE = 30  # les derniers commits d'un fichier
DIFFERENCE = 3000  # les lignes d'une comparaison, au plus
PASSAGES = 400  # les morceaux d'une note dont on dit l'origine
PATIENCE = 20  # secondes : l'histoire est un plus, la page n'attend pas une minute après elle
LOT = 300  # les chemins demandés à git d'un coup
RIEN = "0" * 40
SHA = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


class Fichier(NamedTuple):
    chemin: str
    blob: str


class Change(NamedTuple):
    chemin: str
    avant: str  # l'objet d'avant ; vide : le fichier n'existait pas
    apres: str  # celui d'après ; vide : il est retiré


def _git(*args, timeout=60):
    """Un chemin y est un nom, jamais un motif : `*` ou `:(…)` ne valent rien de plus qu'une lettre."""
    return depot.brut("--literal-pathspecs", *args, timeout=timeout)


def _ou(dossiers):
    return [] if "." in dossiers else ["--", *dossiers]


def tete():
    """Le commit de la branche principale, telle que GitHub l'a ; sans lui, celle d'ici."""
    for ref in (f"refs/remotes/{reglages.ORIGINE}", f"refs/heads/{reglages.BRANCHE}"):
        sha = depot.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False, timeout=10)
        if SHA.fullmatch(sha):
            return sha
    raise RuntimeError(f"la branche {reglages.BRANCHE} est introuvable dans le dépôt")


def fichiers(commit):
    """([les fichiers ordinaires], {tous les chemins, dossiers et liens symboliques compris})."""
    ordinaires, presents = [], set()
    for ligne in _git("ls-tree", "-r", "-z", "--full-tree", commit).split("\0"):
        objet, _, chemin = ligne.partition("\t")
        if not chemin:
            continue
        mode, _, blob = objet.split()
        if mode in ORDINAIRES:
            ordinaires.append(Fichier(chemin, blob))
        presents.add(chemin)
        dossier = chemin.rpartition("/")[0]
        while dossier and dossier not in presents:
            presents.add(dossier)
            dossier = dossier.rpartition("/")[0]
    return ordinaires, presents


def _objets(option, blobs):
    done = subprocess.run(["git", "cat-file", option], input="".join(f"{b}\n" for b in blobs).encode(), cwd=reglages.MAIN, capture_output=True, timeout=60)
    if done.returncode:
        raise RuntimeError(f"git cat-file → {done.returncode} : {done.stderr.decode(errors='replace').strip()[-300:]}")
    return done.stdout


def tailles(blobs):
    """{objet: ses octets}."""
    lus = (ligne.split() for ligne in _objets("--batch-check", blobs).decode().splitlines()) if blobs else ()
    return {mots[0]: int(mots[2]) for mots in lus if len(mots) == 3 and mots[1] == "blob"}


def lire(blobs):
    """{objet: ses octets}. À qui appelle de borner ce qu'il demande (`tailles`)."""
    sortie, out, ou = _objets("--batch", blobs) if blobs else b"", {}, 0
    while ou < len(sortie):
        fin = sortie.index(b"\n", ou)
        mots = sortie[ou:fin].split()
        ou = fin + 1
        if len(mots) == 3:  # sinon « <objet> missing » : rien ne suit
            out[mots[0].decode()] = sortie[ou:ou + int(mots[2])]
            ou += int(mots[2]) + 1
    return out


def dates(commit, dossiers, depuis=""):
    """{chemin: la date du dernier commit qui l'a touché}, dans ces dossiers ; `depuis` : seulement après ce commit."""
    out = {}
    for morceau in _git("log", "-z", "--name-only", "--no-renames", "--format=%x1e%ct", f"{depuis}..{commit}" if depuis else commit, *_ou(dossiers), timeout=PATIENCE).split("\x1e")[1:]:
        date, *chemins = morceau.split("\0")
        for chemin in chemins:
            if chemin := chemin.lstrip("\n"):
                out.setdefault(chemin, int(date))
    return out


def histoire(commit, chemin):
    """Les derniers commits de ce fichier, sous ses noms d'avant aussi."""
    out = []
    for morceau in _git("log", "-z", "--follow", f"-{HISTOIRE}", "--format=%H%x1f%ct%x1f%an%x1f%s", commit, "--", chemin, timeout=PATIENCE).split("\0"):
        if morceau.count("\x1f") >= 3:
            sha, date, auteur, sujet = morceau.strip("\n").split("\x1f", 3)
            out.append({"sha": sha, "date": int(date), "auteur": auteur, "sujet": sujet})
    return out


def disparus(commit, chemins, depuis=""):
    """Ceux de ces chemins, fichiers ou dossiers, qu'un commit a retirés un jour. Un chemin qui n'a jamais existé (un exemple, le nom d'une
    branche) n'en est pas."""
    chemins, out = sorted(set(chemins)), set()
    for i in range(0, len(chemins), LOT):
        lot = chemins[i:i + LOT]
        partis = set()
        for retire in _git("log", "-z", "--diff-filter=D", "--no-renames", "--name-only", "--format=", f"{depuis}..{commit}" if depuis else commit, "--", *lot, timeout=PATIENCE).split("\0"):
            nom = retire.strip("\n")
            while nom and nom not in partis:
                partis.add(nom)
                nom = nom.rpartition("/")[0]
        out |= partis & set(lot)
    return out


def descend(ancien, recent):
    return depot.est_ancetre(ancien, recent)


def changements(commit, branche, dossiers):
    """Ce que `branche` change depuis qu'elle a quitté `commit`, dans ces dossiers : des fichiers ordinaires seulement."""
    base = depot.git("merge-base", commit, branche, check=False, timeout=20)
    if not SHA.fullmatch(base):  # deux histoires sans rien en commun
        return []
    out, champs = [], _git("diff", "--raw", "-z", "--no-renames", "--no-ext-diff", "--abbrev=64", base, branche, *_ou(dossiers)).split("\0")
    for entete, chemin in zip(champs[::2], champs[1::2]):
        mode_avant, mode_apres, avant, apres, _ = entete.lstrip(":").split()
        avant, apres = avant if mode_avant in ORDINAIRES else "", apres if mode_apres in ORDINAIRES else ""
        if avant != apres:
            out.append(Change(chemin, avant, apres))
    return out


def comparer(avant, apres):
    """([(signe, texte)], coupé ?) de ces octets à ceux-là : « + », « - », « » (inchangé) ; « @ » : des lignes inchangées ont été sautées.
    Hors du dépôt, dans un dossier passager : comparer n'y écrit rien. En octets jusqu'au bout : un retour chariot au milieu d'une ligne ne
    la coupe pas en deux, dont une moitié ne se verrait pas."""
    with tempfile.TemporaryDirectory() as ici:
        for nom, octets in (("avant", avant), ("apres", apres)):
            with open(f"{ici}/{nom}", "wb") as f:
                f.write(octets)
        fait = subprocess.run(["git", "diff", "--no-index", "--text", "--no-color", "--no-ext-diff", "--no-textconv", "-U3", "--", "avant", "apres"], cwd=ici, capture_output=True, timeout=PATIENCE)
    if fait.returncode not in (0, 1):
        raise RuntimeError(f"git diff → {fait.returncode} : {fait.stderr.decode(errors='replace').strip()[-300:]}")
    lignes = fait.stdout.decode(errors="replace").split("\n")
    debut = next((i for i, ligne in enumerate(lignes) if ligne.startswith("@@")), len(lignes))
    out = [("@", "") if ligne.startswith("@@") else (ligne[0].strip(), ligne[1:].removesuffix("\r")) for ligne in lignes[debut:] if ligne[:1] in ("@", "+", "-", " ")]
    return out[1:DIFFERENCE], len(out) > DIFFERENCE


def passages(commit, chemin):
    """[{sha, date, sujet, texte}] : cette note en morceaux, chacun avec le commit qui l'a écrit ; un déplacement ou un retrait n'écrit rien."""
    fait = subprocess.run(["git", "blame", "--porcelain", "-w", "-M", commit, "--", chemin], cwd=reglages.MAIN, capture_output=True, timeout=PATIENCE)
    if fait.returncode:
        raise RuntimeError(f"git blame → {fait.returncode} : {fait.stderr.decode(errors='replace').strip()[-300:]}")
    commits, out, sha = {}, [], ""
    for ligne in fait.stdout.split(b"\n"):  # le texte d'une ligne suit une tabulation : rien de ce qu'il contient ne passe pour un en-tête
        dit = ligne.decode(errors="replace")
        if dit.startswith("\t"):
            texte = dit[1:].removesuffix("\r")
            if out and (out[-1]["sha"] == sha or not texte.strip()):
                out[-1]["texte"] += f"\n{texte}"
            elif texte.strip():
                out.append({"sha": sha, "texte": texte})
        elif SHA.fullmatch(cle := dit.partition(" ")[0]):
            sha = cle
        elif cle in ("committer-time", "summary"):
            commits.setdefault(sha, {})[cle] = dit[len(cle) + 1:]
    return [{**x, "texte": x["texte"].rstrip(), "date": int(commits[x["sha"]].get("committer-time") or 0), "sujet": commits[x["sha"]].get("summary", "")} for x in out[:PASSAGES]]


def arrivee(sha, commit):
    """Le commit de la branche principale qui y a amené celui-ci : lui-même, ou la fusion de sa branche."""
    droite = [ligne.split() for ligne in _git("rev-list", "--first-parent", "--parents", f"{sha}..{commit}", timeout=PATIENCE).splitlines()]
    if not droite or droite[-1][1:2] == [sha]:
        return sha
    menent = set(_git("rev-list", "--ancestry-path", f"{sha}..{commit}", timeout=PATIENCE).split())
    return next((ligne[0] for ligne in reversed(droite) if ligne[0] in menent), sha)

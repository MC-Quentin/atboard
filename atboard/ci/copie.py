"""Une copie propre d'un commit, exactement celui-là, prête à partir dans l'enveloppe.

Un dépôt neuf, qui ne connaît que ce commit et ne sait pas d'où il vient : ni remote, ni jeton, ni crochet, ni réglage de git de qui que ce
soit. Jamais le worktree d'une tâche. `git archive` ne conviendrait pas : il laisse de côté ce que `.gitattributes` lui dit d'ignorer, et des
tests ont besoin d'un dépôt. Ni sous-modules, ni fichiers de Git LFS : leur contenu n'est pas dans le commit."""

import contextlib
import os
import shutil
import tarfile
import tempfile
import urllib.parse

from atboard.socle import commun, reglages


def _env(dossier):
    """git, sans les réglages de ce compte ni de la machine : rien de ce qu'ils lanceraient (filtre, crochet) ne tourne ici."""
    propre = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return {**propre, "GIT_CONFIG_GLOBAL": f"{dossier}/gitconfig", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}


@contextlib.contextmanager
def de(commit):
    """Le dossier de cette copie, le temps de l'envoyer. RuntimeError : le dépôt n'a pas ce commit."""
    dossier = tempfile.mkdtemp(prefix=f"{reglages.PREFIXE}-tests-", dir=reglages.RELECTURE_TMP)
    try:
        projet, env = f"{dossier}/projet", _env(dossier)
        with open(f"{dossier}/gitconfig", "w", encoding="utf-8") as f:
            f.write("[safe]\n\tdirectory = *\n[advice]\n\tdetachedHead = false\n")  # le dépôt principal peut être à un autre compte
        git = lambda *args: commun.run(["git", *args], cwd=dossier, env=env, timeout=300)  # noqa: E731
        git("init", "-q", "--template=", projet)
        git("-C", projet, "fetch", "-q", "--depth=1", "--no-tags", f"file://{urllib.parse.quote(reglages.MAIN)}", commit)
        git("-C", projet, "checkout", "-q", "--detach", commit)
        os.unlink(f"{projet}/.git/FETCH_HEAD")  # il dit d'où la copie vient
        yield projet
    finally:
        shutil.rmtree(dossier, ignore_errors=True)


def envoyer(projet, sortie):
    """Cette copie en tar, sur l'entrée de l'enveloppe. Les propriétaires n'y sont pas : elle n'a qu'un compte."""
    def anonyme(x):
        x.uid = x.gid = 0
        x.uname = x.gname = ""
        return x

    with tarfile.open(fileobj=sortie, mode="w|") as archive:
        archive.add(projet, arcname=".", filter=anonyme)

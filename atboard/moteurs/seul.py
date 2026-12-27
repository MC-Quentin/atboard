"""Une demande, une réponse : le programme d'un compte lancé une fois, en lecture, sans conversation qui reste.

C'est ainsi que l'outil se sert lui-même d'un agent : relire une PR ou une nuit de commits (relecture/), rédiger le point quotidien
(discord/brief.py). N'importe quel compte de l'installation sait y répondre. Chaque programme a sa façon d'être tenu en lecture : un
bac à sable pour Codex ; une liste d'outils permis pour Claude Code, Antigravity et Vibe ; celui d'un connecteur déclaré la tient de
sa ligne `relire`."""

import json
import subprocess
import tempfile
from typing import NamedTuple

from atboard.moteurs import declare, faits, vibe
from atboard.socle import comptes, connecteurs, reglages, systeme

DELAI = 1800  # s
LECTURE = ("Read", "Grep", "Glob", "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)", "Bash(rg:*)")  # ce que Claude Code fait sans demander
# Sans terminal, Antigravity refuse ce qu'il faudrait autoriser : tout ce qui n'est pas ici.
LECTURE_AGY = {"permissions": {"allow": ["read_file(*)", "command(git diff)", "command(git log)", "command(git show)", "command(rg)"], "deny": ["write_file(*)"]}}
RIEN_AGY = {"permissions": {"allow": [], "deny": ["write_file(*)", "command(*)"]}}
SAIT_LIRE_GIT = (connecteurs.CLAUDE, connecteurs.CHATGPT, connecteurs.GEMINI)  # tenus en lecture, ils gardent `git diff` ; aux autres, le diff se donne


class Reponse(NamedTuple):
    code: int
    texte: str = ""  # ce qu'il a répondu
    objet: object = None  # sa réponse à la forme demandée, quand son programme la rend à part
    erreur: str = ""  # ce qu'il dit de son échec
    plainte: str = ""  # ce qu'il a écrit sur sa sortie d'erreur, et le reste s'il a échoué : un quota épuisé s'y lit
    jetons: list = []  # ce qu'en garde le journal des automatismes (discord/journal.py)
    modeles: dict | None = None
    cout: float | None = None


class Demande(NamedTuple):
    compte: str
    dossier: str
    texte: str
    schema: dict | None
    outils: bool
    modele: str
    delai: int


def _lancer(commande, d, env, entree=None):
    options = {"input": entree} if entree is not None else {"stdin": subprocess.DEVNULL}
    return subprocess.run(commande, cwd=d.dossier, capture_output=True, text=True, errors="replace", timeout=d.delai, env=env, **options)


def _objet(texte):
    try:
        lu = json.loads(texte)
    except ValueError:
        return {}
    return lu if isinstance(lu, dict) else {}


def _claude(programme, d):
    outils = ["--tools", "Read,Grep,Glob,Bash", "--allowedTools", *LECTURE] if d.outils else ["--tools", ""]
    r = _lancer([programme, "-p", *(["--model", d.modele] if d.modele else []), "--output-format", "json", *(["--json-schema", json.dumps(d.schema)] if d.schema else []),
                 *outils, "--strict-mcp-config", "--no-session-persistence"], d, systeme.claude_env(d.compte), d.texte)  # fmt: skip
    dit = _objet(r.stdout)
    u, dite = dit.get("usage") or {}, str(dit.get("result") or "").strip()
    jetons = {"input_tokens": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0), "cached_input_tokens": u.get("cache_read_input_tokens", 0),
              "output_tokens": u.get("output_tokens", 0), "cout_usd": dit.get("total_cost_usd"), "modeles": dit.get("modelUsage")}  # fmt: skip
    rate = dit.get("is_error") or not dit
    return Reponse(r.returncode, "" if rate else dite, dit.get("structured_output"), (dite or r.stderr.strip() or r.stdout.strip())[-300:] if rate else "",
                   f"{r.stdout}\n{r.stderr}" if rate or r.returncode else r.stderr, [jetons], dit.get("modelUsage"), dit.get("total_cost_usd"))  # fmt: skip


def _codex(programme, d):
    with tempfile.TemporaryDirectory(prefix=f"{reglages.PREFIXE}-reponse-") as tmp:
        forme, rendu = f"{tmp}/schema.json", f"{tmp}/reponse"
        if d.schema:
            with open(forme, "w", encoding="utf-8") as f:
                json.dump(d.schema, f)
        r = _lancer([programme, "exec", "--json", "--sandbox", "read-only", "--ephemeral", "-C", d.dossier, *([] if d.outils else ["--skip-git-repo-check"]),
                     *(["-m", d.modele] if d.modele else []), *(["--output-schema", forme] if d.schema else []), "-o", rendu, d.texte],
                    # S'il exporte ses métriques (OTLP), un lancement court donne ses totaux une fois : en « delta », ce qui les reçoit les additionne.
                    d, {**systeme.env_agent(d.compte), "OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE": "delta"})  # fmt: skip
        try:
            with open(rendu, encoding="utf-8", errors="replace") as f:
                texte = f.read().strip()
        except OSError:
            texte = ""
    jetons = [u for ligne in r.stdout.splitlines() if ligne.startswith("{") and '"usage"' in ligne and (u := _objet(ligne).get("usage"))]
    erreur = next((x for x in r.stderr.splitlines() if x.startswith("ERROR")), r.stderr.strip()[-300:]) if r.returncode or not texte else ""
    return Reponse(r.returncode, texte, _objet(texte) or None if d.schema else None, erreur[:300], f"{r.stdout}\n{r.stderr}" if erreur else r.stderr, jetons)


def _antigravity(programme, d):
    permis = LECTURE_AGY if d.outils else RIEN_AGY
    r = _lancer([programme, "-p", d.texte, "--output-format", "json", *(["--json-schema", json.dumps(d.schema)] if d.schema else []), *(["--model", d.modele] if d.modele else []),
                 "--settings", json.dumps(permis)], d, systeme.env_agent(d.compte))  # fmt: skip
    dit = _objet(r.stdout) or en_json(r.stdout) or {}
    u = dit.get("usage") if isinstance(dit.get("usage"), dict) else {}
    relus = faits.entier(u.get("cache_read_tokens"))
    jetons = {"input_tokens": max(0, faits.entier(u.get("input_tokens")) - relus), "cached_input_tokens": relus,
              "output_tokens": faits.entier(u.get("output_tokens")) + faits.entier(u.get("thinking_tokens"))}  # fmt: skip
    return Reponse(r.returncode, str(dit.get("response") or "").strip(), dit.get("structured_output"), str(dit.get("error") or ""), r.stderr, [jetons])


def _vibe(programme, d):
    """Ni bac à sable de lecture, ni schéma de réponse : seuls ses outils de lecture restent."""
    with tempfile.TemporaryDirectory(prefix=f"{reglages.PREFIXE}-reponse-") as sortie:
        r = _lancer([programme, "-p", d.texte, "--output", "streaming", "--output-dir", sortie, "--trust", "--workdir", d.dossier, *(["--model", d.modele] if d.modele else []),
                     "--enabled-tools", "read_file", "--enabled-tools", "grep"], d, systeme.env_agent(d.compte))  # fmt: skip
        lecture = vibe.Lecture(sortie)
        dits = [f for ligne in r.stdout.splitlines() for f in lecture.lire(ligne)] + lecture.finir(r.returncode, r.stderr)
    textes = [f.texte for f in dits if isinstance(f, faits.Texte)]
    usage = next((f for f in dits if isinstance(f, faits.Usage)), faits.Usage(0, 0, 0))
    erreur = next((f.texte for f in dits if isinstance(f, faits.Erreur)), "")
    return Reponse(r.returncode, textes[-1].strip() if textes else "", None, erreur, r.stderr, [{"input_tokens": usage.lus, "cached_input_tokens": usage.relus, "output_tokens": usage.ecrits}])


def _declare(programme, d):
    lignes = connecteurs.CONNECTEURS[comptes.connecteur(d.compte)].lignes
    if not lignes.relire:
        raise RuntimeError(f"le connecteur de {comptes.nom(d.compte)} n'a pas de ligne `relire` dans les réglages : il ne sait pas lire sans rien changer")
    arguments = connecteurs.arguments(lignes.relire, message=d.texte, modele=d.modele or comptes.defaut(d.compte)["modele"], effort=comptes.defaut(d.compte)["effort"], tache="lecture", dossier=d.dossier)
    r = _lancer([programme, *arguments], d, systeme.env_agent(d.compte))
    return Reponse(r.returncode, "\n".join(declare.propre(x) for x in r.stdout.splitlines()).strip(), None, "", r.stderr)


FACONS = {connecteurs.CLAUDE: _claude, connecteurs.CHATGPT: _codex, connecteurs.GEMINI: _antigravity, connecteurs.MISTRAL: _vibe}


def demander(compte, dossier, texte, schema=None, outils=True, modele="", delai=DELAI):
    """La `Reponse` de ce compte à cette demande, dans ce dossier. `schema` : la forme voulue (en JSON), que tous ne garantissent pas :
    à qui demande de la vérifier. Sans `outils`, il ne fait que répondre. RuntimeError si son programme n'est pas sur la machine ;
    OSError ou SubprocessError s'il ne se lance pas, ou dépasse `delai`."""
    voulu = comptes.connecteur(compte)
    programme = systeme.programme(voulu)
    if not programme:
        raise RuntimeError(f"{connecteurs.CONNECTEURS[voulu].agent} n'est pas installé sur cette machine")
    return FACONS.get(voulu, _declare)(programme, Demande(compte, dossier, texte, schema, outils, modele, delai))


def en_json(texte):
    """L'objet JSON d'une réponse, même entouré de mots ou d'un bloc de code ; None sans objet."""
    debut, fin = texte.find("{"), texte.rfind("}")
    try:
        return json.loads(texte[debut : fin + 1]) if 0 <= debut < fin else None
    except ValueError:
        return None

"""Tenir un agent en lecture seule le temps d'une conversation entière : une discussion (taches/discussions.py).

La consigne n'y suffit pas : c'est le programme qui doit l'empêcher d'écrire, et chacun a sa façon. Ce qu'elle vaut se dit dans la page :

    essayée     tentée pour de vrai ici, conversation reprise comprise : l'agent a voulu écrire, son programme ne l'a pas laissé faire
    annoncée    sa documentation le promet, personne ne l'a encore vérifié avec cet outil
    aucune      l'outil ne sait pas le tenir : ce compte n'ouvre pas de discussion

  Claude Code   aucun outil qui écrit ou lance une commande n'existe dans la session, ni aucun connecteur : il n'y a donc rien à autoriser par
                erreur. `mcp__*` est refusé en plus : un greffon peut ajouter un outil malgré `--strict-mcp-config` (vu avec 2.1.358)
  Codex         son bac à sable, que tient le noyau : les commandes lisent, rien ne s'écrit (vu avec 0.177.4, `resume` compris). Ses connecteurs
                tournent hors de ce bac à sable : ils sont retirés
  Vibe          seuls ses deux outils de lecture restent : `task`, qui confie à un sous-agent, s'en va avec les autres
  Antigravity   sans terminal, ce qui n'est pas permis d'avance est refusé : seule la lecture d'un fichier l'est
  déclaré       ses arguments sont ceux des réglages : rien n'y dit comment tenir une conversation entière en lecture

Un sous-agent ne sort pas de là non plus. Claude Code n'a plus l'outil qui en lance ; une compétence qui s'exécute à part (`context: fork`) n'y a
que les mêmes outils, ses commandes sont refusées. Ceux de Codex gardent le bac à sable de la conversation, reprise comprise, même quand leur rôle
réclame `danger-full-access` ou apporte un connecteur, qui ne démarre pas (les deux essayés pour de vrai le 31/12/2026). Ceux d'Antigravity ont les
droits de l'agent qui les lance, d'après sa documentation."""

from atboard.socle import comptes, connecteurs, reglages

SEULE = "lecture"  # à la place de l'autonomie du compte, dans une demande (tour.py)
ESSAYEE, ANNONCEE = "essayee", "annoncee"

OUTILS_CLAUDE = ("Read", "Grep", "Glob", "AskUserQuestion")
CODEX = ("--sandbox", "read-only", "-c", "mcp_servers={}", "-c", "features.apps=false", "-c", "features.plugins=false")
VIBE = ("--enabled-tools", "read_file", "--enabled-tools", "grep")
# Aucune commande, même de lecture : `git diff --output` écrit un fichier, `rg --pre` lance un programme. Une relecture (seul.py) les garde :
# elle se fait dans une copie jetable, une discussion regarde le vrai dépôt.
ANTIGRAVITY = {"permissions": {"allow": ["read_file(*)"], "deny": ["write_file(*)", "command(*)", "mcp(*)", "execute_url(*)"]}}

TENUES = {
    connecteurs.CLAUDE: (ESSAYEE, "Claude Code n'a ici que des outils de lecture"),
    connecteurs.CHATGPT: (ESSAYEE, "Codex tourne dans un bac à sable où rien ne s'écrit"),
    connecteurs.MISTRAL: (ANNONCEE, "Vibe n'a ici que ses outils de lecture"),
    connecteurs.GEMINI: (ANNONCEE, "Antigravity n'a ici que le droit de lire"),
}


def claude():
    """Les options de `claude`. Trois d'entre elles prennent tout ce qui les suit : la dernière d'ici n'en est pas une, la consigne n'y passe pas."""
    return ["--add-dir", reglages.MAIN, "--tools", ",".join(OUTILS_CLAUDE), "--disallowedTools", "mcp__*", "--strict-mcp-config"]


def de(compte):
    """{"tenue": essayee, annoncee ou « », "dit"} : ce qui empêche l'agent de ce compte d'écrire, et ce que ça vaut."""
    voulu = comptes.connecteur(compte)
    tenue, dit = TENUES.get(voulu, ("", f"Atboard ne sait pas tenir {connecteurs.CONNECTEURS[voulu].agent} en lecture seule"))
    return {"tenue": tenue, "dit": dit}


def refus(compte):
    """Pourquoi ce compte n'ouvre pas de discussion ; « » s'il le peut."""
    vue = de(compte)
    return "" if vue["tenue"] else f"{vue['dit']} : prends un autre compte pour discuter"

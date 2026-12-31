"""Ce que Claude Code demande, tel que la page le montre : tout ce qui serait lancé ou écrit, rien de résumé ni de coupé."""

import difflib
import json
import os
import stat

from atboard.conversations import attentes
from atboard.socle import commun

NOMS = {"Bash": "Commande", "Edit": "Modifier un fichier", "Write": "Écrire un fichier", "NotebookEdit": "Modifier un carnet", "Read": "Lire un fichier", "WebFetch": "Lire une page web",
        "WebSearch": "Chercher sur le web", "Agent": "Lancer un sous-agent", "Monitor": "Surveiller une commande", "Skill": "Skill", attentes.PLAN: "Plan",
        attentes.QUESTION: "Question", "Grep": "Chercher", "Glob": "Chercher des fichiers", "ToolSearch": "Chercher un outil", "TaskStop": "Arrêter une tâche de fond",
        "SendMessage": "Écrire à un sous-agent", "Wait": "Attendre ses sous-agents", **dict.fromkeys(ETAPES := ("TodoWrite", "TaskCreate", "TaskUpdate"), "Mettre à jour ses étapes")}  # fmt: skip
PRINCIPAL = {"Bash": "command", "Grep": "pattern", "Glob": "pattern", "WebSearch": "query", "Skill": "skill", "Monitor": "command", "WebFetch": "url", attentes.PLAN: "plan"}  # ce qui se lit d'abord
ACTUEL = 1 << 20  # au-delà, le fichier en place ne se compare pas : tout le nouveau se montre


def mission(entree):
    """Les mots qu'un agent met sur ce qu'il lance ; « » s'il n'en met pas."""
    dit = entree.get("description")
    return " ".join(dit.split()) if isinstance(dit, str) else ""


def libelle(outil, entree):
    """Une action en une ligne : les mots de l'agent s'il en a mis, sinon l'outil et ce qu'il vise."""
    dit, outil = mission(entree), str(outil)
    if dit and outil not in ETAPES:  # la description d'une étape dit ce qu'elle sera, pas ce qui se fait
        return commun.court(f"Sous-agent : {dit}" if outil == "Agent" else dit, 140)
    vise = os.path.basename(entree.get("file_path") or entree.get("notebook_path") or "") if outil not in PRINCIPAL else entree.get(PRINCIPAL[outil])
    vise = next((x.strip() for x in str(vise or "").split("\n") if x.strip()), "")
    nom = NOMS.get(outil) or " · ".join(x for x in outil.removeprefix("mcp__").split("__") if x)
    return commun.court(f"{nom} · {vise}" if vise else nom, 140)


def montrer(demande, entiere):
    """Une demande tenue par son crochet. `entiere` : pour la fiche ; sinon, pour la carte, de quoi la reconnaître."""
    outil, entree = demande["outil"], demande["entree"]
    genre = "question" if outil == attentes.QUESTION else "autorisation"
    vu = {"id": demande["id"], "genre": genre, "outil": outil, "nom": NOMS.get(outil, outil), "agent": demande.get("agent"), "t": int(demande["t"]),
          "repondable": demande["tenue"], "extrait": commun.court(_principal(outil, entree).strip(), 240)}  # fmt: skip
    if not entiere:
        return vu
    return {**vu, "empreinte": demande["empreinte"], **({"questions": questions(entree)} if genre == "question" else {"parties": parties(outil, entree)})}


def questions(entree):
    """Celles d'AskUserQuestion, réduites à ce qui se montre ; une forme inconnue n'en montre pas."""
    lues = entree.get("questions")
    return [{"question": str(q.get("question") or ""), "titre": str(q.get("header") or ""), "plusieurs": bool(q.get("multiSelect")),
             "choix": [{"nom": str(o.get("label") or ""), "description": str(o.get("description") or ""), "apercu": str(o.get("preview") or "")}
                       for o in q.get("options") or [] if isinstance(o, dict)]}
            for q in (lues if isinstance(lues, list) else []) if isinstance(q, dict)]  # fmt: skip


def _principal(outil, entree):
    if outil == attentes.QUESTION:
        return " ".join(q["question"] for q in questions(entree))
    return _texte(entree.get(PRINCIPAL.get(outil)) or entree.get("file_path") or entree.get("notebook_path") or entree.get("description") or "")


def _texte(x):
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, indent=2)


def parties(outil, entree):
    """[{"nom", "texte"} ou {"nom", "lignes": [[signe, texte]]}] : ce qui compte d'abord, puis TOUS les autres paramètres."""
    out, reste = [], dict(entree)
    if isinstance(entree.get("file_path"), str):
        out.append({"nom": "", "texte": reste.pop("file_path")})
        if outil == "Edit" and all(isinstance(entree.get(k), str) for k in ("old_string", "new_string")):
            out.append({"nom": "", "lignes": differences(reste.pop("old_string"), reste.pop("new_string"))})
            if reste.get("replace_all") is False:  # le cas ordinaire ne se dit pas
                del reste["replace_all"]
        elif outil == "Write" and isinstance(entree.get("content"), str):
            avant = _en_place(entree["file_path"])
            if avant is not None:
                out[0]["note"] = "remplace le fichier en place"
            out.append({"nom": "", "lignes": differences(avant or "", reste.pop("content"))})
    elif PRINCIPAL.get(outil) in reste:
        out.append({"nom": "", "texte": _texte(reste.pop(PRINCIPAL[outil]))})
    description = reste.pop("description", None)
    out += [{"nom": str(k), "texte": _texte(v)} for k, v in reste.items()]
    return ([{"nom": "", "texte": _texte(description), "dit": True}] if description else []) + out  # les mots de l'agent, pas ce qui se lance


def _en_place(chemin):
    """Le texte de ce fichier, ou None : absent, ou pas un texte qui se compare."""
    try:
        with open(os.open(chemin, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as f:
            s = os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_size > ACTUEL:
                return None
            return f.read().decode()
    except (OSError, ValueError):
        return None


def differences(avant, apres):
    """Les lignes retirées (−) et ajoutées (+), avec trois lignes autour ; « … » entre deux endroits du fichier."""
    a, b = avant.split("\n") if avant else [], apres.split("\n") if apres else []
    out = []
    for groupe in difflib.SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(3) if len(a) * len(b) < 4_000_000 else [[("replace", 0, len(a), 0, len(b))]]:
        out += [["…", ""]] if out else []
        for sorte, i1, i2, j1, j2 in groupe:
            if sorte == "equal":
                out += [[" ", x] for x in a[i1:i2]]
            else:
                out += [["-", x] for x in a[i1:i2]] + [["+", x] for x in b[j1:j2]]
    return out


def sans_crochet(statut, choix):
    """Une session sans ce crochet (ouverte depuis l'app Claude, ou avant lui) : la question se lit au journal, l'autorisation se devine
    à son statut, et rien ne s'y répond d'ici."""
    vu = {"id": None, "outil": None, "nom": "", "agent": None, "t": None, "repondable": False}
    if choix:
        return [{**vu, "genre": "question", "questions": questions({"questions": choix})}]
    return [{**vu, "genre": "autorisation", "parties": []}] if statut == "autorisation" else []

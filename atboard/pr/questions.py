"""Les questions des agents, de leur conversation à Discord : ce qu'en dit le message, et quand l'accorder à ce qui attend vraiment.

    python3 -m atboard.pr.questions            relit ce qui attend, le note (pr/decider.py), met Discord d'accord (discord/questions.py)
    python3 -m atboard.pr.questions --essai    affiche les messages, sans rien écrire ni publier

Lancé dans un processus à part par le crochet de la session (taches/attente.py), quand une demande attend depuis dix secondes et
quand elle a sa réponse ; et refait à chaque tour du suivi, qui voit aussi les questions posées en clair à la fin d'un message.

Le message porte la question et ses réponses possibles. Rien ne s'y répond, et rien ne se répond tout seul : le silence n'est pas un
oui. D'une autorisation, il ne dit que l'outil : une commande peut porter un secret, elle se lit dans la page."""

import json
import re
import sys
import time

from atboard.discord import annonces, api, questions
from atboard.pr import decider

DITS = {"autorisation": "attend ton autorisation", "seuil": "s'est arrêtée à son seuil de dépense"}  # les autres posent une question
CLAIRE = 300  # s : une question en clair, au milieu d'un échange, a souvent sa réponse dans la minute ; seule celle qui reste s'annonce
PRODUCTION = re.compile(r"\b(?:en|la) prod(?:uction)?\b|\bproduction\b|\bd[ée]ploy|\bd[ée]ploie|\bdeploy|\bmise en (?:ligne|service)\b|\blivraison\b|\blivrer\b|\bbascul", re.I)


def _reserves(x):
    """Ce que personne n'a vérifié de cette livraison (livraison/controles.py) : l'accord se donne en le sachant."""
    return ["", f"Réserves : {', '.join(x['reserves'])}."] if x.get("reserves") else []


def _dit(q, conversation_url):
    titre = decider.titre_de(q["tache"])
    autorise = q["genre"] == "autorisation"
    marque = f"**{titre}** {DITS.get(q['genre'], 'a une question')}"
    lignes = [marque + (f" : {q['outil']}" if autorise and q["outil"] else "")]
    for x in q["questions"] or ([{"question": q["texte"], "plusieurs": False, "choix": []}] if q["texte"] and q["genre"] not in DITS else []):
        lignes += ["", f"**{x['question'].strip()}**" + (" (plusieurs réponses possibles)" if x["plusieurs"] else "")]
        lignes += [f"- {c['nom']}" + (f" : {' '.join(c['description'].split())}" if c["description"] else "") for c in x["choix"]]
    if q["genre"] == "seuil":
        lignes += ["", q["texte"]]
    elif q["livraison"]:
        lignes += _reserves(q) + ["", "Il s'agit d'une mise en production : ton silence ne vaut pas oui, l'agent attend ta réponse."]
    elif PRODUCTION.search(q["texte"] + json.dumps([q["questions"], q["entree"]], ensure_ascii=False)):
        lignes += ["", "Si cela touche à la production : ton silence ne vaut pas oui, l'agent attend ta réponse."]
    boutons = [("Décider" if q["genre"] == "seuil" else "Répondre", decider.lien(q["tache"])), *([("Dans l'app Claude", conversation_url)] if conversation_url else [])]
    return {"ident": q["ident"], "t": q["t"], "marque": marque, "texte": "\n".join(lignes), "boutons": boutons,
            "rappel": f"Rappel : {marque}, depuis plus d'une heure."}  # fmt: skip


def _accord(x):
    """Une livraison qu'un module du projet a préparée : l'accord se donne sur la page, le silence n'en est pas un."""
    marque = f"**Livraison : {x['quoi']}** attend ton accord"
    return {"ident": x["ident"], "t": x["t"], "marque": marque, "texte": "\n".join([marque, "", f"{decider.ACCORDER} Ton silence ne vaut pas oui.", *_reserves(x)]), "boutons": [("Voir", decider.lien(None))],
            "rappel": f"Rappel : {marque}, depuis plus d'une heure."}


def lire():
    """Ce qui attend, noté au passage pour traitements.json ; et de quoi le dire."""
    vues = [(q, (vue or {}).get("url")) for nom, _, _, vue in decider.taches() for q in decider.questions_de(nom, vue)]
    if not annonces.ESSAI:
        decider.retenir(questions=[q for q, _ in vues])
    return [_dit(q, url) for q, url in vues if not q["clair"] or time.time() - q["t"] >= CLAIRE] + [_accord(x) for x in decider.accords()]


def accorder():
    if annonces.ESSAI:
        for q in lire():
            print(f"[question] {q['texte']}")
    elif api.pret("taches"):
        questions.accorder(lire)
    else:
        lire()  # Discord est facultatif, le relevé non


if __name__ == "__main__":
    sys.exit(accorder())

"""Le fil d'une conversation : ses messages, et ce que l'agent a fait entre deux."""

from atboard.conversations import jointes, transcription


def _en_attente(faits):
    """Les messages du propriétaire que l'agent n'a pas encore pris (file d'attente de Claude Code)."""
    file, fin = [], 0.0
    for f in faits:
        if f[0] == "fin":
            fin = f[1]
        elif f[0] == "file":
            _, operation, t, contenu = f
            if operation == "enqueue":
                file.append((t, contenu))
            elif operation == "dequeue" and file:
                file.pop(0)
            elif operation == "remove":
                file = [x for x in file if x[1] != contenu]
            elif operation == "popAll":
                file = []
    # Ce qui a survécu à une fin de tour date d'une session coupée. « < » ou une autre session : pas un humain.
    return [(t, transcription.humain(c)) for t, c in file
            if t >= fin and isinstance(c, str) and not c.lstrip().startswith(("<", "Another Claude session", "["))]  # fmt: skip


def messages(faits, vivante=False):
    """(les messages, du plus ancien au plus récent ; les actions faites depuis le dernier ; les sous-agents lancés depuis). `faites` : les
    actions d'avant chaque message ; `lot` : les sous-agents que l'agent y a lancés, s'il y en a."""
    fil = [f for f in faits if f[0] in ("agent", "moi", "note", "outil", "compaction", "reponse", "delegue")]
    if vivante:
        fil += [("moi", t, f"file-{int(t * 1000)}", texte) for t, texte in _en_attente(faits) if texte]
    fil.sort(key=lambda f: f[1])  # un message envoyé pendant un tour est écrit après coup dans le journal
    vus, uids, faites, lot, mid = [], set(), [], [], None
    for f in fil:
        if f[0] in ("outil", "delegue"):
            (faites if f[0] == "outil" else lot).append(f if f[0] == "outil" else f[2])
            continue
        genre, t, uid = f[:3]
        if uid in uids:
            continue
        uids.add(uid)
        if genre == "agent" and vus and f[4] and f[4] == mid:
            vus[-1]["texte"] += "\n\n" + f[3]  # même réponse, bloc suivant
            continue
        mid = f[4] if genre == "agent" else None
        texte, images, fichiers = "Conversation résumée" if genre == "compaction" else "" if genre == "reponse" else f[3], [], []
        if genre == "moi":
            texte, images, fichiers = jointes.sans_jointes(texte)
        vus.append({"id": uid, "qui": "note" if genre == "compaction" else genre, "t": int(t), "texte": texte, "faites": faites,
                    **({"lot": lot} if lot else {}), **({"reponses": f[3]} if genre == "reponse" else {}), **({"images": images} if images else {}), **({"fichiers": fichiers} if fichiers else {})})  # fmt: skip
        faites, lot = [], []
    return vus, faites, lot


def avant(faits, uid, entier, vivante=False):
    """Les actions d'avant ce message (« fin » : depuis le dernier) ; None s'il n'est pas dans ces faits, ou peut-être coupé
    (`entier` : le journal a été lu jusqu'à son début)."""
    vus, reste, _ = messages(faits, vivante)  # les mêmes que ceux qu'on a montrés, messages en attente compris
    rang = next((k for k, m in enumerate(vus) if m["id"] == uid), None)
    if uid == "fin" and (vus or entier):
        faites = reste
    elif rang is None or not rang and not entier:
        return None
    else:
        faites = vus[rang]["faites"]
    rendus = {ident: ("rate" if ident in f[2] else "", f[4]) for f in faits if f[0] == "rendu" for ident in f[1]}
    sans = ("cours" if uid == "fin" else "", None)  # sans résultat plus haut dans le fil : coupée avec sa session
    dits = {f[3] for f in faits if f[0] == "sous_agent" and f[4].get("ident")}  # ceux d'un autre programme que Claude Code s'ouvrent par l'action qui les lance
    lignes = [{"texte": f[3], "t": int(f[1]), **dict(zip(("etat", "sous_agent"), rendus.get(f[2], sans)))} for f in faites]
    return [{**x, "sous_agent": x["sous_agent"] or (f[2] if f[2] in dits else None)} for x, f in zip(lignes, faites)]

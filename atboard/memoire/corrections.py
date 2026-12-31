"""La correction toute prête d'une note qui dit une PR en brouillon, ou ouverte, alors que GitHub la donne fusionnée.

Le fait est sûr ; la phrase, il faut l'être aussi. Ne se corrigent que des tournures connues, où l'état finit sa proposition : « la PR #12 est
encore en brouillon. » devient « la PR #12 est fusionnée. », et « la PR #12 est ouverte depuis lundi » ne se touche pas. Puis la note corrigée se
relit comme n'importe quelle autre (notes.py) : elle ne doit plus rien dire de ces PR, et dire exactement la même chose des autres. Un
seul doute, et il n'y a pas de correction. Le propriétaire la voit et la confirme ; rien ici n'écrit."""

import re

from atboard.memoire import notes

# Sur le texte plié (minuscules sans accent, mêmes places). Un espace peut être un retour à la ligne, jamais une ligne vide.
_E = r"(?:[ \t]+|[ \t]*\n[ \t]*(?![\s>|*+#-]))"
_FR = rf"(?:(?:toujours|encore){_E})?(?:en{_E}(?:brouillon|draft)|ouverte|en{_E}attente{_E}de{_E}(?:fusion|relecture|validation)|a{_E}(?:fusionner|relire)|(?:pas{_E}encore|non){_E}(?:fusionnee|mergee))"
_EN = rf"(?:still{_E})?(?:open|(?:a{_E}|in{_E})?draft|not{_E}(?:yet{_E})?merged|unmerged)"
_NIE = rf"n['’](?P<etre>est|a){_E}(?:toujours{_E})?pas{_E}(?:encore{_E})?(?P<ete>ete{_E})?(?:fusionnee|mergee)"
_ETAT = rf"(?:(?P<nie>{_NIE})|(?P<fr>{_FR})|(?P<en>{_EN})|(?P<nom>brouillon))"
# La proposition, la case ou la ligne s'arrête là. Après une virgule, seule une autre PR : « ouverte, il faut la relire » demande un humain.
_FIN = r"(?=[ \t]*[*_]{0,3}[ \t]*(?:[).!?\]|]|[,;][ \t]*(?:et[ \t]+)?(?:la[ \t]+)?(?:pr[ \t]+)?#\d|\Z|\n[ \t]*(?:\n|[-*+>|#]|\d+[.)]|\Z)))"
_SUITE = r"(?:\]\([^\s()<>]{1,300}\))?[*_`)\]]{0,3}"  # ce qui ferme le numéro : son lien, son gras
_LIEN = rf"(?:{_E}(?:(?:est|is){_E})?|[ \t]*[(:,–—|-][ \t]*)"


def _formes(numero):
    """« #12 est ouverte », « #12 (brouillon) », « **#12** : à relire » ; « PR ouverte #12 », « PR en brouillon (#12) » ; et dans un tableau,
    une case qui ne dit que l'état, sur la ligne d'une seule PR."""
    return (re.compile(rf"#{numero}(?!\d){_SUITE}{_LIEN}{_ETAT}{_FIN}"), re.compile(rf"\bpr{_E}(?P<fr>{_FR})(?={_E}?\(?#{numero}(?!\d){_FIN})"),
            re.compile(rf"^[ \t]*\|[^\n#]*#{numero}(?!\d)[^\n#]*\|[ \t]*{_ETAT}(?=[ \t]*\|[^\n#]*$)", re.M))  # fmt: skip


def _cacher_le_code(plie):
    """Le même texte, ce qui est dans du code en moins : un exemple ne se corrige pas."""
    out, dedans = [], False
    for ligne in plie.split("\n"):
        borne = ligne.lstrip().startswith("```")
        out.append("\0" * len(ligne) if borne or dedans else re.sub(r"`[^`\n]+`", lambda m: "\0" * len(m[0]), ligne))
        dedans ^= borne
    return "\n".join(out)


def _mot(m, brut):
    """Ce qui remplace l'état, avec la majuscule de ce qu'il remplace."""
    dits = m.groupdict()
    if dits.get("nie"):
        return ("a été " if dits["etre"] == "a" else "est ") + "fusionnée", m.span("nie")
    quoi = next(k for k in ("fr", "en", "nom") if dits.get(k))
    mot = "merged" if quoi == "en" else "fusionnée"
    return mot.capitalize() if brut[m.start(quoi)].isupper() else mot, m.span(quoi)


def _changer(texte, numeros):
    vu, places = _cacher_le_code(notes.plier(texte)), {}
    for m in (m for n in numeros for forme in _formes(n) for m in forme.finditer(vu)):
        mot, (de, a) = _mot(m, texte)
        places[de] = a, mot
    for de, (a, mot) in sorted(places.items(), reverse=True):
        texte = texte[:de] + mot + texte[a:]
    return texte


def _racontent(texte, numeros):
    """Combien de phrases disent une de ces PR à la fois fusionnée et pas encore."""
    corps = notes.sans_blocs(notes.propre(texte.encode()))
    return sum(n in numeros and len({etat == "faite" for etat in etats}) > 1 for n, etats, _ in notes.etats_dits(notes.paragraphes(corps)))


def corriger(texte, numeros):
    """Le texte de la note une fois ces PR dites fusionnées, ou None : la correction ne serait pas certaine."""
    fait = _changer(texte, numeros)
    avant, apres = (notes.lire("x.md", "", t.encode()) for t in (texte, fait))
    meme = all(getattr(avant, quoi) == getattr(apres, quoi) for quoi in ("nom", "liens", "chemins", "statut", "modifiee"))
    restent = tuple(x[:2] for x in avant.prs if x[0] not in numeros)
    sur = fait != texte and meme and tuple(x[:2] for x in apres.prs) == restent and _racontent(fait, numeros) == _racontent(texte, numeros)
    return fait if sur else None

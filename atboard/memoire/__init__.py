"""La mémoire du projet : ses notes Markdown, telles qu'elles sont sur la branche principale. Rien ne s'y change sans que le propriétaire ait vu
la différence et l'ait confirmée.

  Lire :
    arbre.py         le dépôt à un commit, lu dans git : ses fichiers, leur contenu, leur histoire. Il ne sait pas ce qu'est une note
    notes.py         une note : son en-tête, ce qu'elle cite, les PR dont elle parle. Du texte seul, ni git ni disque
    dossiers.py      où elles sont : déduit du dépôt, ou choisi dans les réglages de la page
    index.py         toutes les notes d'un commit, leurs liens dans les deux sens, ce qui est à vérifier ; gardé, refait quand la branche avance
    origines.py      le commit, la PR et la tâche d'où vient chaque passage ; ce qu'une tâche finie a changé
  Changer :
    ecrire.py        un commit d'une seule note, par la poussée de « Poser sur main » ; rien ne part si la branche a bougé
    propositions.py  ce que la branche d'une tâche ajoute ou change, à accepter ou à refuser note par note
    decisions.py     les décisions des tâches finies, de quoi en faire une note
    corrections.py   la correction certaine d'une PR dite ouverte et fusionnée depuis
  Transmettre :
    epingles.py      les notes que reçoit un agent qui commence, ou qui prend la suite
  Et :
    etat.py          ce que le propriétaire a réglé et tranché, hors du dépôt
    routes.py        les adresses que lit la page

L'explorateur (atboard/impact/explorer.py) se branche à côté, sans index à lui : `arbre` lui donne les fichiers, leur texte et leur histoire, et
`Index.citent` les notes qui parlent d'un fichier."""

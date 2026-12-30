"""La mémoire du projet : ses notes Markdown, telles qu'elles sont sur la branche principale. En lecture seule.

    arbre.py         le dépôt à un commit, lu dans git : ses fichiers, leur contenu, leur histoire. Il ne sait pas ce qu'est une note
    notes.py         une note : son en-tête, ce qu'elle cite, les PR dont elle parle. Du texte seul, ni git ni disque
    dossiers.py      où elles sont : déduit du dépôt, ou choisi dans les réglages de la page
    index.py         toutes les notes d'un commit, leurs liens dans les deux sens, ce qui est à vérifier ; gardé, refait quand la branche avance
    propositions.py  ce que la branche d'une tâche ajoute ou change
    routes.py        les adresses que lit la page

Un explorateur de fichiers et de dépendances se brancherait à côté d'index.py, sans y toucher : `arbre.fichiers` lui donne l'arbre, et
`Index.liens` a déjà la forme d'un graphe, {de: {ce qui est écrit: (genre, vers)}}, où un autre genre de lien trouverait sa place."""

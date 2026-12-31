"""Ce que touche une PR : les composants qu'elle change, ceux qui en dépendent sans être changés, et les tests qui y passent. En lecture seule.

    imports.py   ce qu'un fichier dit importer (Python, JavaScript, TypeScript, Vue, Svelte). Du texte seul
    paquets.py   les manifestes : où sont les paquets, de qui ils disent dépendre, par où l'on y entre. Du texte seul
    resoudre.py  de ce qui est écrit au fichier du dépôt ; chaque lien dit s'il est lu ou supposé
    projet.py    ce que le module du projet ajoute : des noms de composants, des liens
    graphe.py    tout un commit, dans les deux sens ; gardé, et rien d'inchangé ne se relit
    portee.py    d'un changement à tout ce qu'il atteint
    calcul.py    le travail se fait à côté : la page demande, et n'attend jamais un dépôt entier
    routes.py    les adresses que lit la page

Le dépôt se lit dans git par memoire/arbre.py, à la tête de la PR : ni disque, ni réseau, ni rien d'exécuté."""

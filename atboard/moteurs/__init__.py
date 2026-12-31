"""Faire travailler un agent autre que Claude dans une tâche : Codex (ChatGPT), Vibe (Mistral), Antigravity (Gemini).

Claude Code tient une session ouverte à qui l'on écrit. Ces programmes-là font UN tour et s'arrêtent (`codex exec`, `vibe -p`,
`agy -p`). `tour.py` en fait une session : un petit programme de l'outil, dans le même tmux caché que les autres, qui attend un
message, lance le programme officiel du compte sur ce message, reprend la même conversation au suivant. Sa conversation se range
sous la forme de celles de Claude Code (`ecriture.py`) : tout ce qui lit une conversation, la page comprise, la lit donc sans rien
savoir du programme.

    tour.preparer(nom, message, …)     ce qu'on lui dira en premier, avant que `atboard session-agent` démarre
    boite.tenue(nom)                   le compte qui tient la session de cette tâche ; None : ce n'en est pas une d'ici
    boite.ecrire, boite.regler, boite.interrompre   lui parler ; None, ou pourquoi rien n'est passé

codex.py, antigravity.py, vibe.py : la ligne de commande de chaque programme, et la traduction de ce qu'il écrit.
lecture.py : ce qui empêche chacun d'écrire pendant une discussion, et ce que cela vaut."""

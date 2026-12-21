"""La forme d'une configuration de nginx, lue sans nginx : ses blocs, ses directives, ses variables.

Ce lecteur ne remplace pas `nginx -t`, qui seul fait foi et que l'installation lance avant de rien recharger. Il sert là où
nginx ne tourne pas : à blanc, pour dire si ce qui a été rendu se tient, et dans les tests, qui éprouvent avec lui ce que
valent les variables `map` (un choix d'aperçu, une session) pour une requête donnée.

Il ne connaît que les directives dont les gabarits se servent (`OU`) : en ajouter une au gabarit, c'est l'ajouter ici.
"""

import re

# Chaque directive des gabarits, et les blocs où nginx l'accepte. « http » : le fichier lui-même, qui s'inclut là.
_PARTOUT = "http server location"
OU = {
    "map": "http", "limit_req_zone": "http", "upstream": "http", "proxy_cache_path": "http", "server": "http upstream",
    "listen": "server", "server_name": "server", "location": "server location", "limit_except": "location", "internal": "location",
    "if": "server location", "return": "server location if", "try_files": "server location", "proxy_pass": "location if limit_except",
    "allow": _PARTOUT + " limit_except", "deny": _PARTOUT + " limit_except", "access_log": _PARTOUT + " if limit_except",
    **{nom: _PARTOUT + " if" for nom in ("error_page", "add_header", "root", "gzip")},
    **{nom: "http server" for nom in ("ssl_certificate", "ssl_certificate_key", "ssl_protocols")},
    **{nom: _PARTOUT for nom in (
        "error_log", "keepalive_requests", "client_max_body_size", "auth_request", "limit_req", "limit_req_status", "gzip_types", "gzip_comp_level",
        "gzip_min_length", "gzip_vary", "proxy_http_version", "proxy_set_header", "proxy_read_timeout", "proxy_pass_request_body", "proxy_cache",
        "proxy_cache_key", "proxy_cache_valid", "proxy_cache_lock", "proxy_ignore_headers", "proxy_hide_header", "proxy_buffer_size", "proxy_buffers",
        "proxy_busy_buffers_size", "proxy_request_buffering")},
}  # fmt: skip
# Les variables que nginx fournit de lui-même, et celles qu'il tire d'un en-tête ou d'un cookie (leur début).
FOURNIES = {"request_method", "binary_remote_addr", "remote_addr", "server_addr", "host", "request_uri", "uri", "args", "scheme", "server_name", "server_port"}
TIREES = ("http_", "upstream_http_", "sent_http_", "cookie_", "arg_")
VARIABLE = re.compile(r"\$([A-Za-z0-9_]+)")
CAPTURE = re.compile(r"\(\?<(\w+)>")  # un groupe nommé dans un motif : nginx en fait une variable


def mots(texte):
    """Les mots d'une configuration, et ses « { », « } », « ; ». Une chaîne entre guillemets est UN mot (un motif y porte ses
    accolades et ses points-virgules) ; un commentaire n'en est pas un. Un mot est rendu précédé de « = »."""
    i, sortie = 0, []
    while i < len(texte):
        c = texte[i]
        if c.isspace():
            i += 1
        elif c == "#":
            i = texte.find("\n", i) if "\n" in texte[i:] else len(texte)
        elif c in "{};":
            sortie.append(c)
            i += 1
        elif c in "\"'":
            j = i + 1
            while j < len(texte) and texte[j] != c:
                j += 2 if texte[j] == "\\" else 1
            if j >= len(texte):
                raise ValueError("une chaîne entre guillemets ne se ferme pas")
            sortie.append("=" + texte[i + 1 : j])
            i = j + 1
        else:
            j = i
            while j < len(texte) and not texte[j].isspace() and texte[j] not in "{};":
                j += 1
            sortie.append("=" + texte[i:j])
            i = j
    return sortie


def arbre(texte):
    """[(directive, [arguments], enfants ou None)] ; lève ValueError si un bloc ou une directive ne se ferme pas."""
    pile, courant = [[]], []
    for mot in mots(texte):
        if mot in ("{", ";"):
            if not courant:
                raise ValueError("une directive sans nom")
            pile[-1].append((courant[0], courant[1:], [] if mot == "{" else None))
            if mot == "{":
                pile.append(pile[-1][-1][2])
            courant = []
        elif mot == "}":
            if courant or len(pile) == 1:
                raise ValueError("« } » de trop, ou une directive sans « ; »")
            pile.pop()
        else:
            courant.append(mot[1:])
    if courant or len(pile) != 1:
        raise ValueError("un bloc ou une directive ne se ferme pas")
    return pile[0]


class Conf:
    """Une configuration : ses blocs, ce qui n'y est pas à sa place, et ce que valent ses variables pour une requête."""

    def __init__(self, texte):
        self.texte, self.arbre = texte, arbre(texte)
        self.maps = {args[1][1:]: (args[0], enfants) for nom, args, enfants in self.arbre if nom == "map" and len(args) == 2}
        self.serveurs = [enfants for nom, _, enfants in self.arbre if nom == "server"]

    def fautes(self):
        """Ce que nginx refuserait, autant qu'on le voie d'ici : une directive hors de son bloc, une variable que rien ne
        définit, une page nommée absente, deux `location` ou deux `map` pour la même chose."""
        vues, definies = [], {*FOURNIES, *self.maps, *CAPTURE.findall(self.texte)}

        def inconnues(texte):
            return [f"${v} n'est définie nulle part" for v in VARIABLE.findall(texte) if v not in definies and not v.startswith(TIREES)]

        def suivre(directives, parent, nommees):
            lieux = [" ".join(args) for nom, args, _ in directives if nom == "location"]
            vues.extend(f"deux fois « location {lieu} »" for lieu in sorted(set(lieux)) if lieux.count(lieu) > 1)
            for nom, args, enfants in directives:
                if parent not in OU.get(nom, "").split():
                    vues.append(f"« {nom} » dans « {parent} »")
                vues.extend(inconnues(" ".join(args)))
                vues.extend(f"{a} n'existe pas dans ce serveur" for a in args if nom in ("error_page", "try_files") and a.startswith("@") and a not in nommees)
                if nom == "map":  # « valeur lue → valeur rendue » : pas des directives
                    vues.extend(faute for _, rendue, _ in enfants or [] for faute in inconnues(" ".join(rendue)))
                elif enfants is not None:
                    suivre(enfants, nom, {a[0] for n, a, _ in enfants if n == "location"} if nom == "server" else nommees)

        suivre(self.arbre, "http", set())
        cibles = [args[1] for nom, args, _ in self.arbre if nom == "map" and len(args) == 2]
        vues.extend(f"deux `map` pour {cible}" for cible in sorted(set(cibles)) if cibles.count(cible) > 1)
        return vues

    def vaut(self, expression, requete):
        """Cette expression pour cette requête ({variable: valeur}), les `map` évalués comme le fait nginx : un texte exact
        d'abord (sans égard à la casse), puis les motifs dans l'ordre où ils sont écrits, puis `default`."""

        def variable(nom, captures=None):
            if captures and nom in captures:
                return captures[nom] or ""
            if nom not in self.maps:
                return requete.get(nom, "")
            source, lignes = self.maps[nom]
            lu, entrees = self.vaut(source, requete), [(cle, rendue[0]) for cle, rendue, _ in lignes]
            for cle, rendue in entrees:
                if not cle.startswith("~") and cle != "default" and cle.lower() == lu.lower():
                    return VARIABLE.sub(lambda m: variable(m[1]), rendue)
            for cle, rendue in entrees:
                trouve = cle.startswith("~") and re.search(CAPTURE.sub(r"(?P<\1>", cle[1:]), lu)
                if trouve:
                    return VARIABLE.sub(lambda m: variable(m[1], trouve.groupdict()), rendue)
            return next((VARIABLE.sub(lambda m: variable(m[1]), rendue) for cle, rendue in entrees if cle == "default"), "")

        return VARIABLE.sub(lambda m: variable(m[1]), expression)


def fautes(texte):
    """Ce qui cloche dans cette configuration rendue ; [] si elle se tient."""
    try:
        return Conf(texte).fautes()
    except ValueError as exc:
        return [str(exc)]

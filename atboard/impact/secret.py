"""Un fichier a-t-il l'air de porter un secret ? D'après son nom, puis d'après son texte.

C'est une précaution, pas une garantie : elle évite qu'une clé s'affiche sur un écran que quelqu'un regarde. L'explorateur demande alors une
confirmation. Mieux vaut une question de trop : un mot de passe d'exemple peut en poser une. Ce qui est trouvé n'est jamais répété, ni dans la
réponse, ni au journal : seulement ce que c'est, et sa ligne."""

import re

EXEMPLES = (".example", ".exemple", ".sample", ".template", ".dist", ".modele", ".defaults")
_NOMS = re.compile(
    r"\.env(?:\..+)?|.+\.env|\.netrc|_netrc|\.pgpass|\.htpasswd|\.git-credentials|\.pypirc|\.dockercfg|credentials(?:\.(?:json|ya?ml|toml|ini|xml|db))?|secrets?\.(?:json|ya?ml|toml|ini|env|txt|xml)"
    r"|id_(?:rsa|dsa|ecdsa|ed25519)|.+\.(?:pem|key|p8|p12|pfx|jks|keystore|kdbx|ovpn|tfvars|tfstate)|service[-_]account.*\.json", re.I)  # fmt: skip
_CLES = (
    ("une clé privée", re.compile(r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY")),
    ("un jeton d'accès", re.compile(
        r"\b(?:gh[pousr]_[A-Za-z0-9]{30}|github_pat_[A-Za-z0-9_]{30}|glpat-[\w-]{20}|xox[abeoprs]-[\w-]{20}|sk-[a-z]{2,8}[\w-]{0,8}-[\w-]{30}|[sr]k_live_[A-Za-z0-9]{20}|npm_[A-Za-z0-9]{36}|pypi-[\w-]{50}|AIza[\w-]{35}|A(?:KIA|SIA)[A-Z0-9]{16}\b)"
        r"|\beyJ[\w-]{15,2000}+\.eyJ[\w-]{15,4000}+\.[\w-]{20}")),
)  # fmt: skip
_ADRESSE = re.compile(r"://[^\s:/@\"'<>{}$]{0,80}+:([^\s:/@\"'<>{}$]{6,200}+)@")  # un nom et un mot de passe devant l'hôte
_CONFIE = re.compile(
    r"(?:passw(?:or)?d|passphrase|mot_?de_?passe|secret|token|jeton|api[_-]?key|access[_-]?key|private[_-]?key|auth[_-]?key)[\w-]{0,30}+[\"']?[ \t]{0,8}+(?:=>|:=|[:=])[ \t]{0,8}+"
    r"(?:\"([^\"\s]{12,300}+)\"|'([^'\s]{12,300}+)'|([^\s\"'`,;(){}\[\]$<>]{12,300}+)(?=[ \t]*+(?:$|\#)))", re.I | re.M)  # fmt: skip
_FAUX = re.compile(r"ex[ae]mple|change.?me|placeholder|your[_-]|xxxx|\*\*\*|\.\.\.|dummy|redacted|0123456789|://|^[./~]|^(?:true|false|null|none)$", re.I)
REGLAGES = {"", ".env", ".ini", ".cfg", ".conf", ".toml", ".yml", ".yaml", ".properties", ".tf", ".tfvars", ".service", ".txt"}  # une valeur s'y écrit sans guillemets


def par_son_nom(chemin):
    nom = chemin.rpartition("/")[2].lower()
    return bool(_NOMS.fullmatch(nom)) and not nom.endswith(EXEMPLES) and not nom.endswith((".pub", ".pub.pem"))


def _au_hasard(valeur):
    """Une valeur tirée au sort, pas un mot : des chiffres et des lettres, peu de répétitions."""
    return not _FAUX.search(valeur) and any(c.isdigit() for c in valeur) and any(c.isalpha() for c in valeur) and len(set(valeur)) >= 8


def dans_le_texte(texte, extension=""):
    """(ce que c'est, sa ligne), ou None."""
    for quoi, motif in _CLES:
        if m := motif.search(texte):
            return quoi, texte.count("\n", 0, m.start()) + 1
    for m in _ADRESSE.finditer(texte):
        if not _FAUX.search(m[1]) and len(set(m[1])) >= 5 and m[1].lower() not in ("password", "passwd", "motdepasse", "secret"):
            return "un mot de passe dans une adresse", texte.count("\n", 0, m.start()) + 1
    for m in _CONFIE.finditer(texte):
        if _au_hasard(m[1] or m[2] or (m[3] if extension in REGLAGES else "")):
            return "un mot de passe ou une clé", texte.count("\n", 0, m.start()) + 1
    return None

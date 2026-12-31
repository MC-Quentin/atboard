"""Un fichier a-t-il l'air de porter un secret ? D'après son nom, puis d'après son texte ; et, dans ce qu'écrit un programme, le masquer (`Masque`).

C'est une précaution, pas une garantie : elle évite qu'une clé s'affiche sur un écran que quelqu'un regarde. L'explorateur demande alors une
confirmation. Mieux vaut une question de trop : un mot de passe d'exemple peut en poser une. Ce qui est trouvé n'est jamais répété, ni dans la
réponse, ni au journal : seulement ce que c'est, et sa ligne."""

import os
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


# ── Masquer, dans ce qu'écrit un programme (livraison/journal.py) ──────────────────────────────

MASQUE = "[masqué]"
LIGNE = 8_000  # caractères lus d'une ligne : le reste s'en va, un secret coupé en deux ne se reconnaît plus
_JETON = re.compile(rf"(?:{_CLES[1][1].pattern})[\w.-]*+")  # jusqu'au bout : `_CLES` s'arrête à ce qui suffit pour le reconnaître
_MOTS = r"(?:passw(?:or)?d|passphrase|mot_?de_?passe|secret|token|jeton|api[_-]?key|access[_-]?key|private[_-]?key|auth[_-]?key|credentials?)[\w-]{0,30}+"
# Plus large que `_CONFIE` : un journal n'est pas du code, et masquer une valeur de trop n'y gêne personne.
_DIT = re.compile(rf"({_MOTS}[\"']?[ \t]{{0,8}}+(?:=>|:=|[:=])[ \t]{{0,8}}+|--?[\w-]{{0,30}}{_MOTS}[ \t]{{1,8}}+)(\"[^\"]*+\"?|'[^']*+'?|[^\s\"',;&]++)", re.I)
_PORTEUR = re.compile(r"(\b(?:authorization[\"']?[ \t]{0,8}+[:=][ \t]{0,8}+[\"']?(?:(?:bearer|basic|token)[ \t]{1,8}+)?|bearer[ \t]{1,8}+))([\w.~+/=:-]{6,}+)", re.I)
_HOTE = re.compile(r"(://[^\s:/@\"'<>]{0,80}+:)([^\s/@\"'<>]{1,200}+)(?=@)")
_DEBUT, _FIN = re.compile(r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY"), re.compile(r"-----END [A-Z ]{0,30}PRIVATE KEY(?:-----)?")
_CORPS = re.compile(r"\s*(?:[\w+/=]{1,100}|(?:Proc-Type|DEK-Info|Comment):.{0,200})?\s*|.{0,200}[\s\"'][\w+/=]{40,}\s*", re.I)
_A_LUI = re.compile(r"passw|passphrase|secret|token|jeton|credential|(?:^|_)key$|_key_|mot_?de_?passe", re.I)


class Masque:
    """Ligne après ligne, dans l'ordre : `masque(ligne)` rend la ligne sans ce qui a l'air d'un secret, ou None si elle n'était que cela (le corps
    d'une clé privée). Les valeurs des variables d'environnement au nom parlant (`…_TOKEN`, `…_PASSWORD`) s'en vont aussi, où qu'elles soient."""

    def __init__(self, environ=None):
        siennes = {v.strip() for k, v in (os.environ if environ is None else environ).items() if _A_LUI.search(k)}
        self._valeurs = sorted((v for v in siennes if len(v) >= 8 and not v.startswith("/")), key=len, reverse=True)  # un chemin n'est pas un secret
        self._cle = False

    def __call__(self, ligne):
        ligne = ligne[:LIGNE]
        if self._cle:
            if fin := _FIN.search(ligne):
                self._cle, ligne = False, ligne[fin.end() :]
                if not ligne.strip():
                    return None
            elif _CORPS.fullmatch(ligne):
                return None
            self._cle = False  # ce n'en était pas une, ou elle s'est arrêtée là
        if debut := _DEBUT.search(ligne):
            fin = _FIN.search(ligne, debut.end())
            self._cle = not fin
            ligne = f"{ligne[: debut.start()]}{MASQUE}{ligne[fin.end() :] if fin else ''}"
        for valeur in self._valeurs:
            ligne = ligne.replace(valeur, MASQUE)
        ligne = _JETON.sub(MASQUE, ligne)
        for motif in (_HOTE, _PORTEUR, _DIT):
            ligne = motif.sub(rf"\g<1>{MASQUE}", ligne)
        return ligne

"""Ce que plusieurs tests partagent : une PR inventée, un client HTTP sur socket Unix."""

import http.client
import socket

from atboard.socle import reglages

TETE = "a" * 40
REQUIS = {"name": reglages.CI_REQUISE, "conclusion": "SUCCESS", "status": "COMPLETED"}


def check(name, conclusion, status="COMPLETED"):
    return {"name": name, "conclusion": conclusion, "status": status}


def pr(risque="faible", **changes):
    labels = [{"name": f"risque:{risque}"}] if risque else []
    return {"number": 7, "state": "OPEN", "isDraft": False, "headRefOid": TETE, "baseRefName": "main",
            "statusCheckRollup": [REQUIS, check("Tests et construction", "SUCCESS")], "labels": labels, **changes}  # fmt: skip


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__(reglages.HOTE)
        self.unix_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.unix_path)

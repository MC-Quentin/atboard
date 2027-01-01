"""HTTP sur une socket Unix : la page et le relevé de la machine, joignables par nginx seul (son groupe : `reglages.SOCKET_GROUP`)."""

import os
import shutil
import socket
import socketserver
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from atboard.socle import reglages


class Reponses(BaseHTTPRequestHandler):
    sys_version = ""

    def log_message(self, fmt, *args):  # le journal de nginx suffit
        pass

    def do_HEAD(self):
        self.do_GET()

    def emettre(self, status, headers, body):
        """Envoie la réponse ; False si l'appareil est parti avant de la recevoir."""
        try:
            self.send_response(status)
            for key, value in headers.items():
                for un in value if isinstance(value, tuple) else (value,):  # plusieurs cookies : plusieurs en-têtes du même nom
                    self.send_header(key, un)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except ConnectionError:  # l'appareil est parti : rien à lui dire, surtout pas une erreur 500 sur la même connexion
            self.close_connection = True
            return False
        return True

    def emettre_fichier(self, status, headers, f):
        """La même chose pour un fichier ouvert, envoyé par morceaux."""
        parti = self.emettre(status, headers, b"")
        if parti and self.command != "HEAD":
            try:
                shutil.copyfileobj(f, self.wfile, 64 << 10)
            except ConnectionError:
                self.close_connection = True
                return False
        return parti


class Corps:
    """Le corps d'une requête, lu au fil de l'eau : jamais entier en mémoire, jamais au-delà de sa longueur."""

    def __init__(self, flux, longueur):
        self.flux, self.reste = flux, longueur

    def read(self, n):
        morceau = self.flux.read(min(n, self.reste))
        self.reste = self.reste - len(morceau) if morceau else 0
        return morceau

    def vider(self, plafond):
        """Lit ce qui reste : une connexion fermée sur un corps non lu devient un 502 chez nginx."""
        while self.reste and plafond > 0:
            plafond -= len(self.read(64 << 10))


class ServeurUnix(ThreadingHTTPServer):
    address_family = socket.AF_UNIX
    daemon_threads = True
    # Les connexions que le noyau garde en attendant qu'on les prenne : au-delà, il refuse, et nginx rend un 502. Large exprès : une page
    # ouverte demande tous ses fichiers d'un coup, et leur nombre n'a pas à suivre ce réglage. Le noyau la plafonne (`net.core.somaxconn`).
    request_queue_size = 512

    def server_bind(self):
        if os.path.exists(self.server_address):
            os.unlink(self.server_address)
        previous = os.umask(0o177)
        try:
            socketserver.TCPServer.server_bind(self)
        finally:
            os.umask(previous)
        shutil.chown(self.server_address, group=reglages.SOCKET_GROUP)
        os.chmod(self.server_address, 0o660)
        self.server_name, self.server_port = reglages.HOTE, 0

    def get_request(self):
        request, _ = super().get_request()
        return request, ("nginx", 0)

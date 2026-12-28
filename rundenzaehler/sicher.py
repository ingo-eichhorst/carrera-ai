"""HTTPS auf demselben Port wie HTTP. Handys geben ihren Lagesensor nur auf verschlüsselten Seiten frei.

Das Zertifikat stellt sich der Mac beim ersten Aufruf selbst aus (openssl von macOS). Browser warnen davor, weil sie den Aussteller
nicht kennen. Der Schlüssel liegt in zertifikat.pem, nur für den Benutzer lesbar, und wird nie ausgeliefert.
"""
import os
import socket
import ssl
import subprocess
import tempfile
import threading
import time

OPENSSL = '/usr/bin/openssl'
TAGE = 800                      # Apple nimmt höchstens 825 Tage an


def stelle_aus(pfad, namen):
    """namen: Rechnernamen und IP-Adressen, unter denen das Cockpit zu finden ist."""
    alle = ','.join(('IP:' if n.replace('.', '').isdigit() else 'DNS:') + n for n in [*namen, 'localhost', '127.0.0.1'])
    with tempfile.TemporaryDirectory(dir=os.path.dirname(pfad)) as ordner:          # Ordner und Schlüssel sind nur für den Benutzer lesbar
        k, z = os.path.join(ordner, 'k'), os.path.join(ordner, 'z')
        subprocess.run([OPENSSL, 'req', '-x509', '-newkey', 'rsa:2048', '-sha256', '-nodes', '-days', str(TAGE), '-subj', '/CN=' + (namen or ['localhost'])[0],
                        '-addext', 'subjectAltName=' + alle, '-addext', 'extendedKeyUsage=serverAuth', '-keyout', k, '-out', z],
                       check=True, capture_output=True, timeout=30)
        with open(k, 'a') as f, open(z) as g:
            os.chmod(k, 0o600)
            f.write(g.read())
        os.replace(k, pfad)


class Verschluesselung:
    def __init__(self, pfad, namen):
        self.pfad, self.namen, self.sperre, self.kontext = pfad, namen, threading.Lock(), None

    def _hole(self):
        with self.sperre:
            if not self.kontext:
                try:
                    alt = time.time() - os.path.getmtime(self.pfad) > (TAGE - 30) * 86400
                except OSError:
                    alt = True
                if alt:
                    stelle_aus(self.pfad, self.namen())
                k = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                k.load_cert_chain(self.pfad)
                self.kontext = k
            return self.kontext

    def annehmen(self, verbindung):
        """Erkennt am ersten Byte, ob der Browser verschlüsselt spricht, und gibt die passende Verbindung zurück."""
        verbindung.settimeout(20)
        if verbindung.recv(1, socket.MSG_PEEK) != b'\x16':
            return verbindung
        try:
            return self._hole().wrap_socket(verbindung, server_side=True)
        except subprocess.SubprocessError as e:
            raise OSError('Zertifikat: %s' % e)

"""Schmaler WebSocket für die Regler-Seite: kurze Textnachrichten vom Handy, auf jede eine Antwort. Mehr braucht es hier nicht."""
import base64
import hashlib
import socket
import struct

STILLE = 3.0                    # meldet sich das Handy so lange nicht, ist die Leitung tot


def annehmen(h):
    """Beantwortet den Verbindungswunsch eines BaseHTTPRequestHandler. False, wenn es keiner ist."""
    schluessel = h.headers.get('Sec-WebSocket-Key')
    if (h.headers.get('Upgrade') or '').lower() != 'websocket' or not schluessel:
        return False
    h.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    h.connection.settimeout(STILLE)
    h.send_response(101)
    h.send_header('Upgrade', 'websocket')
    h.send_header('Connection', 'Upgrade')
    h.send_header('Sec-WebSocket-Accept',
                  base64.b64encode(hashlib.sha1((schluessel + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode())
    h.end_headers()
    h.close_connection = True
    return True


def _genau(f, n):
    d = f.read(n)
    if len(d) < n:
        raise ConnectionError('Leitung zu')
    return d


def lies(h):
    """Nächste Nachricht als Bytes; None, wenn das Handy auflegt. OSError bei Abriss oder Stille."""
    while True:
        a, b = _genau(h.rfile, 2)
        n = b & 127
        if n == 126:
            n = struct.unpack('>H', _genau(h.rfile, 2))[0]
        if not b & 128 or not a & 128 or n > 1000:              # unmaskiert, geteilt oder zu lang: schickt unsere Seite nie
            raise ConnectionError('Unerwartete Nachricht')
        maske, inhalt = _genau(h.rfile, 4), _genau(h.rfile, n)
        inhalt = bytes(x ^ maske[i % 4] for i, x in enumerate(inhalt))
        art = a & 15
        if art == 8:
            return None
        if art == 9:
            schreibe(h, inhalt, 10)
        elif art in (1, 2):
            return inhalt


def schreibe(h, inhalt, art=1):
    if len(inhalt) > 125:
        raise ValueError('Antwort zu lang')
    h.wfile.write(bytes([128 | art, len(inhalt)]) + inhalt)
    h.wfile.flush()

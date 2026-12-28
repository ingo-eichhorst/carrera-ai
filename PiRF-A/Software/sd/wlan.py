#!/usr/bin/env python3
"""Trägt das WLAN auf der frisch bespielten SD-Karte ein. Das Passwort bleibt auf diesem Mac und der Karte, gespeichert wird nur der daraus
berechnete WLAN-Schlüssel.   python3 wlan.py [Boot-Volume]"""
import getpass
import hashlib
import json
import pathlib
import subprocess
import sys

VORLAGE = """network:
  version: 2
  ethernets:
    eth0:
      dhcp4: true
      optional: true
  wifis:
    wlan0:
      dhcp4: true
      optional: true
      regulatory-domain: "DE"
      access-points:
        %s:
          password: "%s"
"""


def schluessel(ssid, passwort):
    """WPA2-Schlüssel (PSK) aus Name und Passwort, 64 Hexziffern."""
    if not 1 <= len(ssid.encode()) <= 32:
        raise ValueError('Der WLAN-Name muss 1 bis 32 Zeichen lang sein')
    if not 8 <= len(passwort) <= 63 or not all(32 <= ord(c) <= 126 for c in passwort):
        raise ValueError('Das Passwort muss 8 bis 63 Zeichen haben, ohne Umlaute')
    return hashlib.pbkdf2_hmac('sha1', passwort.encode(), ssid.encode(), 4096, 32).hex()


def konfiguration(ssid, passwort):
    return VORLAGE % (json.dumps(ssid, ensure_ascii=False), schluessel(ssid, passwort))


def main():
    boot = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '/Volumes/bootfs')
    try:
        if 'hostname: pirf' not in (boot / 'user-data').read_text():
            raise ValueError('%s ist nicht die vorbereitete Karte' % boot)
        ssid = input('WLAN-Name (genau wie in der WLAN-Liste, 2,4 GHz): ').strip()
        passwort = getpass.getpass('WLAN-Passwort (wird nicht angezeigt): ')
        if passwort != getpass.getpass('Passwort noch einmal: '):
            raise ValueError('Die Passwörter sind verschieden')
        (boot / 'network-config').write_text(konfiguration(ssid, passwort))
    except (OSError, ValueError) as e:
        print('Nicht eingetragen: %s' % e, file=sys.stderr)
        return 1
    print('WLAN „%s“ eingetragen.' % ssid)
    if len(sys.argv) < 2:
        subprocess.run(['diskutil', 'eject', str(boot)])
    return 0


if __name__ == '__main__':
    sys.exit(main())

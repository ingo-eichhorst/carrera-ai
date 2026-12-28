#!/usr/bin/env python3
"""Independent, design-specific checks for the zipped RS-274X and Excellon output."""
import re
from pathlib import Path
from zipfile import ZipFile
from collections import Counter

def check(ok, msg):
    if not ok:
        raise ValueError(msg)
    print("OK  " + msg)

z = ZipFile(Path(__file__).resolve().parents[1] / 'PiRF-A-Gerber.zip')
def load(tag):
    return z.read('PiRF-A-' + tag).decode()
def pads(layer):
    x2 = load(layer + '_Cu.gbr')
    p = {}
    for ref, pin, net, x, y in re.findall(
            r'%TO.P,(\w+),(\d+)[^*]*\*%\s+%TO.N,([^*]+)\*%\s+X(\d+)Y(-?\d+)D03\*', x2):
        p[ref, int(pin)] = (net, (int(x)/1e6, int(y)/1e6))
    return p
def holes(typ):
    s = load(typ + '.drl')
    tools = dict(re.findall(r'^T(\d+)C([0-9.]+)$',s, re.M))
    h = {}
    for l in s.splitlines():
        if re.fullmatch(r'T\d+',l):
            tool = float(tools[l[1:]])
        if l.startswith('X'):
            point = tuple(map(float,l[1:].split('Y')))
            if point in h:
                raise ValueError('Bohrung doppelt')
            h[point] = tool
    return h
check(z.testzip() is None and len(z.namelist()) == 9,'7 Gerberlagen und 2 Bohrdateien, ZIP fehlerfrei')
for tag in ['F_Cu','B_Cu','F_Mask','B_Mask','F_Silkscreen','B_Silkscreen','Edge_Cuts']:
    assert load(tag+'.gbr').strip().endswith('M02*')
points = []
prev = None
for x, y, code in re.findall(r'(?m)^X(\d+)Y(-?\d+)[^\n]*D0([12])\*',load('Edge_Cuts.gbr')):
    if code == '1':
        points.extend((prev,(x,y)))
    prev = (x,y)
check(len(points)==16 and set(Counter(points).values()) == {2},'8 Konturelemente, je zwei Enden treffen sich')
xs,ys = zip(*[(int(x),int(y)) for x,y in points])
check(max(xs)-min(xs)==65000000 and max(ys)-min(ys)==27000000, 'Platinenkontur 65 × 27 mm')
p = pads('F')
check(p == pads('B') and len(p)==56,'56 Pads, beide Kupferlagen identisch zugeordnet')
drills = holes('PTH')
check(set(drills)=={pt for net,pt in p.values()},'Jede durchkontaktierte Bohrung liegt auf einem Pad')
check(all(drills[pt] == (1 if ref.startswith('J') else .8) for (ref,i),(net,pt) in p.items()),'48 × 1,0 mm und 8 × 0,8 mm PTH')
check(holes('NPTH')=={(103.5,-100.5):2.7,(161.5,-100.5):2.7},'H1 und H2 je 2,7 mm NPTH im Abstand 58 mm')
for i in range(40):
    assert p['J1',i+1][1] == (round(108.37+i//2*2.54,2),-99.23 if i%2 else -101.77)
for i in range(8):
    assert p['J2',i+1][1] == (round(127.42+i//2*2.54,2),-83.76 if i%2 else -86.3)
print('OK  J1 und J2, Raster, Lage, Reihenfolge und Orientierung von oben')
expected = {'GND':[6,9,14,20,25,30,34,39], '3V3':[17], 'CE':[15], 'CSN':[24],
            'SCK':[23], 'MOSI':[19], 'MISO':[21], 'IRQ':[22]}
for radio, (net, nums) in enumerate(expected.items(),1):
    check(p['J2',radio][0]=='/'+net and
          sorted(n for (ref,n),(s,pt) in p.items() if ref=='J1' and s=='/'+net)==nums,
          f'J2.{radio} {net} ↔ J1 {nums}')
check(all(p['J1',i][0].startswith('unconnected-') for i in [1,2,4]),'5 V und Pin 1 ohne Leiterbahn')
for ref, ns in {'C1':['/3V3','/GND'],'C2':['/3V3','/GND'],'R1':['/CE','/GND'],'R2':['/CSN','/3V3']}.items():
    check([p[ref,i][0] for i in (1,2)] == ns, f'{ref} Anschlussfolge {ns}')
print('Geprüft sind Exportstruktur, Padattribute und Bohrungen. Für die Leiterbahnen gilt der KiCad-DRC.')

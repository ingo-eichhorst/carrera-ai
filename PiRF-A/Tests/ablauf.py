"""Offline smoke test for the full Mac orchestration. No SSH or GPIO access.
Two temporary Python processes use a file instead of the air interface.
Only use with this project's unmodified files. Run with Python 3.9 or later.
"""
from pathlib import Path
from unittest.mock import patch
import os
import subprocess
import sys
import tempfile

software = Path(__file__).resolve().parents[1] / 'Software'
sys.path.insert(0,str(software))
import paar

REAL_POPEN = subprocess.Popen
STUB = '''
from test_pirf import Fake
from pathlib import Path
wire = Path("test-radio")
radio = Fake()
class SpiDev:
    def open(self, bus, dev):
        assert (bus,dev)==(0,0)
        self.pos=0
    def close(self):
        pass
    def xfer2(self, a):
        if a[0]==0x17:
            if wire.exists():
                with wire.open("rb") as f:
                    f.seek(self.pos)
                    pkt=f.read(10)
                if len(pkt)==10:
                    assert pkt[0:1]==radio.reg[5] and pkt[1:2]==radio.reg[6]
                    radio.rx.append(pkt[2:])
                    self.pos+=10
        return radio.xfer2(a)
class OutputDevice:
    def __init__(self,pin,initial_value):
        assert pin==22 and initial_value==False
    def on(self):
        radio.on()
        if radio.out:
            with wire.open("ab") as f:
                f.write(radio.reg[5]+radio.reg[6]+radio.out.pop())
    def off(self):
        radio.off()
    def close(self):
        pass
class InputDevice:
    def __init__(self,pin,pull_up):
        assert pin==25 and pull_up
    @property
    def is_active(self):
        return radio.is_active
    def close(self):
        pass
'''
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)
    (path/'spidev.py').write_text(STUB)
    (path/'gpiozero.py').write_text('from spidev import InputDevice, OutputDevice')
    def fake_ssh(cmd,**kwargs):
        assert cmd[0]=='ssh'
        tail=cmd[cmd.index('python3')+1:]
        if 'rx' in tail:
            (path/'test-radio').unlink(missing_ok=True)
        return REAL_POPEN([sys.executable,'-B',*tail], cwd=tmp,
                          env={**os.environ,'PYTHONPATH':tmp+os.pathsep+str(software)},**kwargs)
    with patch.object(paar.sp,'Popen',fake_ssh), patch('sys.argv',['paar.py','fake3','fake2','--alle']):
        print('SIMULATION • Datei statt Funk • lokale Prozesse statt SSH • keine Hardwaremessung')
        sys.exit(paar.main())

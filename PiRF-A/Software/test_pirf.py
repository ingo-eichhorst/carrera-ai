"""Simulated SPI/GPIO, not a radio measurement. python3 -m unittest -v"""
import contextlib, io, unittest
from unittest.mock import patch, Mock
import pirf as p
import paar

class Fake:
    def __init__(self):
        self.reg = {7:b'\x0e'}
        self.high = self.is_active = False
        self.out, self.rx = [], []
        self.pending = None
    def off(self):
        self.high = False
    def on(self):
        self.high = True
        if self.pending is not None:
            self.out.append(self.pending)
            self.reg[7] = b'\x2e'
            self.pending = None
            self.is_active = True
    def xfer2(self, a):
        op, data = a[0],bytes(a[1:])
        result = self.reg[7] + bytes(len(data))
        if op == 0x27:
            self.reg[7]=bytes([self.reg[7][0] & ~data[0]])
            self.is_active=False
        elif 0x20<=op<0x40:
            self.reg[op & 31]=data
        elif op==0x17:
            self.is_active=bool(self.rx)
            return self.reg[7]+bytes([int(not self.rx)])
        elif op==0x61:
            return self.reg[7]+self.rx.pop(0)
        elif op==9:
            return self.reg[7]+bytes([self.reg[5][0]==40])
        elif op<0x20:
            return self.reg[7]+self.reg.get(op,b'\0')
        elif op==0xa0:
            self.pending=data
        elif op==0xe1:
            self.pending=None
        elif op==0xe2:
            self.rx.clear()
        return result

class RadioTests(unittest.TestCase):
    def setUp(self):
        self.f = Fake()
        self.r = p.Radio(self.f,self.f,self.f)
        self.r.reset()
        out=contextlib.redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__,None,None,None)
    def test_idle(self):
        self.assertFalse(self.f.high)
        self.assertEqual(self.f.reg[0],b'\x0c')
        self.assertEqual(self.f.reg[1],b'\0')
        self.assertFalse(self.f.out)
    def test_missing_spi(self):
        for byte in (0,255):
            self.f.xfer2=lambda data:[byte]*len(data)
            with self.assertRaises(OSError):
                self.r.reset()
    def test_rates(self):
        for rate,bits in ((250,32),(1000,0),(2000,8)):
            self.r.prepare(True,rate,40)
            self.assertEqual(self.f.reg[6],bytes([bits]))
            self.assertEqual(self.f.reg[0],b'\x0f')
            self.assertEqual(self.f.reg[10],self.f.reg[16])
            self.assertEqual(self.f.reg[17],b'\x08')
    def test_energy_only(self):
        got=self.r.scan(2)
        self.assertEqual(len(got),32)
        self.assertEqual(sum(got.values()),2)
        self.assertEqual(got[40],2)
        self.assertFalse(self.f.high or self.f.out)
        self.assertEqual(self.f.reg[1],b'\0')
    def test_pair(self):
        self.r.prepare(False,1000,40)
        p.transmit(self.r,3)
        self.assertEqual(self.f.out,[p.FRAME.pack(b'PiRA',n,3) for n in range(3)])
        self.f.rx=list(self.f.out)
        self.r.prepare(True,1000,40)
        self.assertEqual(p.listen(self.r,3),0)
        self.assertFalse(self.f.high)
    def test_gap_duplicate_foreign(self):
        self.f.rx=[b'12345678']+[p.FRAME.pack(b'PiRA',n,3) for n in (0,0,2)]
        self.assertEqual(p.listen(self.r,3),3)
    def test_timeout_ce_low(self):
        with patch.object(p,'monotonic',side_effect=[0,25]):
            with self.assertRaises(OSError):
                p.listen(self.r,1)
        self.assertFalse(self.f.high)
    def test_stop(self):
        self.r.prepare(True,250,10)
        self.f.on()
        self.r.shutdown()
        self.assertFalse(self.f.high)
        self.assertEqual(self.f.reg[0],b'\x0c')
    def test_limits(self):
        with self.assertRaises(ValueError):
            self.r.prepare(False,250,90)
        with self.assertRaises(ValueError):
            self.r.send(b'12345678')
        self.assertFalse(self.f.out)
    def test_cli_check(self):
        with patch.object(p,'hardware',return_value=contextlib.nullcontext(self.r)):
            self.assertEqual(p.main(['check']),0)
            self.assertFalse(self.f.high or self.f.out)
    def test_ssh_targets(self):
        self.assertEqual(paar.host('me@pi3.local'),'me@pi3.local')
        for s in ('-V','a b','a;echo','name@-x'):
            with self.assertRaises(paar.argparse.ArgumentTypeError):
                paar.host(s)
    def test_mac_directions(self):
        with patch('sys.argv',['paar.py','pi3','pi2','--alle']), patch.object(paar,'pair',return_value=0) as call, patch.object(paar.time,'sleep'):
            self.assertEqual(paar.main(),0)
            self.assertEqual([x.args[:3] for x in call.call_args_list],
                [(a,b,r) for a,b in [('pi3','pi2'),('pi2','pi3')] for r in (1000,250,2000)])
if __name__=='__main__':
    unittest.main()

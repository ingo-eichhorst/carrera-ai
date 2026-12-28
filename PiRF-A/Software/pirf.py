#!/usr/bin/env python3
"""PiRF A • nRF24L01+ hardware test. Only 'tx' transmits, using our test format."""
import argparse
from contextlib import contextmanager, ExitStack
from time import monotonic, sleep
import random
import struct
import sys

CE, IRQ = 22, 25                  # BCM • physical pins 15 and 22
RATES = {250: 0x20, 1000: 0x00, 2000: 0x08}  # RF_DR_LOW, RF_DR_HIGH
CHANNELS = tuple(range(10, 73, 2))
ADDRESS = bytes.fromhex("c3 5a 9c b6 4d")     # arbitrary lab address, SPI byte order
FRAME = struct.Struct("<4sHH")
MAGIC = b"PiRA"
CONFIG, EN_AA, EN_RXADDR, SETUP_AW, SETUP_RETR, RF_CH, RF_SETUP = range(7)
STATUS, RPD, RX_ADDR_P0, TX_ADDR, RX_PW_P0, FIFO_STATUS = 7, 9, 10, 16, 17, 23
CRC16, PWR_UP, PRIM_RX = 12, 2, 1
FLUSH_TX, FLUSH_RX, READ_RX, WRITE_TX, NOP = 0xe1, 0xe2, 0x61, 0xa0, 0xff

class Radio:
    def __init__(self, spi, ce, irq):
        self.spi, self.ce, self.irq = spi, ce, irq

    def cmd(self, op, data=b''):
        answer = self.spi.xfer2([op, *data])
        if len(answer) != len(data) + 1 or answer[0] & 0x80:
            raise OSError("Ungültige SPI-Antwort. 3V3, GND, CSN und MISO prüfen.")
        return bytes(answer)

    def read(self, reg):
        return self.cmd(reg, b'\xff')[1]

    def write(self, reg, data):
        self.cmd(0x20 | reg, [data] if isinstance(data, int) else data)

    def set_checked(self, reg, value, mask=255):
        self.write(reg, value)
        actual = self.read(reg)
        if (value ^ actual) & mask:
            raise OSError(f"Register 0x{reg:02x} erwartet 0x{value:02x}, gelesen 0x{actual:02x}."
                          " Verdrahtung, Versorgung und Modulversion prüfen.")

    def reset(self):
        self.ce.off()
        sleep(.002)
        self.set_checked(CONFIG, CRC16)        # power down, IRQ flags unmasked
        self.set_checked(EN_AA, 0)             # never reply automatically
        self.set_checked(SETUP_RETR, 0)
        self.set_checked(SETUP_AW, 3)          # five bytes
        self.set_checked(EN_RXADDR, 1)         # only pipe 0
        self.set_checked(0x1c, 0)              # DYNPD, fixed-length packets
        self.set_checked(0x1d, 0)              # FEATURE
        self.cmd(FLUSH_TX)
        self.cmd(FLUSH_RX)
        self.write(STATUS, 0x70)
        for ch in (10, 72, 40):
            self.set_checked(RF_CH, ch)
        if self.irq.is_active:
            raise OSError("IRQ bleibt Low. Verbindung J2.8 zu GPIO25 prüfen.")

    def rate(self, kbps):
        self.set_checked(RF_SETUP, RATES[kbps], 0xbe)   # -18 dBm, ignore obsolete bit 0

    def prepare(self, rx, kbps, channel):
        if kbps not in RATES or channel not in CHANNELS:
            raise ValueError("Datenrate oder Laborfrequenz außerhalb der Auswahlliste")
        self.ce.off()
        self.rate(kbps)
        self.set_checked(RF_CH, channel)
        for reg in (RX_ADDR_P0, TX_ADDR):
            self.write(reg, ADDRESS)
            if self.cmd(reg, bytes(5))[1:] != ADDRESS:
                raise OSError("Lesefehler bei der Laboradresse")
        self.set_checked(RX_PW_P0, FRAME.size)
        self.set_checked(CONFIG, CRC16 | PWR_UP | (PRIM_RX if rx else 0))
        sleep(.005)

    def shutdown(self):
        self.ce.off()
        self.write(CONFIG, CRC16)
        self.cmd(FLUSH_TX)
        self.cmd(FLUSH_RX)
        self.write(STATUS, 0x70)

    def scan(self, rounds):
        self.prepare(True, 1000, 10)
        hits = dict.fromkeys(CHANNELS, 0)
        order = list(CHANNELS)
        for _ in range(rounds):
            random.shuffle(order)             # reduce phase lock to periodic sources
            for ch in order:
                self.write(RF_CH, ch)
                self.ce.on()
                try:
                    sleep(.00035)             # RX settling + RPD detection
                finally:
                    self.ce.off()
                hits[ch] += self.read(RPD) & 1
            self.cmd(FLUSH_RX)
            self.write(STATUS, 0x40)
        return hits

    def send(self, payload):
        if len(payload) != FRAME.size or payload[:4] != MAGIC:
            raise ValueError("Nur PiRF-Testpakete zulässig")
        self.write(STATUS, 0x70)
        self.cmd(WRITE_TX, payload)
        self.ce.on()
        try:
            sleep(.00003)
        finally:
            self.ce.off()
        deadline = monotonic() + .03
        while monotonic() < deadline:
            status = self.cmd(NOP)[0]
            if status & 0x10:
                raise OSError("Unerwartetes MAX_RT")
            if status & 0x20:
                irq = self.irq.is_active
                self.write(STATUS, 0x20)
                return irq
            sleep(.0001)
        raise TimeoutError("Kein TX_DS. Bitte CE an BCM22 prüfen.")

    def receive(self):
        if self.read(FIFO_STATUS) & 1:
            return None
        irq = self.irq.is_active
        packet = self.cmd(READ_RX, bytes([NOP] * FRAME.size))[1:]
        self.write(STATUS, 0x40)
        return packet, irq

@contextmanager
def hardware():
    import spidev
    from gpiozero import OutputDevice, InputDevice
    with ExitStack() as stack:
        ce = OutputDevice(CE, initial_value=False)
        stack.callback(ce.close)
        irq = InputDevice(IRQ, pull_up=True)  # active low
        stack.callback(irq.close)
        spi = spidev.SpiDev()
        spi.open(0, 0)
        stack.callback(spi.close)
        spi.mode, spi.max_speed_hz = 0, 1_000_000
        radio = Radio(spi, ce, irq)
        try:
            radio.reset()
            yield radio
        finally:
            radio.shutdown()

def transmit(r, count):
    next_time = monotonic()
    late, worst, irq_count = 0, 0., 0
    for i in range(count):
        sleep(max(0, next_time - monotonic()))
        now = monotonic()
        jitter = now - next_time
        worst = max(worst, jitter)
        late += int(jitter > .002)
        irq_count += int(r.send(FRAME.pack(MAGIC, i, count)))
        next_time = max(next_time + .016, now + .012)
    print(f"TX {count} Pakete ohne ACK • IRQ {irq_count} • Start >2 ms verspätet {late}"
          f" • größte Verspätung {worst*1000:.2f} ms (Host)")
    if not irq_count:
        raise OSError("TX_DS, aber kein IRQ gesehen. Pin 22 prüfen.")

def listen(r, count):
    seen = set()
    duplicates = missed_irq = 0
    end = monotonic() + 15 + .025 * count
    r.ce.on()
    try:
        sleep(.001)
        print("RX BEREIT", flush=True)
        while monotonic() < end and len(seen) < count:
            result = r.receive()
            if result is None:
                sleep(.00065)
                continue
            packet, irq = result
            magic, index, total = FRAME.unpack(packet)
            if magic != MAGIC or total != count or index >= count:
                continue
            missed_irq += int(not irq)
            duplicates += int(index in seen)
            seen.add(index)
            if index == count - 1:
                break
    finally:
        r.ce.off()
    print(f"RX {len(seen)}/{count} eindeutig • fehlen {count-len(seen)}"
          f" • doppelt {duplicates} • ohne IRQ beobachtet {missed_irq}")
    if not seen or missed_irq == len(seen) + duplicates:
        raise OSError("Kein Empfang oder IRQ fehlt. Kanal, Datenrate, Anzahl und Pin 22 prüfen.")
    return 0 if len(seen) == count else 3

def bounded(low, high):
    def convert(s):
        x = int(s)
        if not low <= x <= high:
            raise argparse.ArgumentTypeError(f"erlaubt {low} bis {high}")
        return x
    return convert

def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='action', required=True)
    sub.add_parser('check', help='SPI-Register prüfen, CE bleibt Low')
    sub.add_parser('scan', help='Passive Energiemessung').add_argument('--rounds', type=bounded(1,5000), default=200)
    for mode in ('rx','tx'):
        p = sub.add_parser(mode, help='Eigene Testpakete '+('empfangen' if mode=='rx' else 'senden'))
        p.add_argument('--rate', type=int, choices=RATES, default=1000)
        p.add_argument('--channel', type=int, choices=CHANNELS, default=40)
        p.add_argument('--count', type=bounded(1,1000), default=200)
    a = cli.parse_args(args)
    with hardware() as r:
        if a.action == 'check':
            for rate in RATES:
                r.rate(rate)
                print(f"SPI OK • RF_SETUP {rate} kbit/s gesetzt und zurückgelesen")
            print("CE blieb Low. Funkstrecke und IRQ-Flanke separat mit rx / tx prüfen.")
        elif a.action == 'scan':
            hits = r.scan(a.rounds)
            print("RF_CH,MHz,RPD_hits,samples")
            for ch in CHANNELS:
                print(f"{ch},{2400+ch},{hits[ch]},{a.rounds}")
        else:
            r.prepare(a.action == 'rx', a.rate, a.channel)
            if a.action == 'rx':
                return listen(r, a.count)
            transmit(r, a.count)
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ImportError, ValueError, RuntimeError) as exc:
        print(f"PiRF • {exc}", file=sys.stderr)
        sys.exit(2)

"""Jukebox model shared by the golden (juke.asm) and C runs.

Time is counted in ticks: one tick per main-loop pass and one per pass of
the scan-lever loop. Inputs depend only on the tick, the scenario and the
DUT's own outputs, so two DUTs that behave the same see the same inputs.

Pin levels are the PIC's (see fw/core/juke_core.h).
"""

# key value -> (keypad column 0-3, row 0-2); from the asm's keys table
KEYPOS = {
    0x0: (0, 0), 0x3: (1, 0), 0x5: (2, 0), 0x8: (3, 0),
    0x1: (0, 1), 0x4: (1, 1), 0x6: (2, 1), 0x9: (3, 1),
    0x2: (0, 2),              0x7: (2, 2), 0xA: (3, 2),
}
COL_GRID_BIT = [2, 3, 4, 5]     # column n is driven by this PORTA bit
SLOTS = 80


class Mechanism:
    """Rock-Ola Max II (481) carousel as juke.asm assumes it behaves.

    A RUN pulse at home starts rotation; the carousel then turns on its own
    and stops when it reaches home again unless RUN is high. Each slot gives
    an ENCODER low window. PLAY while at a slot stops it for a record; when
    the record ends the carousel moves on. SIDE flips once per revolution.
    """

    def __init__(self, slot_ticks=40, enc_ticks=12, record_ticks=1500,
                 start_phase=0, side=0, moving=False):
        self.slot_ticks = slot_ticks
        self.enc_ticks = enc_ticks
        self.record_ticks = record_ticks
        self.rev = (SLOTS + 1) * slot_ticks
        self.phase = start_phase % self.rev
        self.side = side
        self.moving = moving
        self.playing = 0
        self.plays = []             # (tick, slot, side) the pickup dropped on

    def slot(self):
        return self.phase // self.slot_ticks

    def at_home(self):
        return self.slot() == 0

    def at_record(self):
        s, off = divmod(self.phase, self.slot_ticks)
        lo = (self.slot_ticks - self.enc_ticks) // 2
        return s >= 1 and lo <= off < lo + self.enc_ticks

    def step(self, run, play, tick):
        if self.playing:
            self.playing -= 1
            if not self.playing:
                self.moving = True
            return
        if play and self.at_record() and self.moving:
            self.moving = False
            self.playing = self.record_ticks
            self.plays.append((tick, self.slot(), self.side))
            return
        if not self.moving:
            if run:
                self.moving = True
            return
        nxt = (self.phase + 1) % self.rev
        if nxt == 0:
            self.side ^= 1
            if not run:
                self.phase = 0
                self.moving = False
                return
        self.phase = nxt


class Env:
    def __init__(self, scenario, mech_kw=None):
        self.sc = scenario
        self.t = 0
        self.mech = Mechanism(**(mech_kw or {}))
        self.porta = 0x3E
        self.portb = 0xFF
        self.portc = 0
        self.portd = 0
        self.trace = []

    # ---- inputs -----------------------------------------------------------
    def inputs(self):
        """Return the juke_core.h IN_* byte at the current tick."""
        t = self.t
        v = 0
        if self.sc.coin(t):
            v |= 1 << 0
        if self.mech.side:
            v |= 1 << 1
        if not self.mech.at_record():
            v |= 1 << 2
        if not self.mech.at_home():
            v |= 1 << 3
        if not self.sc.scan(t):
            v |= 1 << 4
        rows = 0b111
        k = self.sc.key(t)
        if k is not None:
            col, row = KEYPOS[k]
            if not (self.porta >> COL_GRID_BIT[col]) & 1:
                rows &= ~(1 << row)
        return v | rows << 5

    # ---- outputs ----------------------------------------------------------
    def out(self, port, value):
        if port == 'A':
            self.porta = value & 0x3E
        elif port == 'B':
            self.portb = value & 0xFF
        elif port == 'C':
            self.portc = value & 0x20
        elif port == 'D':
            self.portd = value & 0xF3

    def state(self):
        return (self.porta, self.portb, self.portc, self.portd)

    def tick(self, kind):
        """Called at the top of the main loop (0) or each scan poll (1)."""
        self.trace.append((self.t, kind) + self.state())
        self.mech.step(self.portd & 1, self.portd & 2, self.t)
        self.t += 1


class Scenario:
    """Timed inputs: coin pulses, key presses, scan-lever holds."""

    def __init__(self, coins=(), keys=(), scans=()):
        self.coins = list(coins)    # (start, length)
        self.keys = list(keys)      # (start, length, key)
        self.scans = list(scans)    # (start, length)

    @staticmethod
    def _in(spans, t):
        return any(s <= t < s + n for s, n in spans)

    def coin(self, t):
        return self._in(self.coins, t)

    def scan(self, t):
        return self._in(self.scans, t)

    def key(self, t):
        for s, n, k in self.keys:
            if s <= t < s + n:
                return k
        return None

    @classmethod
    def parse(cls, text):
        """Lines: `coin T LEN`, `key T LEN K`, `scan T LEN`, `select T D1 D2 D3`.

        `select` types three digits, each held 60 ticks, 1000 ticks apart (~0.5 s; the asm ignores keys for 240 loops after release).
        Times are ticks; K is 0-9 or R (reset).
        """
        sc = cls()
        for raw in text.splitlines():
            line = raw.split('#', 1)[0].split()
            if not line:
                continue
            op, args = line[0], line[1:]
            if op == 'coin':
                sc.coins.append((int(args[0]), int(args[1])))
            elif op == 'scan':
                sc.scans.append((int(args[0]), int(args[1])))
            elif op == 'key':
                k = 0xA if args[2].upper() == 'R' else int(args[2])
                sc.keys.append((int(args[0]), int(args[1]), k))
            elif op == 'select':
                t = int(args[0])
                for d in args[1:]:
                    k = 0xA if d.upper() == 'R' else int(d)
                    sc.keys.append((t, 60, k))
                    t += 1000
            else:
                raise ValueError(f'unknown scenario op {op!r}')
        return sc

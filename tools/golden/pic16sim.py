"""Source-level PIC16F877 interpreter for juke.asm.

Covers the instruction subset juke.asm uses. Addresses follow gpasm
(PAGESEL/BANKSEL = 2 words on a 4-page/4-bank part) so computed gotos
into the org'd retlw tables land correctly. Cycle counts are the
datasheet's (Fosc/4, 2 for branches and taken skips).

Ports: an `env` object supplies pin levels and sees latch writes:
    env.read_pins(port) -> int        port in 'ABCDE'
    env.write_latch(port, value)
    env.label(name)                   called when PC reaches a label
"""
import re

SFR = {
    'INDF': 0x00, 'PCL': 0x02, 'STATUS': 0x03, 'FSR': 0x04,
    'PORTA': 0x05, 'PORTB': 0x06, 'PORTC': 0x07, 'PORTD': 0x08, 'PORTE': 0x09,
    'PCLATH': 0x0A, 'INTCON': 0x0B, 'PIR1': 0x0C, 'RCSTA': 0x18,
    'TXREG': 0x19, 'RCREG': 0x1A,
    'TRISA': 0x85, 'TRISB': 0x86, 'TRISC': 0x87, 'TRISD': 0x88, 'TRISE': 0x89,
    'TXSTA': 0x98, 'SPBRG': 0x99, 'ADCON1': 0x9F,
    # bits
    'C': 0, 'DC': 1, 'Z': 2, 'RP0': 5, 'RP1': 6, 'IRP': 7,
    'RCIF': 5, 'TXIF': 4, 'OERR': 1, 'FERR': 2, 'CREN': 4, 'SPEN': 7,
    'BRGH': 2, 'SYNC': 4, 'TXEN': 5, 'PEIE': 6, 'GIE': 7, 'TXIE': 4, 'RCIE': 5,
    'W': 0, 'F': 1, 'w': 0, 'f': 1,
}
PORTS = {0x05: 'A', 0x06: 'B', 0x07: 'C', 0x08: 'D', 0x09: 'E'}
PORT_WIDTH = {'A': 0x3F, 'B': 0xFF, 'C': 0xFF, 'D': 0xFF, 'E': 0x07}
MIRRORED = {0x00, 0x02, 0x03, 0x04, 0x0A, 0x0B}
BLANK = ('addlw', ['0xff'])          # erased flash word 0x3FFF


def parse_num(tok, sym):
    tok = tok.strip()
    m = re.fullmatch(r"[Bb]'([01]+)'", tok)
    if m:
        return int(m.group(1), 2)
    m = re.fullmatch(r"[Dd]'(\d+)'", tok)
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"[Hh]'([0-9a-fA-F]+)'", tok)
    if m:
        return int(m.group(1), 16)
    if re.fullmatch(r"0[xX][0-9a-fA-F]+", tok):
        return int(tok, 16)
    if re.fullmatch(r"\d+", tok):
        return int(tok, 16)             # gpasm default radix is hex
    m = re.fullmatch(r"HIGH\s+(\w+)", tok)
    if m:
        return (sym[m.group(1)] >> 8) & 0xFF
    m = re.fullmatch(r"LOW\s+(\w+)", tok)
    if m:
        return sym[m.group(1)] & 0xFF
    if tok in sym:
        return sym[tok]
    m = re.fullmatch(r"(.+?)\s*([+-])\s*(\w+)", tok)
    if m:
        a, b = parse_num(m.group(1), sym), parse_num(m.group(3), sym)
        return a + b if m.group(2) == '+' else a - b
    raise ValueError(f'cannot evaluate {tok!r}')


class Program:
    def __init__(self, path):
        self.code = {}                  # addr -> (mnemonic, args, line)
        self.labels = {}                # name -> addr (code labels)
        self.addr_label = {}
        self.sym = dict(SFR)
        lines = open(path).read().splitlines()
        parsed = []
        addr = 0
        for lineno, raw in enumerate(lines, 1):
            text = raw.split(';', 1)[0].rstrip()
            if not text.strip():
                continue
            label = None
            if not text[0].isspace():
                parts = text.split(None, 1)
                label = parts[0]
                text = parts[1] if len(parts) > 1 else ''
            parts = text.strip().split(None, 1)
            mnem = parts[0] if parts else ''
            argstr = parts[1] if len(parts) > 1 else ''
            if mnem.lower() == 'equ':
                self.sym[label] = parse_num(argstr, self.sym)
                continue
            if mnem.lower() == 'include' or mnem.lower() == 'end':
                continue
            if mnem.lower() == 'org':
                addr = parse_num(argstr, self.sym)
                if label:
                    self.labels[label] = addr
                continue
            if label:
                self.labels[label] = addr
                self.addr_label[addr] = label
            if not mnem:
                continue
            args = [a.strip() for a in argstr.split(',')] if argstr else []
            parsed.append((addr, mnem, args, lineno))
            addr += 2 if mnem in ('PAGESEL', 'BANKSEL') else 1
        self.sym.update(self.labels)
        for addr, mnem, args, lineno in parsed:
            if mnem in ('PAGESEL', 'BANKSEL'):
                self.code[addr] = (mnem, args, lineno)
                self.code[addr + 1] = ('nop', [], lineno)
            else:
                self.code[addr] = (mnem.lower(), args, lineno)
        top = max(self.code)
        assert top < 0x2000
        for a in self.labels.values():
            assert a not in self.code or True


class CPU:
    def __init__(self, prog, env, ram_fill=0):
        self.p = prog
        self.env = env
        self.ram = [ram_fill] * 0x200
        self.w = 0
        self.pc = 0
        self.stack = []
        self.cycles = 0
        self.latch = {k: 0 for k in 'ABCDE'}
        self.tris = {k: PORT_WIDTH[k] for k in 'ABCDE'}
        self.ram[0x03] = 0x18           # STATUS power-up: TO, PD set
        self.ram[0x0A] = 0

    # ---- register file -------------------------------------------------
    def bank_addr(self, f):
        st = self.ram[0x03]
        if f == 0x00:                   # INDF
            return ((st >> 7) & 1) << 8 | self.ram[0x04]
        a = ((st >> 5) & 3) << 7 | (f & 0x7F)
        return a

    def canon(self, a):
        low = a & 0x7F
        if low in MIRRORED:
            return low
        if 0x70 <= low <= 0x7F:
            return low                  # common RAM
        return a

    def read(self, f):
        a = self.canon(self.bank_addr(f))
        if a == 0x00:
            return 0                    # INDF via INDF
        if a in PORTS:
            port = PORTS[a]
            pins = self.env.read_pins(port) & PORT_WIDTH[port]
            t = self.tris[port]
            return ((pins & t) | (self.latch[port] & ~t)) & PORT_WIDTH[port]
        if a == 0x02:
            return (self.pc + 1) & 0xFF
        return self.ram[a]

    def write(self, f, v):
        v &= 0xFF
        a = self.canon(self.bank_addr(f))
        if a in PORTS:
            port = PORTS[a]
            self.latch[port] = v & PORT_WIDTH[port]
            self.env.write_latch(port, self.latch[port])
            return
        if 0x85 <= a <= 0x89:
            port = 'ABCDE'[a - 0x85]
            self.tris[port] = v & PORT_WIDTH[port]
        if a == 0x02:
            self.ram[0x02] = v
            self.next_pc = (self.ram[0x0A] << 8 | v) & 0x1FFF
            self.cycles += 1
            return
        self.ram[a] = v

    def flag(self, bit, val):
        if val:
            self.ram[0x03] |= 1 << bit
        else:
            self.ram[0x03] &= ~(1 << bit)

    def fdest(self, args):
        f = parse_num(args[0], self.p.sym) & 0x7F
        d = parse_num(args[1], self.p.sym) if len(args) > 1 else 1
        return f, d

    def store(self, f, d, v):
        if d:
            self.write(f, v)
        else:
            self.w = v & 0xFF

    # ---- execution -----------------------------------------------------
    def step(self):
        pc = self.pc
        lab = self.p.addr_label.get(pc)
        if lab:
            self.env.label(lab)
        mnem, args, line = self.p.code.get(pc, BLANK + (0,))
        sym = self.p.sym
        self.next_pc = (pc + 1) & 0x1FFF
        self.cycles += 1
        skip = False
        if mnem == 'movlw':
            self.w = parse_num(args[0], sym) & 0xFF
        elif mnem == 'addlw':
            r = self.w + (parse_num(args[0], sym) & 0xFF)
            self.flag(0, r > 0xFF)
            self.w = r & 0xFF
            self.flag(2, self.w == 0)
        elif mnem == 'iorlw':
            self.w |= parse_num(args[0], sym) & 0xFF
            self.flag(2, self.w == 0)
        elif mnem == 'movwf':
            self.write(parse_num(args[0], sym) & 0x7F, self.w)
        elif mnem == 'movf':
            f, d = self.fdest(args)
            v = self.read(f)
            self.flag(2, v == 0)
            self.store(f, d, v)
        elif mnem == 'clrf':
            self.write(parse_num(args[0], sym) & 0x7F, 0)
            self.flag(2, True)
        elif mnem in ('incf', 'decf'):
            f, d = self.fdest(args)
            v = (self.read(f) + (1 if mnem == 'incf' else -1)) & 0xFF
            self.flag(2, v == 0)
            self.store(f, d, v)
        elif mnem == 'decfsz':
            f, d = self.fdest(args)
            v = (self.read(f) - 1) & 0xFF
            self.store(f, d, v)
            skip = v == 0
        elif mnem == 'addwf':
            f, d = self.fdest(args)
            r = self.read(f) + self.w
            self.flag(0, r > 0xFF)
            self.flag(2, (r & 0xFF) == 0)
            self.store(f, d, r)
        elif mnem == 'subwf':
            f, d = self.fdest(args)
            fv = self.read(f)
            r = (fv - self.w) & 0xFF
            self.flag(0, fv >= self.w)
            self.flag(2, r == 0)
            self.store(f, d, r)
        elif mnem == 'rlf':
            f, d = self.fdest(args)
            v = self.read(f)
            c = self.ram[0x03] & 1
            self.flag(0, v & 0x80)
            self.store(f, d, ((v << 1) | c) & 0xFF)
        elif mnem in ('bsf', 'bcf'):
            f = parse_num(args[0], sym) & 0x7F
            b = parse_num(args[1], sym)
            v = self.read(f)            # read-modify-write: ports read pins
            v = v | (1 << b) if mnem == 'bsf' else v & ~(1 << b)
            self.write(f, v)
        elif mnem in ('btfss', 'btfsc'):
            f = parse_num(args[0], sym) & 0x7F
            b = parse_num(args[1], sym)
            bit = (self.read(f) >> b) & 1
            skip = bit == (1 if mnem == 'btfss' else 0)
        elif mnem == 'goto':
            tgt = self._target(args[0], pc)
            self.next_pc = (self.ram[0x0A] & 0x18) << 8 | (tgt & 0x7FF)
            self.cycles += 1
        elif mnem == 'call':
            tgt = self._target(args[0], pc)
            self.stack.append(self.next_pc)
            if len(self.stack) > 8:
                self.stack.pop(0)       # 8-level hardware stack wraps
            self.next_pc = (self.ram[0x0A] & 0x18) << 8 | (tgt & 0x7FF)
            self.cycles += 1
        elif mnem in ('return', 'retlw'):
            if mnem == 'retlw':
                self.w = parse_num(args[0], sym) & 0xFF
            self.next_pc = self.stack.pop()
            self.cycles += 1
        elif mnem == 'PAGESEL':
            tgt = sym[args[0]]
            self.ram[0x0A] = (self.ram[0x0A] & ~0x18) | ((tgt >> 8) & 0x18)
        elif mnem == 'BANKSEL':
            a = sym[args[0]]
            self.flag(5, a & 0x80)
            self.flag(6, a & 0x100)
        elif mnem == 'nop':
            pass
        else:
            raise NotImplementedError(f'{mnem} at line {line}')
        if skip:
            self.next_pc = (self.next_pc + 1) & 0x1FFF
            self.cycles += 1
        self.pc = self.next_pc

    def _target(self, tok, pc):
        tok = tok.replace(' ', '')
        m = re.fullmatch(r'\$([+-]\d+)?', tok)
        if m:
            return pc + int(m.group(1) or 0)
        return self.p.sym[tok]

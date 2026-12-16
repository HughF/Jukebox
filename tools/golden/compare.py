#!/usr/bin/env python3
"""Run juke.asm (golden) and fw/core (C) side by side; compare every tick.

    compare.py SCENARIO.scn [--ticks N] [--lib PATH] [--mech k=v ...]
    compare.py --random N [--seed S]

Exit 0 when every output at every tick matches.
"""
import argparse
import ctypes
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from jukemodel import Env, Scenario          # noqa: E402
from pic16sim import CPU, Program            # noqa: E402

ASM = os.path.join(ROOT, 'juke.asm')
LIB = os.path.join(ROOT, 'fw', 'test', 'build', 'libjuke_host.so')


class GoldenEnv(Env):
    """Adapts the PIC's port reads/writes to the shared model."""

    def read_pins(self, port):
        v = self.inputs()
        if port == 'A':
            return v & 1
        if port == 'C':
            return (v >> 1) & 0x0F
        if port == 'E':
            return (v >> 5) & 0x07
        return 0

    def write_latch(self, port, value):
        if port == 'C':
            value &= 0x20
        self.out(port, value)

    def label(self, name):
        if name == 'main':
            self.tick(0)
        elif name == 'chkscan':
            self.tick(1)


def fast_delay(cpu, prog):
    """Skip the `delay` busy loop: same end state and cycle count."""
    if cpu.pc != prog.labels['delay']:
        return False
    cpu.ram[prog.sym['n']] = 0
    cpu.ram[prog.sym['m']] = 0
    cpu.w = 0
    cpu.cycles += DELAY_CYCLES
    cpu.pc = cpu.stack.pop()
    return True


DELAY_CYCLES = 2 + 2 + 254 * 3 + 2 + 2 + 2   # movlw/movwf, inner loop, decfsz n, retlw


def run_golden(sc, ticks, mech):
    prog = Program(ASM)
    env = GoldenEnv(sc, mech)
    cpu = CPU(prog, env)
    while env.t < ticks:
        if not fast_delay(cpu, prog):
            cpu.step()
    return env, cpu


def run_c(sc, ticks, mech, lib_path, free_play=False):
    lib = ctypes.CDLL(lib_path)
    env = Env(sc, mech)
    IN = ctypes.CFUNCTYPE(ctypes.c_uint8)
    OUT = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_int)
    TICK = ctypes.CFUNCTYPE(None, ctypes.c_int)

    class Stop(Exception):
        pass

    def tick(kind):
        env.tick(kind)

    cbs = (IN(env.inputs), OUT(lambda p, v: env.out(chr(p), v)), TICK(tick))
    lib.host_set_callbacks(*cbs)
    lib.juke_set_free_play(1 if free_play else 0)
    lib.juke_init()
    while env.t < ticks:
        lib.juke_step()
    return env


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def fmt(row):
    t, kind, pa, pb, pc, pd = row
    return f't={t:6d} {"main" if kind == 0 else "scan"} A={pa:02x} B={pb:02x} C={pc:02x} D={pd:02x}'


def compare(sc, ticks, mech, lib, quiet=False, expect=None):
    g, cpu = run_golden(sc, ticks, mech)
    c = run_c(sc, ticks, mech, lib)
    if expect is not None:
        got = [(slot, side) for _, slot, side in g.mech.plays]
        if got != expect:
            print(f'PLAYS golden {got} != expected {expect}')
            return False
    n = min(len(g.trace), len(c.trace))
    d = first_diff(g.trace[:n], c.trace[:n])
    if d is None:
        if not quiet:
            loops = sum(1 for r in g.trace if r[1] == 0)
            print(f'OK  {n} ticks, {loops} loops, {cpu.cycles / max(loops, 1):.0f} cycles/loop'
                  f' ({cpu.cycles / max(loops, 1) / 1000:.3f} ms at 4 MHz),'
                  f' plays golden={g.mech.plays} c={c.mech.plays}')
        return True
    print(f'DIFF at tick index {d}')
    for i in range(max(0, d - 4), min(n, d + 3)):
        mark = '>>' if i == d else '  '
        print(f'{mark} asm {fmt(g.trace[i])}\n{mark} c   {fmt(c.trace[i])}')
    return False


def free_play_check(sc, ticks, mech, lib, expect):
    """Free play departs from juke.asm, so there is no golden run: check the
    C core's plays, that the credit digits (grid bit 1/2) stay blank and that
    ADD MORE COINS (RD7, lit low) never lights."""
    c = run_c(sc, ticks, mech, lib, free_play=True)
    got = [(slot, side) for _, slot, side in c.mech.plays]
    lit = [r for r in c.trace if r[1] == 0 and (not r[2] & 0x02 or not r[2] & 0x04) and r[3] != 0xFF]
    coins = [r for r in c.trace if not r[5] & 0x80]
    ok = got == (expect or [])
    good = ok and not lit and not coins
    print(f'{"OK " if good else "BAD"} free play: plays {got}'
          f'{"" if ok else f" != expected {expect}"}'
          f'{f", credit digits lit at {len(lit)} ticks" if lit else ""}'
          f'{f", ADD MORE COINS lit at {len(coins)} ticks" if coins else ""}')
    return good


def random_scenario(rng, ticks):
    sc = Scenario()
    t = rng.randrange(50, 400)
    while t < ticks - 500:
        r = rng.random()
        if r < 0.25:
            sc.coins.append((t, rng.randrange(1, 400)))
        elif r < 0.85:
            sc.keys.append((t, rng.randrange(1, 300), rng.choice(list(range(10)) + [0xA])))
        elif r < 0.92:
            sc.scans.append((t, rng.randrange(1, 600)))
        else:
            # coin then a whole valid selection
            sc.coins.append((t, 20))
            tt = t + 300
            for k in (rng.choice((1, 2)), rng.randrange(10), rng.randrange(8)):
                sc.keys.append((tt, 60, k))
                tt += 1000
            t = tt
        t += rng.randrange(20, 800)
    return sc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('scenario', nargs='?')
    ap.add_argument('--ticks', type=int, default=20000)
    ap.add_argument('--lib', default=LIB)
    ap.add_argument('--random', type=int, default=0)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--mech', nargs='*', default=[])
    a = ap.parse_args()
    mech = {k: int(v) for k, v in (kv.split('=') for kv in a.mech)}
    if a.random:
        rng = random.Random(a.seed)
        bad = 0
        for i in range(a.random):
            m = dict(mech)
            m.setdefault('start_phase', rng.randrange(0, 81 * 40))
            m.setdefault('side', rng.randrange(2))
            m.setdefault('moving', rng.random() < 0.5)
            sc = random_scenario(rng, a.ticks)
            if not compare(sc, a.ticks, m, a.lib, quiet=True):
                print(f'  random case {i} (seed {a.seed}) mech={m}')
                bad += 1
                break
        print(f'random: {a.random - bad}/{a.random} identical' if not bad else 'random: FAIL')
        sys.exit(1 if bad else 0)
    text = open(a.scenario).read()
    sc = Scenario.parse(text)
    expect = None
    for line in text.splitlines():
        if line.startswith('# plays:'):
            expect = [tuple(int(x) for x in p.split('/')) for p in line[8:].split()]
    if '# mode: free-play' in text:
        sys.exit(0 if free_play_check(sc, a.ticks, mech, a.lib, expect) else 1)
    sys.exit(0 if compare(sc, a.ticks, mech, a.lib, expect=expect) else 1)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Compare KiCad's exported netlist with the netlist defined in gen_capture.py.

usage: check_netlist.py build/jukebox.net build/intended_nets.json
Every (ref, pin) must sit on a KiCad net whose members are exactly the pins
the generator assigned to that net name; NC pins must be alone.
"""
import json, sys, os
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import parse, find, findall

net = parse(open(sys.argv[1]).read())
want = json.load(open(sys.argv[2]))
got_pin = {}
got_net = {}
for n in findall(find(net, 'nets'), 'net'):
    name = str(find(n, 'name')[1]).split('/')[-1]   # local nets are /<sheet>/<name>
    nodes = {(str(find(x, 'ref')[1]), str(find(x, 'pin')[1])) for x in findall(n, 'node')}
    got_net[name] = nodes
    for k in nodes:
        got_pin[k] = name
want_net = defaultdict(set)
for ref, pins in want.items():
    for pin, nm in pins.items():
        if nm:
            want_net[nm].add((ref, pin))
err = 0
for nm, nodes in want_net.items():
    if nm not in got_net:
        print('MISSING net', nm); err += 1; continue
    if got_net[nm] != nodes:
        print('NET', nm, 'extra', sorted(got_net[nm] - nodes), 'missing', sorted(nodes - got_net[nm])); err += 1
for ref, pins in want.items():
    for pin, nm in pins.items():
        if nm is None and (ref, pin) in got_pin:
            members = got_net[got_pin[(ref, pin)]]
            if len({m for m in members if m != (ref, pin)} - {(ref, q) for q in pins if pins[q] is None}) > 0:
                print('NC pin connected', ref, pin, got_pin[(ref, pin)]); err += 1
comps = {str(find(c, 'ref')[1]) for c in findall(find(net, 'components'), 'comp')}
if comps != set(want):
    print('component set differs', sorted(comps ^ set(want))); err += 1
print('netlist check: %d nets, %d parts, %d problems' % (len(want_net), len(want), err))
sys.exit(1 if err else 0)

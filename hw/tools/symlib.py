"""Load KiCad symbols (with `extends` flattened) and extract pin geometry."""
import copy, os
from sexp import parse, find, findall, walk, QStr

KLIB = os.path.expanduser('~/.local/share/kicad/8.0/symbols/kicad-symbols')
_cache = {}

def _load(path):
    if path not in _cache:
        with open(path) as f:
            _cache[path] = parse(f.read())
    return _cache[path]

def lib_path(lib):
    if lib == 'jukebox':
        return os.environ.get('JUKEBOX_SYMLIB')
    return os.path.join(KLIB, lib + '.kicad_sym')

def get_symbol(libid):
    """Return a flattened (symbol "Lib:Name" ...) ready for lib_symbols."""
    lib, name = libid.split(':')
    root = _load(lib_path(lib))
    syms = {s[1]: s for s in findall(root, 'symbol')}
    s = copy.deepcopy(syms[name])
    ext = find(s, 'extends')
    if ext:
        parent = copy.deepcopy(syms[ext[1]])
        pname = parent[1]
        # body + pins from parent, properties from child
        body = [x for x in parent[2:] if isinstance(x, list) and x[0] == 'symbol']
        for b in body:
            b[1] = QStr(b[1].replace(pname, name, 1))
        flags = [x for x in parent[2:] if isinstance(x, list) and x[0] in
                 ('pin_numbers', 'pin_names', 'exclude_from_sim', 'in_bom', 'on_board', 'power')]
        props = [x for x in s[2:] if isinstance(x, list) and x[0] == 'property']
        s = ['symbol', QStr(name)] + flags + props + body
    s[1] = QStr(libid)
    # placeholder "~" text upsets ERC lib comparisons
    for p in walk(s, 'property'):
        if p[1] in ('Datasheet',) and p[2] == '~':
            p[2] = QStr('')
    for nm in walk(s, 'name') + walk(s, 'number'):
        if len(nm) > 1 and nm[1] == '~':
            nm[1] = QStr('')
    return s

def pins(sym):
    """list of dict(number,name,type,x,y,angle,length,unit) — symbol coords (y up)."""
    out = []
    for sub in findall(sym, 'symbol'):
        nm = sub[1]
        parts = nm.rsplit('_', 2)
        unit = int(parts[-2]) if len(parts) >= 3 and parts[-2].isdigit() else 0
        for p in findall(sub, 'pin'):
            at = find(p, 'at')
            out.append(dict(
                number=str(find(p, 'number')[1]),
                name=str(find(p, 'name')[1]),
                type=p[1], x=float(at[1]), y=float(at[2]),
                angle=float(at[3]) if len(at) > 3 else 0.0,
                length=float(find(p, 'length')[1]),
                unit=unit, hidden='hide' in p))
    return out

def prop(sym, key):
    for p in findall(sym, 'property'):
        if p[1] == key:
            return str(p[2])
    return None

"""Minimal KiCad S-expression reader/writer.

Lists are Python lists; atoms are str. Quoted strings are kept as
QStr (a str subclass) so they round-trip with quotes.
"""
import re

class QStr(str):
    pass

_tok = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)

def parse(text):
    stack = [[]]
    pos = 0
    n = len(text)
    while pos < n:
        m = _tok.match(text, pos)
        if not m:
            if text[pos:].strip() == '':
                break
            raise ValueError('bad sexpr at %d: %r' % (pos, text[pos:pos+40]))
        pos = m.end()
        if m.group(1):
            stack.append([])
        elif m.group(2):
            top = stack.pop()
            stack[-1].append(top)
        elif m.group(3) is not None:
            stack[-1].append(QStr(_unesc(m.group(3))))
        else:
            stack[-1].append(m.group(4))
    assert len(stack) == 1, 'unbalanced'
    return stack[0][0] if len(stack[0]) == 1 else stack[0]

_ESC = {'n': '\n', 't': '\t', '"': '"', '\\': '\\'}

def _unesc(s):
    return re.sub(r'\\(.)', lambda m: _ESC.get(m.group(1), m.group(1)), s)

def q(s):
    return QStr(s)

def _atom(a):
    if isinstance(a, QStr):
        return '"' + a.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'
    if isinstance(a, float):
        s = ('%.4f' % a).rstrip('0').rstrip('.')
        return '0' if s in ('-0', '') else s
    if isinstance(a, bool):
        return 'yes' if a else 'no'
    return str(a)

def dumps(e, indent=0):
    if not isinstance(e, list):
        return _atom(e)
    # short lists on one line
    if all(not isinstance(x, list) for x in e):
        return '(' + ' '.join(_atom(x) for x in e) + ')'
    pad = '\t' * (indent + 1)
    parts = []
    head = []
    for x in e:
        if not isinstance(x, list) and not parts:
            head.append(_atom(x))
        else:
            parts.append(x)
    s = '(' + ' '.join(head)
    for x in parts:
        s += '\n' + pad + dumps(x, indent + 1)
    s += '\n' + '\t' * indent + ')'
    return s

def find(e, key):
    """first child list whose head == key"""
    for x in e:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None

def findall(e, key):
    return [x for x in e if isinstance(x, list) and x and x[0] == key]

def walk(e, key):
    """all descendant lists with head == key"""
    out = []
    if isinstance(e, list):
        if e and e[0] == key:
            out.append(e)
        for x in e:
            if isinstance(x, list):
                out.extend(walk(x, key))
    return out

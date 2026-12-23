"""Supplemental, conservative code-site comparison; never executes package code.

Correspondence is operational: unique named children within corresponding parents.
Names are identity anchors, not evidence of semantic equivalence. Anonymous and
duplicate sites are unresolved. This is not independent source-pair adjudication.
"""
import collections
import dis
import io
import marshal
import types

try:
    from . import worker
except ImportError:  # isolated worker directory
    import worker


POLICY = 'unique-parent-name-v1'


def sites(code):
    return [(str(i), c) for i, c in enumerate(code.co_consts)
            if isinstance(c, types.CodeType)]


def align(left, right):
    pairs, unmatched = [], []

    def visit(a, b, ka, kb, path):
        pairs.append((ka, kb, path, a, b))
        aa, bb = collections.defaultdict(list), collections.defaultdict(list)
        for table, code in ((aa, a), (bb, b)):
            for slot, child in sites(code):
                table[child.co_name].append((slot, child))
        for name in sorted(aa.keys() | bb.keys()):
            x, y = aa[name], bb[name]
            if len(x) == len(y) == 1 and not name.startswith('<'):
                visit(x[0][1], y[0][1], ka+'/'+x[0][0], kb+'/'+y[0][0], path+[name])
            else:
                # One-sided names are not asserted to be additions: renames can
                # produce exactly this observation. Descendants remain unresolved.
                unmatched.append(dict(parent=path, name=name, left=len(x), right=len(y),
                                      reason='one_sided' if not x or not y else 'ambiguous'))
    visit(left, right, 'module', 'module', ['<module>'])
    return pairs, unmatched


def resolved_instructions(code):
    """Resolve table operands, preserving known packed opcode flags.

    Unknown operand encodings yield unknown rather than guessed equivalence.
    Jump targets remain logical instruction positions, not raw byte offsets.
    """
    ins = list(dis.get_instructions(code))
    logical = {i.offset: n for n, i in enumerate(ins)}
    logical[len(code.co_code)] = len(ins)
    jumps = set(getattr(dis, 'hasjump', ())) | set(dis.hasjabs) | set(dis.hasjrel)
    ops = []
    for i in ins:
        arg = i.arg
        if i.opcode in jumps:
            arg = ['target', logical[i.argval]]
        elif i.opcode in dis.hasconst:
            if i.opname == 'LOAD_COMMON_CONSTANT':
                # Index into the interpreter's fixed common-constant table.
                ops.append((i.opname, i.arg))
                continue
            value = i.argval if i.opname == 'LOAD_SMALL_INT' else code.co_consts[i.arg]
            if isinstance(value, types.CodeType):
                # Name alone cannot establish which duplicate code was loaded.
                siblings = [c for _, c in sites(code) if c.co_name == value.co_name]
                if len(siblings) != 1 or value.co_name.startswith('<'):
                    return None
            arg = ['constant', worker.constant(value)]
        elif i.opcode in dis.hasname:
            shifts = {'LOAD_GLOBAL': 1 if hasattr(code, 'co_exceptiontable') else 0,
                      'LOAD_ATTR': 1 if __import__('sys').version_info >= (3, 12) else 0,
                      'LOAD_SUPER_ATTR': 2}
            shift = shifts.get(i.opname, 0)
            index = i.arg >> shift
            if index >= len(code.co_names) or code.co_names[index] != i.argval:
                return None
            arg = ['name', i.argval, i.arg & ((1 << shift)-1)]
        elif i.opcode in dis.haslocal:
            if i.arg >= len(code.co_varnames) or code.co_varnames[i.arg] != i.argval:
                return None
            arg = ['local', i.argval]
        elif i.opcode in dis.hasfree:
            if not isinstance(i.argval, str):
                return None
            arg = ['free', i.argval]
        ops.append((i.opname, arg))
    return ops


def compare_codes(left, right):
    a, b = worker.snapshot(left), worker.snapshot(right)
    original = worker.compare(a, b)
    pairs, unmatched = align(left, right)
    properties = {}
    for field in worker.STRICT:
        witnesses, unknown = [], 0
        for ka, kb, path, ca, cb in pairs:
            if field == 'instructions':
                x, y = resolved_instructions(ca), resolved_instructions(cb)
                if x is None or y is None:
                    unknown += 1
                    continue
                different = x != y
            else:
                different = a[field][ka] != b[field][kb]
            if different:
                witnesses.append(path)
        incomplete = bool(unmatched or unknown)
        state = ('changed_partial' if incomplete else 'changed_complete') if witnesses else (
            'unresolved' if incomplete else 'unchanged_complete')
        properties[field] = dict(state=state, changed_sites=len(witnesses),
                                 unknown_sites=unknown, witness=witnesses[:3])
    ia, ib = a['imports'], b['imports']
    imports = {}
    for label, transform in (
            ('name_level_set', lambda rows: set((level, name) for _, level, name in rows)),
            ('name_level_multiset', lambda rows: collections.Counter((level, name) for _, level, name in rows)),
            ('scoped_multiset', lambda rows: collections.Counter(rows))):
        imports[label] = None if ia is None or ib is None else int(transform(ia) == transform(ib))
    return dict(policy=POLICY, original={k: original[k] for k in worker.FIELDS+('strict',)},
                matched_sites=len(pairs), shifted_sites=sum(ka != kb for ka,kb,*_ in pairs),
                unmatched_groups=len(unmatched), unmatched=unmatched[:12],
                properties=properties, imports=imports)


def evaluate(pyc, source, ordinal, primary):
    row = dict(opt=primary, source_sha=worker.sha(source), source_ordinal=ordinal)
    try:
        if len(pyc) < 16 or pyc[:4] != worker.MAGIC:
            raise ValueError('header_changed')
        stream = io.BytesIO(pyc[16:])
        code = marshal.load(stream)
        if not isinstance(code, types.CodeType) or stream.read(1):
            raise ValueError('not_one_code_object')
        rebuilt = compile(source, '<rq2>', 'exec', flags=0, dont_inherit=True, optimize=primary)
        row.update(compare_codes(code, rebuilt))
        row['status'] = 'compared'
    except Exception as ex:
        row.update(status='comparison_error', error=worker.describe(ex))
    return [row]


def main():
    import json
    import resource
    import sys
    # Same isolation budgets as the frozen primary measurement, recorded by runner.
    resource.setrlimit(resource.RLIMIT_AS, (1536*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CPU, (120,120))
    resource.setrlimit(resource.RLIMIT_FSIZE, (32*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    worker.evaluate = evaluate
    for item in worker.run(json.load(sys.stdin), sys.argv[1], sys.argv[2]):
        print(worker.encoded(item).decode(), flush=True)


if __name__ == '__main__':
    main()

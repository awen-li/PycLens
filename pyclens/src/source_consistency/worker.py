"""Disposable CPython worker. Only run on corpus files via the sandbox launcher."""
import collections
import contextlib
import dis
import hashlib
import importlib.util
import io
import json
import marshal
import os
import resource
import struct
import sys
import tarfile
import types
import zipfile

LIMIT = 16 * 1024 * 1024
MAGIC = importlib.util.MAGIC_NUMBER
FIELDS = ('signature', 'bindings', 'constants', 'instructions', 'branches',
          'exceptions', 'stack', 'locations', 'scopes', 'imports')
STRICT = FIELDS[:7]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, ensure_ascii=True, separators=(',', ':'), sort_keys=True).encode()


def canonical(name):
    name = name.replace('\\', '/')
    while name.startswith('./'):
        name = name[2:]
    return name.rstrip('/')


def constant(x):
    t = type(x)
    if t is types.CodeType:
        return ['child', x.co_name]
    if t is tuple:
        return ['tuple', [constant(v) for v in x]]
    if t is frozenset:
        return ['frozenset', sorted([constant(v) for v in x], key=encoded)]
    if t is float:
        return ['float', struct.pack('>d', x).hex()]
    if t is complex:
        return ['complex', struct.pack('>dd', x.real, x.imag).hex()]
    if t is bytes:
        return ['bytes', x.hex()]
    if t is int:
        return ['int', hex(x)]
    if t in (str, bool) or x is None:
        return [t.__name__, x]
    if x is Ellipsis:
        return ['ellipsis']
    raise ValueError('unsupported_constant')


def snapshot(top):
    result = {k: {} for k in FIELDS}
    scopes, imports = [], []
    jumps = set(getattr(dis, 'hasjump', ())) | set(dis.hasjabs) | set(dis.hasjrel)
    imports_complete = True

    def visit(c, key, parents):
        nonlocal imports_complete
        path = parents + (c.co_name,)
        sig = (c.co_name, getattr(c, 'co_qualname', None), c.co_argcount,
               c.co_posonlyargcount, c.co_kwonlyargcount, c.co_flags, c.co_nlocals)
        if parents:
            scopes.append(path)
        names = (c.co_varnames, c.co_names, c.co_cellvars, c.co_freevars)
        ins = list(dis.get_instructions(c))
        logical = {i.offset: n for n, i in enumerate(ins)}
        logical[len(c.co_code)] = len(ins)
        ops, edges = [], []
        for n, i in enumerate(ins):
            if i.opname.startswith('<') or i.opname == 'CACHE':
                raise ValueError('unknown_instruction')
            if i.opcode in jumps:
                if i.argval not in logical:
                    raise ValueError('unknown_jump_target')
                arg = ['target', logical[i.argval]]
                edges.append((n, i.opname, logical[i.argval]))
            else:
                arg = i.arg
            ops.append((i.opname, arg))
            if i.opname == 'IMPORT_NAME':
                if (n < 2 or ins[n-2].opname not in ('LOAD_CONST','LOAD_SMALL_INT')
                        or type(ins[n-2].argval) is not int
                        or not isinstance(i.argval, str)):
                    imports_complete = False
                else:
                    imports.append((path, ins[n-2].argval, i.argval))
        if hasattr(c, 'co_exceptiontable'):
            exc = (c.co_exceptiontable.hex(),
                   [(logical[e.start], logical[e.end], logical[e.target], e.depth, e.lasti)
                    for e in dis.Bytecode(c).exception_entries])
        else:
            # Pre-3.11 exception setup also participates in instruction comparison.
            exc = [(n, op, arg) for n, (op, arg) in enumerate(ops)
                   if op.startswith(('SETUP_', 'POP_EXCEPT', 'END_FINALLY', 'RERAISE', 'WITH_'))]
        loc = (c.co_filename, c.co_firstlineno,
               (c.co_linetable if hasattr(c, 'co_linetable') else c.co_lnotab).hex())
        for field, data in zip(FIELDS[:8], (sig, names, [constant(x) for x in c.co_consts],
                                          ops, edges, exc, c.co_stacksize, loc)):
            result[field][key] = sha(encoded(data))
        for idx, child in enumerate(c.co_consts):
            if type(child) is types.CodeType:
                visit(child, key + '/' + str(idx), path)
    visit(top, 'module', ())
    result['scopes'] = sorted(scopes)
    result['imports'] = sorted(imports) if imports_complete else None
    return result


def compare(a, b):
    flags, evidence = {}, {}
    for k in FIELDS:
        x, y = a[k], b[k]
        if x is None or y is None:
            flags[k] = None
            continue
        flags[k] = int(x == y)
        if x == y:
            continue
        if isinstance(x, dict):
            different = sorted(t for t in x.keys() | y.keys() if x.get(t) != y.get(t))
            t = different[0]
            evidence[k] = [len(different), t, x.get(t), y.get(t)]
        else:
            u, v = collections.Counter(x), collections.Counter(y)
            evidence[k] = [list((u-v).elements())[:3], list((v-u).elements())[:3]]
    flags['strict'] = int(all(flags[k] for k in STRICT))
    raw = encoded(evidence)
    flags['evidence'] = evidence if len(raw) <= 4096 else {'truncated': True, 'digest': sha(raw)}
    return flags


def describe(ex):
    return type(ex).__name__ + ': ' + str(ex)[:160]


def evaluate(pyc, src, src_ord, primary):
    common = {'source_sha': sha(src), 'source_ordinal': src_ord, 'source_size': len(src)}
    if len(pyc) < 16 or pyc[:4] != MAGIC:
        return [dict(common, opt=primary, status='invalid_header')]
    flags = int.from_bytes(pyc[4:8], 'little')
    if flags not in (0, 1, 3):
        return [dict(common, opt=primary, status='unsupported_header')]
    common['header_type'] = {0:'timestamp', 1:'unchecked_hash', 3:'checked_hash'}[flags]
    common['hash_match'] = int(importlib.util.source_hash(src) == pyc[8:16]) if flags else None
    common['size_match'] = None if flags else int(len(src) == int.from_bytes(pyc[12:16], 'little'))
    common['payload_sha'] = sha(pyc[16:])
    buf = io.BytesIO(pyc[16:])
    try:
        code = marshal.load(buf)
        if type(code) is not types.CodeType or buf.read(1):
            raise ValueError('not_one_code_object')
        common['shipped_filename_sha'] = sha(encoded(code.co_filename))
        ref = snapshot(code)
    except Exception as ex:
        return [dict(common, opt=primary, status='reference_error', error=describe(ex))]
    records = []
    for opt in (0, 1, 2):
        row = dict(common, opt=opt)
        records.append(row)
        try:
            rebuilt = compile(src, '<rq2>', 'exec', flags=0, dont_inherit=True, optimize=opt)
        except Exception as ex:
            row.update(status='compile_error', error=describe(ex))
            continue
        try:
            data = marshal.dumps(rebuilt)
            row.update(compiled_sha=sha(data), raw_equal=int(data == pyc[16:]))
            row.update(compare(ref, snapshot(rebuilt)))
            row['status'] = 'compared'
        except Exception as ex:
            row.update(status='comparison_error', error=describe(ex))
    return records


@contextlib.contextmanager
def members(file, iszip):
    if iszip:
        with zipfile.ZipFile(file) as z:
            yield ((i, t.filename, t.file_size, not t.is_dir() and
                    (t.external_attr >> 16) & 0o170000 in (0, 0o100000),
                    lambda t=t: z.open(t)) for i, t in enumerate(z.infolist()))
    else:
        with tarfile.open(file, 'r|*') as z:
            def stream():
                for i, t in enumerate(z):
                    yield i, t.name, t.size, t.isfile(), lambda t=t: z.extractfile(t)
                    z.members.clear()
            yield stream()


def select(file, spec, slots, local):
    h = hashlib.sha256()
    with open(file, 'rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    if h.hexdigest() != spec['digest']:
        raise ValueError('archive_digest_changed')
    found = {}
    total = 0
    with members(file, spec['zip']) as iterator:
        for i, path, size, regular, read in iterator:
            if i >= 200000:
                raise ValueError('member_limit')
            for key in ((i, canonical(path)) if local else (i,)):
                if key not in slots:
                    continue
                if key in found:
                    found[key] = 'ambiguous_member'
                    continue
                if not regular or size > LIMIT or size < 0:
                    found[key] = 'member_excluded'
                    continue
                if isinstance(key, int) and path != slots[key]:
                    found[key] = 'ordinal_path_conflict'
                    continue
                if total + size > 192 * 1024**2:
                    found[key] = 'batch_byte_limit'
                    continue
                with read() as f:
                    data = f.read(size+1)
                total += len(data)
                found[key] = (i, data) if len(data) == size else 'short_read'
    return found


def run(job, subject, source):
    rows = job['rows']
    local = job['local']
    target = {r['ordinal']:r['raw'] for r in rows}
    src = {(r['source_path'] if local else r['source_ordinal']):r['source_path'] for r in rows}
    try:
        b = select(subject, job['subject'], {**target, **src} if local else target, local)
        s = b if local else select(source, job['source'], src, False)
    except Exception as ex:
        for r in rows:
            yield r['id'], [dict(status='archive_error', opt=r['primary_opt'], error=describe(ex))]
        return
    for r in rows:
        x = b.get(r['ordinal'], 'missing_bytecode_member')
        y = s.get(r['source_path'] if local else r['source_ordinal'], 'missing_source_member')
        why = x if isinstance(x, str) else y if isinstance(y, str) else None
        if why is None and sha(x[1]) != r['sha']:
            why = 'bytecode_digest_changed'
        if why:
            yield r['id'], [dict(status=why, opt=r['primary_opt'])]
        else:
            yield r['id'], evaluate(x[1], y[1], y[0], r['primary_opt'])


if __name__ == '__main__':
    # The launcher adds mount, process and network isolation for corpus inputs.
    resource.setrlimit(resource.RLIMIT_AS, (1536*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CPU, (120,120))
    resource.setrlimit(resource.RLIMIT_FSIZE, (32*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    for item in run(json.load(sys.stdin), sys.argv[1], sys.argv[2]):
        print(encoded(item).decode(), flush=True)

"""Compare trusted, self-contained controls with the archived PycLens RQ2 worker."""
import csv, dis, hashlib, importlib.util, marshal, platform, sys, types
from pathlib import Path
from . import worker

BASE='def count(items):\n    return len(items)\n'
CASES={
    'identical': BASE,
    'comment': '# comment\n'+BASE,
    'module_docstring': '"""Count items."""\n'+BASE,
    'module_constant': 'MODE="default"\n'+BASE,
    'guard': BASE.replace('len(items)','len(items) if items else 0'),
    'new_handler': 'def count(items):\n    try:\n        return len(items)\n    except TypeError:\n        return 0\n'
}
def cmp(a,b):
    return worker.compare(worker.snapshot(a),worker.snapshot(b))
def changed(v):
    return [k for k in worker.STRICT if v[k]==0]
def child(co):
    [(slot,body)]=[(i,x) for i,x in enumerate(co.co_consts) if isinstance(x,types.CodeType)]
    return slot,body
def code(src,level):
    return compile(src,'<rq2>','exec',dont_inherit=True,optimize=level)
def rows():
    worker_id=hashlib.sha256(Path(worker.__file__).read_bytes()).hexdigest()
    for level in (0,1,2):
        a=code(BASE,level)
        left,func=child(a)
        header=importlib.util.MAGIC_NUMBER+(3).to_bytes(4,'little')+importlib.util.source_hash(BASE.encode())
        ref=header+marshal.dumps(a)
        for case,src in CASES.items():
            b=code(src,level)
            right,other=child(b)
            # In this one-function control its name and owning module identify it unambiguously.
            assert func.co_name==other.co_name=='count'
            main=worker.evaluate(ref,src.encode(),0,level)[level]
            assert main['status']=='compared' and main['opt']==level
            child_cmp=cmp(func,other)
            flags,child_flags=changed(main),changed(child_cmp)
            if case in ('identical','comment'): assert not flags
            if case in ('module_docstring','module_constant'):
                assert not child_flags and all(main[k]==1 for k in ('scopes','imports'))
                if left!=right: assert len(flags)==7
            if case=='guard': assert child_cmp['branches']==0
            if case=='new_handler': assert child_cmp['exceptions']==0
            yield [platform.python_version(),level,case,left,right,len(flags),len(child_flags),
                   '|'.join(flags),'|'.join(child_flags),main['imports'],main['scopes'],worker_id]
def extended_rows():
    """Fixture-known identity only; this is not a corpus definition matcher."""
    fixtures = [
        ('new_sibling', BASE, 'def helper():\n    return 1\n'+BASE, ('count',)),
        ('reordered_definitions', BASE+'def helper():\n    return 1\n',
         'def helper():\n    return 1\n'+BASE, ('count',)),
        ('nested_sibling', 'def outer():\n    def count(items):\n        return len(items)\n    return count\n',
         'def outer():\n    def helper():\n        return 1\n    def count(items):\n        return len(items)\n    return count\n', ('outer','count')),
        ('duplicate_names', BASE+BASE, BASE+'def count(items):\n    return 0\n', ('count',)),
        ('renamed_import_scope', 'def first():\n    import os\n',
         'def second():\n    import os\n', None),
    ]
    def known_target(co, path):
        for name in path:
            candidates=[x for x in co.co_consts if isinstance(x,types.CodeType) and x.co_name==name]
            if len(candidates)!=1:
                return None
            co=candidates[0]
        return co
    for level in (0,1,2):
        for case,left,right,path in fixtures:
            a,b=code(left,level),code(right,level)
            sa,sb=worker.snapshot(a),worker.snapshot(b)
            original=worker.compare(sa,sb)
            n=None
            identity='not_requested'
            if path is not None:
                x,y=known_target(a,path),known_target(b,path)
                if x is None or y is None:
                    identity='ambiguous'
                else:
                    identity='fixture_known'
                    n=len(changed(cmp(x,y)))
            if case in ('new_sibling','nested_sibling','reordered_definitions'):
                assert n==0
            if case=='duplicate_names':
                assert identity=='ambiguous'
            imports_a={(level,name) for _,level,name in sa['imports']}
            imports_b={(level,name) for _,level,name in sb['imports']}
            if case=='renamed_import_scope':
                assert original['imports']==0 and imports_a==imports_b
            yield [platform.python_version(),level,case,len(changed(original)),identity,n,
                   original['imports'],int(imports_a==imports_b)]


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--extended',action='store_true')
    args=p.parse_args()
    w=csv.writer(sys.stdout)
    if args.extended:
        w.writerow('python optimization edit file_flags identity function_flags scoped_imports_agree import_name_level_sets_agree'.split())
        w.writerows(extended_rows())
    else:
        w.writerow('python optimization edit original_slot edited_slot file_flags function_flags changed_properties changed_function_properties imports_agree names_agree worker_sha256'.split())
        w.writerows(rows())

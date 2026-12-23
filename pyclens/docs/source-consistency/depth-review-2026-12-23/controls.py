"""Compare trusted, self-contained controls with the archived PycLens RQ2 worker."""
import csv, dis, hashlib, importlib.util, marshal, platform, sys, types
from pathlib import Path
import worker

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
if __name__=='__main__':
    w=csv.writer(sys.stdout)
    w.writerow('python optimization edit original_slot edited_slot file_flags function_flags changed_properties changed_function_properties imports_agree names_agree worker_sha256'.split())
    w.writerows(rows())

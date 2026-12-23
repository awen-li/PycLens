"""Known-correspondence fixtures for supplemental comparisons (not corpus causes)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from source_consistency.definition_comparison import compare_codes, resolved_instructions


class DefinitionComparisonTests(unittest.TestCase):
    def compare(self, a, b):
        return compare_codes(compile(a,'left','exec'),compile(b,'right','exec'))

    def test_docstring_shift_does_not_change_function_branches(self):
        source = 'def count(items):\n    return len(items)\n'
        result = self.compare(source,'"documentation"\n'+source)
        self.assertEqual(result['original']['branches'],0)
        self.assertEqual(result['properties']['branches']['state'],'unchanged_complete')
        self.assertEqual(result['shifted_sites'],1)
        self.assertEqual(result['properties']['constants']['state'],'changed_complete')

    def test_duplicates_do_not_receive_arbitrary_matches(self):
        source = 'def f(): return 1\ndef f(): return 2\n'
        result = self.compare(source,source)
        self.assertEqual(result['original']['strict'],1)
        self.assertEqual(result['matched_sites'],1)
        self.assertEqual(result['properties']['branches']['state'],'unresolved')

    def test_real_changed_branch_has_witness(self):
        result = self.compare('def f(x): return x\n','def f(x):\n if x: return 0\n return x\n')
        self.assertEqual(result['properties']['branches']['state'],'changed_complete')
        self.assertEqual(result['properties']['branches']['witness'],[['<module>','f']])

    def test_scope_rename_does_not_change_import_names(self):
        result = self.compare('def f():\n import os\n','def g():\n import os\n')
        self.assertEqual(result['imports']['name_level_set'],1)
        self.assertEqual(result['imports']['scoped_multiset'],0)
        self.assertEqual(result['unmatched_groups'],2)

    def test_import_repetition_is_separate_from_set(self):
        result = self.compare('import os\n','import os\nimport os\n')
        self.assertEqual(result['imports']['name_level_set'],1)
        self.assertEqual(result['imports']['name_level_multiset'],0)

    def test_instruction_normalization_preserves_value_changes(self):
        a = compile('def f(): return 1','a','exec').co_consts[0]
        b = compile('def f(): return 2','b','exec').co_consts[0]
        self.assertNotEqual(resolved_instructions(a),resolved_instructions(b))

    def test_keyword_argument_constant_is_resolved_from_table(self):
        result = self.compare('f(x=1)','f(x=1)')
        self.assertEqual(result['properties']['instructions']['state'],'unchanged_complete')

    def test_constant_slot_move_without_changed_value(self):
        a = compile('def f(): return 1000','a','exec').co_consts[0]
        consts = list(a.co_consts)
        index = consts.index(1000)
        moved = index+1
        data = bytearray(a.co_code)
        import dis
        for i in dis.get_instructions(a):
            if i.opcode in dis.hasconst and i.arg == index:
                data[i.offset+1] = moved
        b = a.replace(co_consts=tuple(consts[:index]+['unused']+consts[index:]),co_code=bytes(data))
        self.assertEqual(resolved_instructions(a),resolved_instructions(b))

    def test_sibling_addition_keeps_unchanged_child_without_claiming_complete(self):
        result = self.compare('def f(): return 1\n','def g(): return 2\ndef f(): return 1\n')
        self.assertEqual(result['matched_sites'],2)
        self.assertEqual(result['shifted_sites'],1)
        self.assertEqual(result['properties']['branches']['state'],'unresolved')
        self.assertEqual(result['properties']['constants']['state'],'changed_partial')

    def test_reordered_unique_definitions_pair_by_parent(self):
        result = self.compare('def f(): return 1\ndef g(): return 2\n',
                              'def g(): return 2\ndef f(): return 1\n')
        self.assertEqual(result['matched_sites'],3)
        self.assertEqual(result['shifted_sites'],2)
        self.assertEqual(result['properties']['branches']['state'],'unchanged_complete')


if __name__=='__main__':
    unittest.main()

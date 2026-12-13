import copy
import unittest

from omniagent.contracts import InputError, parse_bundle
from omniagent.evaluate import check
from tests.helpers import bundle


class M1Contract(unittest.TestCase):
    def test_AAA(self):
        data, sources = bundle()
        self.assertEqual(check(data, sources).status, 'COMPLETE')

    def test_AAB(self):
        data, sources = bundle()
        data['bindings'][2]['group']['experiment'] = 'B'
        sources['source']['records'][2]['experiment'] = 'B'
        self.assertEqual(check(data, sources).status, 'INCOMPLETE')

    def test_unknown_keys_cannot_join(self):
        data, sources = bundle()
        for b in data['bindings']:
            b['group']['experiment'] = None
        for r in sources['source']['records']:
            r['experiment'] = None
        self.assertEqual(check(data, sources).status, 'INCOMPLETE')

    def test_true_does_not_satisfy_false(self):
        data, sources = bundle()
        data['evidence'][2]['raw'] = data['evidence'][2]['normalized'] = True
        sources['source']['records'][2]['value'] = True
        self.assertEqual(check(data, sources).status, 'INCOMPLETE')

    def test_zero_not_boolean(self):
        data, _ = bundle()
        data['evidence'][2]['raw'] = data['evidence'][2]['normalized'] = 0
        with self.assertRaisesRegex(InputError, 'evidence'):
            parse_bundle(data)

    def test_invalid_contracts(self):
        data, _ = bundle()
        mutations = [
            (lambda d: d['task'].update(extra=1), 'task.extra'),
            (lambda d: d['task'].update(required=[]), 'required'),
            (lambda d: d['task']['validators'].update(rate='unknown'), 'validators.rate'),
            (lambda d: d['task']['budget'].update(calls=-1), 'budget.calls'),
            (lambda d: d['task']['budget'].update(calls=True), 'budget.calls'),
            (lambda d: d['task']['scope'].pop('revision'), 'scope'),
            (lambda d: d['evidence'].append(copy.deepcopy(d['evidence'][0])), 'eid'),
            (lambda d: d['bindings'].append(copy.deepcopy(d['bindings'][0])), 'bid'),
            (lambda d: d['task']['filters'].update(donor_added=0), 'filters'),
            (lambda d: d['task'].update(required=['unregistered']), 'required'),
        ]
        for mutate, path in mutations:
            with self.subTest(path=path):
                bad = copy.deepcopy(data)
                mutate(bad)
                with self.assertRaisesRegex(InputError, path):
                    parse_bundle(bad)

    def test_immutable(self):
        data, _ = bundle()
        parsed = parse_bundle(data)
        with self.assertRaises((AttributeError, TypeError)):
            parsed.task.task_id = 'changed'
        data['task']['scope']['sample'] = 'changed'
        self.assertEqual(dict(parsed.task.scope)['sample'], 'X')

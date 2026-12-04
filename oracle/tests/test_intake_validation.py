import _support  # noqa: F401
import copy
import unittest

from oracle.cases import INTAKE_CASES
from oracle.jidouteate import ORACLE


def application(case_id):
    case = next(c for c in INTAKE_CASES if c['id'] == case_id)
    return copy.deepcopy(case['application']), case['as_of']


class IntakeValidation(unittest.TestCase):
    def test_household_must_be_present_and_a_dict(self):
        for value in ('missing', None, [], 'household'):
            app, date = application('I16')
            if value == 'missing':
                del app['household']
            else:
                app['household'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'household'):
                ORACLE.check_application(app, date)

    def test_children_must_be_present_and_a_list(self):
        for value in ('missing', None, {}, 'children'):
            app, date = application('I16')
            if value == 'missing':
                del app['household']['children']
            else:
                app['household']['children'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'children'):
                ORACLE.check_application(app, date)

    def test_children_elements_must_be_dicts(self):
        for value in (None, [], 'child', 1):
            app, date = application('I16')
            app['household']['children'] = [value]
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'children'):
                ORACLE.check_application(app, date)

    def test_claimant_must_be_a_dict(self):
        for value in (None, [], 'claimant'):
            app, date = application('I16')
            app['household']['claimant'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'claimant'):
                ORACLE.check_application(app, date)

    def test_submitted_dict_does_not_count_false_values_as_documents(self):
        app, date = application('I03')
        app['submitted'] = {'ninteiseikyusho': True, 'kakuninsho': False}
        with self.assertRaisesRegex(ValueError, 'submitted'):
            ORACLE.check_application(app, date)

    def test_residence_strings_do_not_suppress_income_proof(self):
        for value in ('false', 'no'):
            app, date = application('I12')
            app['household']['claimant']['jan1_resident_here']['2024'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'jan1_resident_here'):
                ORACLE.check_application(app, date)

    def test_employee_is_required_even_if_missing_documents(self):
        app, date = application('I02')
        del app['household']['claimant']['employee']
        with self.assertRaisesRegex(ValueError, 'employee'):
            ORACLE.check_application(app, date)

    def test_employee_and_residence_types_checked(self):
        for key, value in [('employee', 'false'), ('jan1_resident_here', 'no'), ('jan1_resident_here', None)]:
            app, date = application('I01')
            app['household']['claimant'][key] = value
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                ORACLE.check_application(app, date)

    def test_missing_residence_map_is_rejected(self):
        app, date = application('I01')
        del app['household']['claimant']['jan1_resident_here']
        with self.assertRaisesRegex(ValueError, 'jan1_resident_here'):
            ORACLE.check_application(app, date)

    def test_child_flags_must_be_booleans_even_for_noncounted_child(self):
        for key in ('supported', 'in_care'):
            app, date = application('I01')
            app['household']['children'][0][key] = 'false'
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                ORACLE.check_application(app, date)

    def test_submitted_must_be_list_of_strings(self):
        for submitted in (None, 'ninteiseikyusho', [1], ['ninteiseikyusho', False]):
            app, date = application('I01')
            app['submitted'] = submitted
            with self.subTest(submitted=submitted), self.assertRaisesRegex(ValueError, 'submitted'):
                ORACLE.check_application(app, date)

    def test_missing_submitted_is_rejected(self):
        app, date = application('I01')
        del app['submitted']
        with self.assertRaisesRegex(ValueError, 'submitted'):
            ORACLE.check_application(app, date)

    def test_malformed_input_mutants_are_killed(self):
        from oracle.mutants import MALFORMED_INPUT_MUTANTS
        app, date = application('I03')
        app['submitted'] = {'ninteiseikyusho': True, 'kakuninsho': False}
        with self.assertRaises(ValueError):
            ORACLE.check_application(app, date)
        self.assertEqual(MALFORMED_INPUT_MUTANTS['submitted_dict_keys']().check_application(app, date)['status'], 'accept')
        app, date = application('I12')
        app['household']['claimant']['jan1_resident_here']['2024'] = 'false'
        with self.assertRaises(ValueError):
            ORACLE.check_application(app, date)
        self.assertEqual(MALFORMED_INPUT_MUTANTS['truthy_residence_string']().check_application(app, date)['status'], 'accept')

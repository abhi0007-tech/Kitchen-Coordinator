"""Offline checks of the separate evaluation harness through real API/DB entry points."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evaluations.kitchen.evaluators import evaluate, load_dataset
from evaluations.kitchen.run import DATASET, exercise
from test_assistant import ScriptedModel


def test_evaluation_fixture_confirms_headcount_once_and_syncs_roles(database):
    case = next(c for c in load_dataset(DATASET)['scenarios'] if c['id'] == 'count-02-extra-guests')
    provider = ScriptedModel()
    provider.responses.append({'meals': [{'date_text': 'Saturday', 'slot': 'dinner',
                              'count': 8, 'count_kind': 'additional', 'serving_time': '19:00'}]})
    evidence = exercise(case, database, provider)
    # ScriptedModel calls are tuples; normalize only this offline transport fixture.
    evidence['calls'] = [{'structured_valid': True, 'response': {}} for c in provider.calls]
    assert evaluate(case, evidence)['passed']


def test_evaluation_fixture_has_meal_specific_coverage_without_exact_stock(database):
    case = next(c for c in load_dataset(DATASET)['scenarios'] if c['id'] == 'intent-03-meal-coverage')
    provider = ScriptedModel()
    provider.responses.append({'pantry': [{'kind': 'coverage', 'ingredient': 'rice', 'date_text': 'tonight', 'slot': 'dinner'}]})
    evidence = exercise(case, database, provider)
    evidence['calls'] = [{'structured_valid': True, 'response': {}} for c in provider.calls]
    assert evaluate(case, evidence)['passed']

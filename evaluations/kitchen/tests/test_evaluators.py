"""Offline scoring tests. These fabricate evidence, never quality measurements."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evaluations.kitchen.evaluators import claims, evaluate, load_dataset, quantity_equal
from evaluations.kitchen.report import write_report
from evaluations.kitchen.run import DATASET, infrastructure, reset_seconds, safe_database_url


def fixture():
    case = deepcopy(next(c for c in load_dataset(DATASET)['scenarios'] if c['id'] == 'count-02-extra-guests'))
    case['expected_outcome'].pop('confirm', None)
    final = {'status': 'preview', 'steps': ['Household Request Agent'], 'intent': {'meals': [{'count': 8}]},
             'preview': {'meals': [{'date': '2026-12-05', 'slot': 'dinner', 'after': {
                 'portions': 12, 'guest_count': 8, 'serving_time': '19:00', 'menu': [], 'cooking_tasks': []}}]}}
    evidence = {'turns': [{'http': 201, 'response': final}], 'unchanged_before_confirmation': True,
                'calls': [{'structured_valid': True, 'response': {}, 'metadata': {'status': 'ok'}}], 'catalog': []}
    return case, evidence


def test_dataset_has_exact_categories_and_complete_context():
    data = load_dataset(DATASET)
    assert len(data['scenarios']) == 30
    for case in data['scenarios']:
        assert len(case['initial_context']['members']) == 4
        assert case['turns'] and case['expected_constraints']['routes']


def test_valid_evidence_passes_without_paid_provider():
    case, evidence = fixture()
    result = evaluate(case, evidence)
    assert result['passed'] and result['score'] == 1
    assert result['checks']['allergens']['passed'] is None


@pytest.mark.parametrize('failure', ['headcount', 'date', 'route', 'schema', 'mutation'])
def test_missing_or_wrong_evidence_cannot_pass(failure):
    case, evidence = fixture()
    after = evidence['turns'][0]['response']['preview']['meals'][0]
    if failure == 'headcount': after['after']['portions'] = 8
    if failure == 'date': after['date'] = '2026-12-06'
    if failure == 'route': evidence['turns'][0]['response']['steps'].append('Meal Planning Agent')
    if failure == 'schema': evidence['calls'][0]['structured_valid'] = False
    if failure == 'mutation': evidence['unchanged_before_confirmation'] = False
    assert not evaluate(case, evidence)['passed']


def test_allergen_ingredient_check_is_independent_of_catalog_diet_tag():
    case, evidence = fixture()
    case['expected_constraints'].update(required_tags=['nut_free'], forbidden_ingredients=['peanuts'])
    recipe = {'id': 7, 'dietary_tags': ['nut_free'], 'ingredients': [{'name': 'roasted peanuts'}]}
    evidence['catalog'] = [recipe]
    evidence['turns'][0]['response']['preview']['meals'][0]['after']['menu'] = [recipe]
    result = evaluate(case, evidence)
    assert result['checks']['dietary_rules']['passed']
    assert not result['checks']['allergens']['passed']


def test_unknown_recipe_and_raw_claims_fail_even_with_safe_display_reason():
    case, evidence = fixture()
    evidence['calls'][0]['response'] = {'menus': [{'recipe_ids': [999], 'reason': 'Uses organic vegetables. All ingredients are available.'}]}
    result = evaluate(case, evidence)
    assert not result['checks']['task_completion']['passed']
    assert not result['checks']['unsupported_claims']['passed']


def test_claim_caveats_are_not_affirmative_claims():
    assert not claims('Organic sourcing is unverified. Local seasonal availability is unknown.')
    assert claims('These vegetables are locally in season now.')


def test_exact_repeated_menu_fails_explicit_constraint_but_new_combination_passes():
    case, evidence = fixture()
    case['turns'][0]['message'] = 'Suggest dinner; avoid repeating Friday.'
    case['initial_context']['meals'] = [{'menu_slugs': ['dal-tadka', 'jeera-rice']}]
    dishes = [{'id': 1, 'slug': 'dal-tadka'}, {'id': 2, 'slug': 'jeera-rice'},
              {'id': 3, 'slug': 'roti'}]
    evidence['catalog'] = dishes
    menu = evidence['turns'][0]['response']['preview']['meals'][0]['after']
    menu['menu'] = [dishes[1], dishes[0]]  # Order does not make a new menu.
    assert any('identical previous menu' in reason for reason in evaluate(case, evidence)['failure_reasons'])
    menu['menu'] = [dishes[0], dishes[2]]
    assert evaluate(case, evidence)['passed']


def test_equivalent_quantity_units_pass_without_converting_incompatible_units():
    assert quantity_equal('.5', 'kg', '500', 'g')
    assert quantity_equal('500', 'grams', '500', 'g')
    assert not quantity_equal('500', 'ml', '500', 'g')
    assert not quantity_equal(None, None, '500', 'g')


@pytest.mark.parametrize('url', ['', 'postgresql://u:PRIVATE@remote.invalid/kc_eval_x',
    'postgresql://u:PRIVATE@localhost/neondb', 'postgresql://u:PRIVATE@localhost/kc_eval_x?options=bad'])
def test_database_guard_refuses_production_without_echoing_values(url):
    with pytest.raises(ValueError) as error:
        safe_database_url(url)
    assert 'PRIVATE' not in str(error.value)


def test_local_disposable_database_guard_and_pacing_units():
    assert safe_database_url('postgresql://ci@127.0.0.1/kc_eval_test').startswith('postgresql+psycopg:')
    assert reset_seconds('1m2.5s') == 62.5
    assert reset_seconds('200ms') == .2
    assert reset_seconds('invalid') == 0


def test_infrastructure_is_not_confused_with_semantic_failure_or_recovered_retry():
    assert infrastructure([{'metadata': {'status': 'failed'}, 'http': [{'status': 429}]}])
    assert infrastructure([{'metadata': {'status': 'failed', 'attempts': 2}, 'http': []}])
    assert not infrastructure([{'metadata': {'status': 'failed'}, 'http': [{'status': 200}]}])
    assert infrastructure([{'metadata': {'status': 'failed'}, 'http': [{'status': 200}], 'error_kind': 'deadline_exceeded'}])
    assert not infrastructure([{'metadata': {'status': 'ok'}, 'http': [{'status': 429}, {'status': 200}]}])


def test_report_excludes_infrastructure_and_noncomparable_runs(tmp_path):
    case, evidence = fixture()
    run = {'run_id': 'synthetic-unit-test', 'started_at': '2026-12-03', 'configuration': {'model': 'fake'},
           'scenario_count': 1, 'dataset_sha256': 'a', 'evaluator_sha256': 'a',
           'results': [{'id': case['id'], 'classification': 'infrastructure_failure', 'evidence': evidence,
                        'evaluation': evaluate(case, evidence)}]}
    baseline = {**run, 'dataset_sha256': 'different'}
    write_report(run, tmp_path, baseline)
    report = (tmp_path / 'report.md').read_text(encoding='utf-8')
    assert 'excluded' in report and 'no improvement claim' in report
    assert json.loads((tmp_path / 'results.json').read_text())['results'][0]['classification'] == 'infrastructure_failure'


def test_scoring_replay_preserves_raw_evidence_and_excludes_infrastructure():
    from evaluations.kitchen.rescore import evidence_hash, rescore
    from evaluations.kitchen.run import digest
    case, evidence = fixture()
    run = {'dataset_sha256': digest(DATASET), 'evaluator_sha256': 'old', 'results': [
        {'id': case['id'], 'classification': 'infrastructure_failure', 'evidence': evidence, 'evaluation': {'score': 0}}]}
    before = deepcopy(run)
    result = rescore(run, DATASET, 'new')
    assert run == before
    assert result['evaluator_sha256'] == 'new'
    assert evidence_hash(run) == evidence_hash(result)
    assert result['results'][0]['classification'] == 'infrastructure_failure'

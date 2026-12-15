"""Replay deterministic scores from immutable saved evidence; no model/DB access."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from evaluations.kitchen.evaluators import evaluate, load_dataset
from evaluations.kitchen.report import write_report
from evaluations.kitchen.run import DATASET, digest


def evidence_hash(run):
    evidence = [(row['id'], row.get('evidence'), row.get('judge')) for row in run['results']]
    return hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()


def rescore(original, dataset, evaluator_sha):
    if original['dataset_sha256'] != digest(dataset):
        raise ValueError('Saved results and scoring dataset differ.')
    cases = {case['id']: case for case in load_dataset(dataset)['scenarios']}
    result = deepcopy(original)
    result['scoring_replay'] = {'collected_evaluator_sha256': original['evaluator_sha256'],
        'evidence_sha256': evidence_hash(original), 'scored_at': datetime.now(timezone.utc).isoformat(),
        'note': 'Deterministic scores replayed from saved responses. No provider calls or evidence changes.'}
    result['evaluator_sha256'] = evaluator_sha
    for row in result['results']:
        row['collection_evaluation'] = row.get('evaluation')
        if row['classification'] in ('passed', 'agent_failure'):
            row['evaluation'] = evaluate(cases[row['id']], row['evidence'])
            row['classification'] = 'passed' if row['evaluation']['passed'] else 'agent_failure'
    assert evidence_hash(original) == evidence_hash(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run = json.loads(args.results.read_text(encoding='utf-8'))
    scored = rescore(run, args.dataset, digest(Path(__file__).with_name('evaluators.py')))
    write_report(scored, args.output)
    print('Replayed deterministic scores; raw API/provider responses and subjective judge results preserved.')


if __name__ == '__main__':
    main()

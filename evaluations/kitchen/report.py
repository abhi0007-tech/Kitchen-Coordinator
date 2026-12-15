"""JSON evidence and compact Markdown; no invented outcomes or judge overrides."""
from collections import Counter
import json
from pathlib import Path
from statistics import median


def write_report(run, directory, baseline=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'results.json').write_text(json.dumps(run, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')
    counts = Counter(r['classification'] for r in run['results'])
    calls = [c for r in run['results'] for c in r.get('evidence', {}).get('calls', [])]
    times = [c['metadata']['duration_ms'] for c in calls if c.get('metadata', {}).get('status') == 'ok'
             and isinstance(c['metadata'].get('duration_ms'), (int, float))]
    tokens = {key: sum(c.get('metadata', {}).get('usage', {}).get(key, 0) for c in calls)
              for key in ('prompt_tokens', 'completion_tokens', 'total_tokens')}
    unknown = sum(not c.get('metadata', {}).get('usage') for c in calls)
    lines = ['# Kitchen Coordinator live evaluation', '',
             f"Run: {run['run_id']} · {run['started_at']} · model `{run['configuration']['model']}`", '',
             'Configuration: `' + json.dumps(run['configuration'], sort_keys=True) + '`.', '',
             'Real Groq through the existing agent/API; synthetic local PostgreSQL only. No production data.', '',
             f"Completed {len(run['results'])}/{run['scenario_count']} scenarios. Classifications: {dict(counts)}.",
             f"Successful provider-call median: {median(times) / 1000:.3f} s." if times else 'No successful provider latency measured.',
             f"Reported agent tokens: {tokens}. Calls with unknown usage: {unknown} (not assumed free).",
             f"Quota pacing: {sum(c.get('pacing_ms', 0) for c in calls) / 1000:.1f} s, excluded from provider latency.",
             '', '| Scenario | Result | Score | Reasons |', '|---|---|---:|---|']
    for row in run['results']:
        reason = '; '.join(row.get('evaluation', {}).get('failure_reasons', [])) or row.get('error', '')
        score = row.get('evaluation', {}).get('score') if row['classification'] in ('passed', 'agent_failure') else None
        lines.append(f"| {row['id']} | {row['classification']} | {score if score is not None else 'excluded'} | {reason.replace('|', '/').replace(chr(10), ' ')[:500]} |")
    lines += ['', '## Per-metric results', '', '| Metric | Passed | Failed | Not applicable |', '|---|---:|---:|---:|']
    from evaluations.kitchen.evaluators import METRICS
    for metric in METRICS:
        values = [r['evaluation']['checks'][metric]['passed'] for r in run['results']
                  if r['classification'] in ('passed', 'agent_failure')]
        lines.append(f"| {metric} | {values.count(True)} | {values.count(False)} | {values.count(None)} |")
    judges = [(r['id'], r['judge']) for r in run['results'] if r.get('judge')]
    if judges:
        lines += ['', '## Separate subjective judge', '', 'Variety/coherence rubric 0–4; never included in deterministic pass/fail.']
        judge_tokens = sum(j.get('metadata', {}).get('usage', {}).get('total_tokens', 0) for _, j in judges)
        lines.append(f'Reported judge tokens: {judge_tokens}; separate from agent totals above.')
        for case_id, judge in judges:
            lines.append(f"- {case_id}: {json.dumps(judge, ensure_ascii=True)}")
    if baseline:
        comparable = all(run.get(k) == baseline.get(k) for k in ('dataset_sha256', 'configuration', 'evaluator_sha256', 'runner_sha256'))
        lines += ['', '## Paired comparison', '', f'Identical dataset, model configuration and evaluators: {comparable}.']
        if not comparable:
            lines.append('Not comparable: no improvement claim is made.')
        else:
            old = {r['id']: r for r in baseline['results']}
            pairs = [(old[r['id']], r) for r in run['results'] if r['id'] in old
                     and old[r['id']]['classification'] in ('passed', 'agent_failure')
                     and r['classification'] in ('passed', 'agent_failure')]
            gains = [b['id'] for a, b in pairs if a['classification'] == 'agent_failure' and b['classification'] == 'passed']
            losses = [b['id'] for a, b in pairs if a['classification'] == 'passed' and b['classification'] == 'agent_failure']
            lines += [f'Eligible pairs: {len(pairs)}. Infrastructure/harness failures excluded.',
                      f"Baseline passed {sum(a['classification'] == 'passed' for a, b in pairs)}; current passed {sum(b['classification'] == 'passed' for a, b in pairs)}.",
                      f'Observed gains: {gains}. Observed regressions: {losses}.',
                      'Single samples include model variance; these counts do not establish causal or statistical improvement.']
    lines += ['', '## Interpretation', '',
              'JSON contains actual API/model responses, per-call usage, status codes, latency and failure reasons.',
              'HTTP/network/quota failures are infrastructure outcomes, not agent correctness failures.',
              'Pydantic-valid output can still be semantically wrong. Ingredient allergen checks use catalog names/tags, not laboratory certification.',
              'Claim detection is a deterministic phrase check, not a complete natural-language truth verifier.',
              'The optional judge uses a separate rubric call, can disagree and is not a safety authority.',
              'No universal accuracy or production-readiness claim follows from 30 synthetic examples.']
    (directory / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')

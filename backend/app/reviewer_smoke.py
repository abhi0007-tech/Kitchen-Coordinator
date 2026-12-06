"""HTTP smoke for an isolated demo. Saves only its newly created demo household.

Run: python -m app.reviewer_smoke --url http://127.0.0.1:8001
Also usable against the Vite URL or the final HTTPS deployment.
"""
import argparse
from uuid import uuid4
import httpx


def run(url, timeout=45):
    with httpx.Client(base_url=url.rstrip('/'), timeout=timeout) as client:
        def request(method, path, body=None, status=200):
            response = client.request(method, '/api' + path, **({'json': body} if body is not None else {}))
            if response.status_code != status:
                raise RuntimeError(f'{method} {path}: expected {status}, got {response.status_code}')
            return response.json()

        assert request('GET', '/health')['database'] == 'connected'
        user = request('POST', '/demo/start', {})
        home = user['households'][0]
        base = f'/households/{home["id"]}'
        friday, saturday = home['demo']['friday'], home['demo']['saturday']
        path = f'{base}/meals/{saturday}/dinner'
        draft = request('POST', base + '/assistant/drafts', {'client_key': str(uuid4()),
            'message': 'Eight guests will join all four household members for a vegetarian Saturday dinner at 7 PM, budget ₹3,000.',
            'context': {'surface': 'calendar', 'meal_date': saturday, 'slot': 'dinner'}}, 201)
        assert draft['status'] == 'preview' and draft['preview']['meals'][0]['after']['portions'] == 12
        assert request('GET', path)['portions'] == 4
        confirm = f'{base}/assistant/drafts/{draft["id"]}/confirm'
        request('POST', confirm, {'version': draft['version']})
        request('POST', confirm, {'version': draft['version']})
        request('POST', '/demo/role', {'role': 'cook'})
        catalog = {r['slug']: r['id'] for r in request('GET', base + '/recipes')}
        dinner = request('PUT', path + '/menu', {'recipe_ids': [catalog['dal-tadka'], catalog['jeera-rice']]})
        assert dinner['menu'][0]['ingredients'][0]['quantity'] == '600'
        assert dinner['menu'][1]['ingredients'][0]['quantity'] == '900'
        assert [t['estimated_start'][11:16] for t in dinner['cooking_tasks']] == ['17:55', '18:35']
        def rice():
            plan = request('GET', f'{base}/groceries?start={friday}&end={saturday}')
            return next(r for r in plan['items'] if r['ingredient_key'] == 'uncooked rice')
        assert rice()['remaining_to_buy'] == '250'
        request('POST', '/demo/role', {'role': 'household'})
        assert request('GET', path) == dinner
        request('PUT', path, {'guest_count': 6, 'is_party': True, 'serving_time': '19:00',
                             'dietary_rule': 'Vegetarian', 'dietary_tags': ['vegetarian']})
        request('POST', '/demo/role', {'role': 'cook'})
        assert request('GET', '/auth/me')['households'][0]['role'] == 'cook'
        reduced = request('GET', path)
        assert reduced['portions'] == 10 and reduced['menu'][1]['ingredients'][0]['quantity'] == '750'
        assert rice()['remaining_to_buy'] == '100'
        with httpx.Client(base_url=url.rstrip('/'), timeout=timeout) as other:
            separate = other.post('/api/demo/start', json={})
            separate.raise_for_status()
            assert separate.json()['households'][0]['id'] != home['id']
            assert other.get('/api' + path).status_code == 404
            assert other.put('/api' + path, json={'guest_count': 99}).status_code == 404
            other.post('/api/auth/logout', json={}).raise_for_status()
        print(f'PASS {url}: {friday}/{saturday}; preview 4 to 12, confirm/retry, cook 600 g dal/900 g rice, '
              'rice buy 250 to 100 g, refresh 10 diners/750 g rice, both roles, independent-session isolation. '
              f'Model mode: {draft["mode"]}. Demo household: {home["id"]}.')
        client.post('/api/auth/logout', json={}).raise_for_status()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8001')
    parser.add_argument('--timeout', type=float, default=45, help='Per-request timeout in seconds (increase for remote-database diagnostics).')
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    run(args.url, args.timeout)

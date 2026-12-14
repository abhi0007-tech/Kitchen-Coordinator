"""MVP handoffs: scoped model context and the assigned external purchaser."""
from datetime import datetime
from test_assistant import model
from test_groceries import base, meal_path
from test_purchasing import propose, record


def test_ideas_receive_only_attending_members_and_applicable_rules(clients, model):
    home = clients['household']
    path = meal_path(home)
    meal = home.get(path).json()
    absent = meal['usual_diners'][0]
    assert home.put(path, json={'absent_diner_ids': [absent['id']], 'guest_count': 8,
        'is_party': True, 'dietary_tags': ['vegetarian', 'nut_free']}).status_code == 200
    assert home.post(base(home) + '/rules', json={'description': 'Prefer organic vegetables',
        'category': 'grocery', 'strictness': 'preferred'}).status_code == 201
    recipes = home.get(base(home) + '/recipes').json()
    rice = next(r for r in recipes if r['slug'] == 'jeera-rice')
    options = [rice] + [r for r in recipes if r['slug'] in {'dal-tadka', 'aloo-gobi'}]
    model.responses.append({'choices': [{'recipe_id': r['id'], 'reason': 'Fits attending diners and nut-free vegetarian checks.'}
                                        for r in options]})
    result = home.post(path + '/ideas', json={})
    assert result.status_code == 200, result.text
    context = model.calls[-1][2]['planning']['meals'][0]
    assert context['portions'] == 11 and context['guest_count'] == 8
    assert context['attending_members'] == [{'name': p['name']} for p in meal['usual_diners'][1:]]
    assert set(context['dietary_tags']) == {'nut_free', 'vegetarian'}
    assert any(r['description'] == 'Prefer organic vegetables' for r in context['rules'])
    assert all({'vegetarian', 'nut_free'} <= set(r['dietary_tags']) for r in context['candidates'])
    assert 'cook_capabilities' not in context  # No such profile exists in the current model.
    assert home.get(path).json()['menu'] == []


def test_only_current_assigned_purchaser_can_record_and_retries_are_safe(clients):
    home, cook, other = [clients[k] for k in ('household', 'cook', 'other')]
    purchase, _ = propose(cook)
    path = base(home) + f'/purchases/{purchase["id"]}'
    assert home.post(path + '/approve', json={'version': purchase['version']}).status_code == 200
    assert record(home, purchase).status_code == 403  # Default shopper is the cook.
    settings = home.get(base(home) + '/settings').json()
    assert home.put(base(home) + '/settings', json={'expected_version': settings['version'],
        'meal_times': settings['meal_times'], 'grocery_purchaser': 'household'}).status_code == 200
    assert record(cook, purchase).status_code == 403
    assert other.post(path + '/record', json={}).status_code == 404
    result = record(home, purchase)
    assert result.status_code == 200, result.text
    assert datetime.fromisoformat(record(home, purchase).json()['committed_at']) == datetime.fromisoformat(result.json()['committed_at'])
    assert len(cook.get(base(cook) + '/orders').json()) == 1

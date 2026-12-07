"""Explicit optional live provider smoke; synthetic input, no database writes."""
from app.config import get_settings
from app.assistant_graph import PANTRY
from app.assistant_model import ProviderModel, ModelUnavailable
from app.assistant_schemas import Extraction


def main():
    if not get_settings().provider_available:
        print('SKIPPED live provider smoke: no backend provider key is configured.')
        return
    try:
        result = ProviderModel().complete(Extraction, PANTRY, {
            'context': {'today': '2026-12-03', 'timezone': 'Asia/Kolkata', 'surface': 'pantry', 'role': 'cook',
                        'pantry': [], 'orders': [], 'recipes': [], 'diners': []},
            'previous_intent': {},
            'messages': [{'role': 'user', 'content': 'I checked the container and there is 500 g of rice left.'}]})
        assert len(result.pantry) == 1
        observation = result.pantry[0]
        assert observation.kind == 'measured' and observation.quantity == 500 and observation.unit == 'g'
    except (ModelUnavailable, AssertionError):
        print('FAILED live provider smoke. Check backend model access/configuration; no kitchen data was changed.')
        raise SystemExit(1) from None
    print('PASSED live provider smoke: structured measured-stock extraction; no kitchen data changed.')


if __name__ == '__main__':
    main()

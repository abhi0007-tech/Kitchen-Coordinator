"""Local serving defaults shared by calendar reads and writes."""
from datetime import time

MEAL_TIMES = {'breakfast': time(8), 'lunch': time(13), 'dinner': time(19)}


def serving_time(slot, saved=None, defaults=None):
    return saved or (time.fromisoformat(defaults[slot]) if defaults and slot in defaults else MEAL_TIMES[slot])

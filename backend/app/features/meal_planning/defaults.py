"""Local serving defaults shared by calendar reads and writes."""
from datetime import time

MEAL_TIMES = {'breakfast': time(8), 'lunch': time(13), 'dinner': time(19)}


def serving_time(slot, saved=None):
    return saved or MEAL_TIMES[slot]

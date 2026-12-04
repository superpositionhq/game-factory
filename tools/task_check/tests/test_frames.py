from task_check import probes


def test_frame_reading_is_opt_in_and_uses_the_last_capture():
    measure = {"probe": "frames", "rect": [0, 0, 1, 1], "from": 1, "count": 4, "field": "changed_max"}
    query, = probes.needs(measure)
    assert query == {"kind": "frames", "rect": [0, 0, 1, 1], "from": 1, "count": 4, "diff": 8}
    seen = probes.query_id(query)
    unavailable = {"t": 1, "value": {"frames": 1, "changed_max": 0}}
    draw = {"t": 2, "value": {"frames": 4, "changed_max": 0.75}}
    assert probes.measured(measure, {"measures": {seen: [unavailable]}})[0] is None
    assert probes.measured(measure, {"measures": {seen: [unavailable, draw]}})[0] == 0.75

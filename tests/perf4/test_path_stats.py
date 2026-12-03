"""perf4: PathStats keeps its sorted latency copy in step; percentiles equal a fresh sort every time."""
from __future__ import annotations

import math

from hypothesis import given
from hypothesis import strategies as st

from unihome.router.metrics import PathStats, percentile

_value = st.one_of(
    st.floats(min_value=-5.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    st.sampled_from([0.0, 1.0, 1.0, 2.5, math.nan, math.inf, -math.inf]),     # ties and non-finite
)
# ("add", x) | ("read",) | ("clear",)
_op = st.one_of(
    st.tuples(st.just("add"), _value),
    st.just(("read",)),
    st.just(("clear",)),
)


def _reference(ps: PathStats) -> tuple[float | None, float | None, float | None]:
    samples = list(ps.lat_ms)
    return tuple(percentile(samples, q) for q in (50, 95, 99))      # type: ignore[return-value]


@given(st.integers(min_value=0, max_value=8), st.lists(_op, max_size=80))
def test_percentiles_equal_a_fresh_sort_after_any_sequence(window, ops):
    ps = PathStats(window=window)
    for op in ops:
        if op[0] == "add":
            ps.add_latency(op[1])
        elif op[0] == "clear":
            ps.clear()
        else:
            assert (ps.p50(), ps.p95(), ps.p99()) == _reference(ps)
        if ps._sorted is not None:
            assert ps._sorted == sorted(ps.lat_ms)                   # never out of step
    assert (ps.p50(), ps.p95(), ps.p99()) == _reference(ps)


def test_full_window_evicts_the_oldest_and_keeps_order():
    ps = PathStats(window=3)
    for v in (5.0, 1.0, 9.0):
        ps.add_latency(v)
    assert ps.p50() == 5.0 and ps._sorted == [1.0, 5.0, 9.0]
    ps.add_latency(2.0)                       # 5.0 leaves
    assert list(ps.lat_ms) == [1.0, 9.0, 2.0] and ps._sorted == [1.0, 2.0, 9.0]
    assert ps.p50() == 2.0 and ps.p99() == 9.0


def test_out_of_step_copy_falls_back_to_a_rebuild():
    ps = PathStats(window=3)
    for v in (1.0, 2.0, 3.0):
        ps.add_latency(v)
    assert ps.p50() == 2.0
    ps.lat_ms.popleft()                       # somebody edits the deque directly
    ps.lat_ms.appendleft(7.0)
    ps._sorted.remove(1.0)                    # copy no longer matches the oldest sample
    ps.add_latency(4.0)
    assert (ps.p50(), ps.p99()) == (percentile(list(ps.lat_ms), 50), percentile(list(ps.lat_ms), 99))


def test_window_zero_stores_nothing():
    ps = PathStats(window=0)
    ps.add_latency(3.0)
    assert ps.samples == 0 and ps.p50() is None

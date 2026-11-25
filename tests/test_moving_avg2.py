"""Self-checking cocotb tests: rtl/moving_avg2.v must match model/moving_avg2.py on every cycle."""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from moving_avg2 import MovingAvg2

WIDTH = 16
X_MIN, X_MAX = -(1 << (WIDTH - 1)), (1 << (WIDTH - 1)) - 1


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value, dut.in_valid.value, dut.x.value = 1, 0, 0
    for _ in range(2):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst.value = 0
    return MovingAvg2(WIDTH)


def read_outputs(dut):
    """Read (out_valid, y), with a readable error if they contain X/Z (undriven or uninitialized)."""
    ov, y = dut.out_valid.value, dut.y.value
    if not (ov.is_resolvable and y.is_resolvable):
        raise AssertionError(
            f"outputs contain X/Z: out_valid={ov} y={y}. "
            "Are they assigned in every branch, including reset?"
        )
    return int(ov), y.to_signed()


async def step(dut, model, x, in_valid=1, rst=0, cycle=0):
    dut.x.value, dut.in_valid.value, dut.rst.value = x, in_valid, rst
    if rst:
        model.reset()
        exp = (0, 0)
    else:
        exp = model.step(x, in_valid)
    await RisingEdge(dut.clk)
    await ReadOnly()
    got = read_outputs(dut)
    assert got == exp, (
        f"cycle {cycle}: x={x} in_valid={in_valid} rst={rst} -> "
        f"RTL (out_valid, y)={got}, model={exp}"
    )
    await FallingEdge(dut.clk)
    return got


@cocotb.test()
async def t1_reset_values(dut):
    """After reset, out_valid=0 and y=0."""
    await setup(dut)
    await ReadOnly()
    assert read_outputs(dut) == (0, 0)


@cocotb.test()
async def t2_slow_signal_kept(dut):
    """Steady input passes through (after the first sample, which averages with the reset value 0)."""
    model = await setup(dut)
    ys = [(await step(dut, model, 10, cycle=i))[1] for i in range(4)]
    assert ys == [5, 10, 10, 10], ys


@cocotb.test()
async def t3_fast_signal_removed(dut):
    """Input flipping every sample averages to 0."""
    model = await setup(dut)
    ys = [(await step(dut, model, x, cycle=i))[1] for i, x in enumerate([10, -10, 10, -10])]
    assert ys == [5, 0, 0, 0], ys


@cocotb.test()
async def t4_rounds_toward_minus_infinity(dut):
    """(3+0)>>>1 = 1, but (-3+0)>>>1 = -2. Fails if the shift isn't signed."""
    model = await setup(dut)
    ys = [(await step(dut, model, x, cycle=i))[1] for i, x in enumerate([3, 0, -3, 0])]
    assert ys == [1, 1, -2, -2], ys


@cocotb.test()
async def t5_no_overflow_at_extremes(dut):
    """32767+32767 needs 17 bits. Fails (gives -1) if the sum is only 16 bits wide."""
    model = await setup(dut)
    await step(dut, model, X_MAX, cycle=0)
    _, y = await step(dut, model, X_MAX, cycle=1)
    assert y == X_MAX, f"max+max: expected {X_MAX}, got {y}"
    await step(dut, model, X_MIN, cycle=2)
    _, y = await step(dut, model, X_MIN, cycle=3)
    assert y == X_MIN, f"min+min: expected {X_MIN}, got {y}"


@cocotb.test()
async def t6_holds_when_not_valid(dut):
    """With in_valid low, out_valid=0 and nothing changes, even if x changes."""
    model = await setup(dut)
    await step(dut, model, 100, cycle=0)
    for i in range(5):
        ov, y = await step(dut, model, 9999, in_valid=0, cycle=1 + i)
        assert (ov, y) == (0, 50)
    _, y = await step(dut, model, 200, cycle=6)       # must average with 100, not 9999
    assert y == 150, y


@cocotb.test()
async def t7_random_vs_model(dut):
    """10k random cycles: extremes, gaps in in_valid, occasional resets."""
    rng = random.Random(42)
    model = await setup(dut)
    for i in range(10_000):
        r = rng.random()
        x = rng.choice([X_MIN, X_MAX, 0, -1, 1]) if r < 0.1 else rng.randint(X_MIN, X_MAX)
        await step(dut, model, x,
                   in_valid=int(rng.random() < 0.7),
                   rst=int(rng.random() < 0.002),
                   cycle=i)

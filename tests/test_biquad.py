"""Self-checking cocotb tests: rtl/biquad.v must match model/bandpass_fixed.py on every cycle.

Run from the project root:  make test-biquad
That runs 4 builds: sections 0 and 1, each with 16-bit and 24-bit feedback state.
BIQUAD_SECTION and BIQUAD_STATE_BITS are set by tests/Makefile, which also passes the same
coefficients and STATE_BITS to the RTL as parameters.
"""
import os
import random

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from bandpass_fixed import LSB_UV, BiquadFixed, quantize_coeffs
from design_bandpass import make_test_signal, sos

WIDTH = 16
X_MIN, X_MAX = -(1 << (WIDTH - 1)), (1 << (WIDTH - 1)) - 1
SECTION = int(os.environ.get("BIQUAD_SECTION", "0"))
STATE_BITS = int(os.environ.get("BIQUAD_STATE_BITS", "16"))
COEFFS = quantize_coeffs(sos)[SECTION]


class Model:
    """BiquadFixed plus the in_valid / out_valid handshake of the RTL."""

    def __init__(self):
        self.bq = BiquadFixed(COEFFS, io_bits=WIDTH, state_bits=STATE_BITS)
        self.reset()

    def reset(self):
        self.bq.reset()
        self.out_valid, self.y = 0, 0

    def step(self, x, in_valid):
        if in_valid:
            self.y = self.bq.step(x)
        self.out_valid = int(bool(in_valid))
        return self.out_valid, self.y


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value, dut.in_valid.value, dut.x.value = 1, 0, 0
    for _ in range(2):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst.value = 0
    dut._log.info(f"section {SECTION}, STATE_BITS {STATE_BITS}, coefficients (b0, b1, b2, a1, a2) = {COEFFS}")
    return Model()


def read_outputs(dut):
    ov, y = dut.out_valid.value, dut.y.value
    if not (ov.is_resolvable and y.is_resolvable):
        raise AssertionError(
            f"outputs contain X/Z: out_valid={ov} y={y}. "
            "Are they assigned in every branch, including reset?"
        )
    return int(ov), y.to_signed()


async def step(dut, model, x, in_valid=1, rst=0, cycle=0):
    dut.x.value, dut.in_valid.value, dut.rst.value = int(x), in_valid, rst
    if rst:
        model.reset()
        exp = (0, 0)
    else:
        exp = model.step(int(x), in_valid)
    await RisingEdge(dut.clk)
    await ReadOnly()
    got = read_outputs(dut)
    assert got == exp, (
        f"section {SECTION} state {STATE_BITS}b cycle {cycle}: x={x} in_valid={in_valid} rst={rst} -> "
        f"RTL (out_valid, y)={got}, model={exp}"
    )
    await FallingEdge(dut.clk)
    return got


async def run(dut, model, xs):
    return [(await step(dut, model, x, cycle=i))[1] for i, x in enumerate(xs)]


@cocotb.test()
async def t1_reset_values(dut):
    """After reset, out_valid=0 and y=0."""
    await setup(dut)
    await ReadOnly()
    assert read_outputs(dut) == (0, 0)


@cocotb.test()
async def t2_step_response_worked_example(dut):
    """Input jumps to 1000 and stays. These are the numbers worked by hand in the explanation."""
    model = await setup(dut)
    ys = await run(dut, model, [1000] * 6)
    expected = {(0, 16): [56, 239, 496, 726, 887, 974],     # low-pass: climbs toward 1000
                (0, 24): [56, 240, 497, 727, 887, 974],     # y1 kept 56.457, not 56
                (1, 16): [1000, 914, 831, 751, 674, 600],   # high-pass: jumps, then decays
                (1, 24): [1000, 914, 831, 751, 675, 601]}
    key = (SECTION, STATE_BITS)
    if key in expected:
        assert ys == expected[key], ys


@cocotb.test()
async def t3_impulse_response(dut):
    """One big sample, then zeros: checks the feedback path for 300 samples."""
    model = await setup(dut)
    await run(dut, model, [10000] + [0] * 299)


@cocotb.test()
async def t4_negative_step_rounding(dut):
    """Negative input: fails if a shift is logical (>>) instead of arithmetic (>>>),
    or if rounding is not 'add half, then shift'."""
    model = await setup(dut)
    await run(dut, model, [-1000] * 50 + [-1] * 50 + [1] * 50)


@cocotb.test()
async def t5_saturation(dut):
    """Full-scale square wave: the true output would exceed 16 bits, so y must clamp, not wrap."""
    model = await setup(dut)
    xs = [X_MAX if (i // 8) % 2 else X_MIN for i in range(400)]
    await run(dut, model, xs)
    assert model.bq.sat_events > 0, "stimulus never saturated: test is not checking clamping"


@cocotb.test()
async def t6_holds_when_not_valid(dut):
    """With in_valid low, out_valid=0 and nothing changes, even if x changes."""
    model = await setup(dut)
    await run(dut, model, [1000] * 3)
    for i in range(5):
        await step(dut, model, 9999, in_valid=0, cycle=3 + i)
    await run(dut, model, [1000] * 3)        # must continue as if the gap never happened


@cocotb.test()
async def t7_neural_test_signal(dut):
    """0.2 s of the fake recording (hum + spikes + hiss) from step 3, as ADC counts."""
    model = await setup(dut)
    _, x_uv, _ = make_test_signal(seconds=0.2, seed=1)
    await run(dut, model, np.round(x_uv / LSB_UV).astype(int))


@cocotb.test()
async def t8_random_vs_model(dut):
    """10k random cycles: extremes, gaps in in_valid, occasional resets."""
    rng = random.Random(42 + SECTION)
    model = await setup(dut)
    for i in range(10_000):
        r = rng.random()
        if r < 0.1:
            x = rng.choice([X_MIN, X_MAX, 0, -1, 1])
        elif r < 0.6:
            x = rng.randint(-2000, 2000)          # realistic sizes
        else:
            x = rng.randint(X_MIN, X_MAX)
        await step(dut, model, x,
                   in_valid=int(rng.random() < 0.7),
                   rst=int(rng.random() < 0.002),
                   cycle=i)


@cocotb.test()
async def t9_zero_input_settles(dut):
    """The deadband from step 2.4: signal, then silence. With 16-bit state the output gets
    stuck at a nonzero constant (section 1: -94). With 24-bit state it must reach exactly 0."""
    model = await setup(dut)
    _, x_uv, _ = make_test_signal(seconds=0.1, seed=1)
    await run(dut, model, np.round(x_uv / LSB_UV).astype(int))
    tail = await run(dut, model, [0] * 3000)
    if STATE_BITS >= 24:
        assert not any(tail[-100:]), f"output never settled to 0: last values {tail[-5:]}"
    else:
        dut._log.info(f"16-bit state, after 3000 zeros the output is stuck at {tail[-1]}")

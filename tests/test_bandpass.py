"""Self-checking cocotb tests: rtl/bandpass.v must match model/bandpass_fixed.py.

Run from the project root:  make test-bandpass   (16-bit and 24-bit STATE_BITS builds)

Unlike the single biquad, the output appears LATENCY cycles after the input. So instead of
comparing on the same cycle, every input pushes the model's answer onto a queue, and every
cycle where the RTL raises out_valid pops the oldest answer and compares. This works for
any latency and any pattern of gaps in in_valid. The latency itself is checked separately.
"""
import os
import random
from collections import deque

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from bandpass_fixed import LSB_UV, BandpassFixed
from design_bandpass import make_test_signal, sos

WIDTH = 16
LATENCY = 2                       # one register per biquad
X_MIN, X_MAX = -(1 << (WIDTH - 1)), (1 << (WIDTH - 1)) - 1
STATE_BITS = int(os.environ.get("BANDPASS_STATE_BITS", "24"))


class Checker:
    """Drives the DUT one cycle at a time and checks its output stream against the model."""

    def __init__(self, dut):
        self.dut = dut
        self.model = BandpassFixed(sos, io_bits=WIDTH, state_bits=STATE_BITS)
        self.expected = deque()       # model outputs not yet produced by the RTL
        self.outputs = []             # every y the RTL produced (out_valid=1), in order
        self.cycle = 0

    async def step(self, x=0, in_valid=1, rst=0):
        dut = self.dut
        dut.x.value, dut.in_valid.value, dut.rst.value = int(x), in_valid, rst
        if rst:
            self.model.reset()
            self.expected.clear()     # anything in flight is wiped by reset
        elif in_valid:
            self.expected.append(self.model.step(int(x)))
        await RisingEdge(dut.clk)
        await ReadOnly()
        ov, y = dut.out_valid.value, dut.y.value
        if not (ov.is_resolvable and y.is_resolvable):
            raise AssertionError(f"cycle {self.cycle}: outputs contain X/Z: out_valid={ov} y={y}. "
                                 "Is every instance port connected?")
        if int(ov):
            assert self.expected, (f"cycle {self.cycle}: out_valid=1 but no input is due yet "
                                   f"(y={y.to_signed()})")
            exp = self.expected.popleft()
            got = y.to_signed()
            assert got == exp, (f"{STATE_BITS}-bit state, output #{len(self.outputs)} "
                                f"(cycle {self.cycle}): RTL y={got}, model y={exp}")
            self.outputs.append(got)
        self.cycle += 1
        await FallingEdge(dut.clk)

    async def run(self, xs, gap=0):
        """Feed samples; `gap` idle cycles (in_valid=0) after each one."""
        for x in xs:
            await self.step(x)
            for _ in range(gap):
                await self.step(0, in_valid=0)

    async def flush(self):
        """Idle until everything in flight has come out, then check nothing is missing."""
        for _ in range(LATENCY + 2):
            await self.step(0, in_valid=0)
        assert not self.expected, f"{len(self.expected)} samples went in but never came out"


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value, dut.in_valid.value, dut.x.value = 1, 0, 0
    for _ in range(2):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst.value = 0
    return Checker(dut)


@cocotb.test()
async def t1_reset_values(dut):
    """After reset, out_valid=0 and y=0."""
    await setup(dut)
    await ReadOnly()
    ov, y = dut.out_valid.value, dut.y.value
    assert ov.is_resolvable and y.is_resolvable, (
        f"outputs contain X/Z after reset: out_valid={ov} y={y}. Is every instance port connected?")
    assert (int(ov), y.to_signed()) == (0, 0)


@cocotb.test()
async def t2_latency_is_two_cycles(dut):
    """One sample in: out_valid must rise exactly LATENCY cycles later, for exactly 1 cycle."""
    chk = await setup(dut)
    # seen[k] = out_valid just after clock edge k+1, counting the edge that takes the input as 1.
    # Section 0 registers on edge 1, section 1 on edge 2, so the 1 belongs at seen[LATENCY-1].
    await chk.step(1000)                                # the only valid input
    seen = [int(dut.out_valid.value)]
    for _ in range(5):
        await chk.step(0, in_valid=0)
        seen.append(int(dut.out_valid.value))
    expected = [0] * (LATENCY - 1) + [1] + [0] * (6 - LATENCY)
    assert seen == expected, (
        f"out_valid after clock edges 1..6 = {seen}, expected {expected} "
        f"(the output should appear on edge {LATENCY}, for one cycle)")


@cocotb.test()
async def t3_step_response_worked_example(dut):
    """Input jumps to 1000: the output rises, peaks, then decays back toward 0."""
    chk = await setup(dut)
    await chk.run([1000] * 12)
    await chk.flush()
    if STATE_BITS == 24:
        assert chk.outputs == [56, 235, 472, 660, 760, 775, 729, 648, 554, 463, 382, 313], chk.outputs


@cocotb.test()
async def t4_impulse_response(dut):
    chk = await setup(dut)
    await chk.run([10000] + [0] * 299)
    await chk.flush()


@cocotb.test()
async def t5_realistic_sample_rate(dut):
    """At 30 kHz with a fast clock, in_valid is high only once every many cycles."""
    chk = await setup(dut)
    _, x_uv, _ = make_test_signal(seconds=0.01, seed=2)
    await chk.run(np.round(x_uv / LSB_UV).astype(int), gap=7)
    await chk.flush()


@cocotb.test()
async def t6_saturation(dut):
    """Full-scale square wave: both sections must clamp, never wrap."""
    chk = await setup(dut)
    await chk.run([X_MAX if (i // 8) % 2 else X_MIN for i in range(400)])
    await chk.flush()


@cocotb.test()
async def t7_neural_test_signal(dut):
    """0.2 s of the fake recording (hum + spikes + hiss), back to back."""
    chk = await setup(dut)
    _, x_uv, _ = make_test_signal(seconds=0.2, seed=1)
    await chk.run(np.round(x_uv / LSB_UV).astype(int))
    await chk.flush()


@cocotb.test()
async def t8_random_vs_model(dut):
    """10k random cycles: extremes, random gaps in in_valid, occasional resets."""
    rng = random.Random(7)
    chk = await setup(dut)
    for _ in range(10_000):
        r = rng.random()
        if r < 0.1:
            x = rng.choice([X_MIN, X_MAX, 0, -1, 1])
        elif r < 0.6:
            x = rng.randint(-2000, 2000)
        else:
            x = rng.randint(X_MIN, X_MAX)
        await chk.step(x, in_valid=int(rng.random() < 0.7), rst=int(rng.random() < 0.002))
    await chk.flush()


@cocotb.test()
async def t9_zero_input_settles(dut):
    """Signal, then silence: with 24-bit state the whole filter must return to exactly 0."""
    chk = await setup(dut)
    _, x_uv, _ = make_test_signal(seconds=0.1, seed=1)
    await chk.run(np.round(x_uv / LSB_UV).astype(int))
    await chk.run([0] * 3000)
    await chk.flush()
    tail = chk.outputs[-100:]
    if STATE_BITS >= 24:
        assert not any(tail), f"output never settled to 0: last values {tail[-5:]}"
    else:
        dut._log.info(f"16-bit state: after 3000 zeros the output is stuck at {tail[-1]}")

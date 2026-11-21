"""Self-checking cocotb tests: rtl/lif_neuron.v must match model/lif.py on every cycle."""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from lif import LifNeuron

WIDTH, LEAK_SHIFT, THRESHOLD = 16, 4, 1000   # must match the RTL parameters in tests/Makefile
IN_MIN, IN_MAX = -(1 << (WIDTH - 1)), (1 << (WIDTH - 1)) - 1


async def setup(dut):
    """Start the clock, reset both the DUT and a fresh model."""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value, dut.en.value, dut.in_current.value = 1, 0, 0
    for _ in range(2):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst.value = 0
    return LifNeuron(WIDTH, LEAK_SHIFT, THRESHOLD)


async def step(dut, model, in_current, en=1, rst=0, cycle=0):
    """Drive one cycle on both, then assert they agree. Returns (spike, v)."""
    dut.in_current.value, dut.en.value, dut.rst.value = in_current, en, rst
    if rst:
        model.reset()
        exp = (0, 0)
    else:
        exp = model.step(in_current, en)

    await RisingEdge(dut.clk)
    await ReadOnly()                                   # outputs have settled after the edge
    got = (int(dut.spike.value), dut.v.value.to_signed())
    assert got == exp, (
        f"cycle {cycle}: in={in_current} en={en} rst={rst} -> "
        f"RTL (spike, v)={got}, model={exp}"
    )
    await FallingEdge(dut.clk)                         # leave read-only phase before driving again
    return got


@cocotb.test()
async def worked_example_no_fire(dut):
    """Input 50: v rises to 800 and never fires (doc section 2.3)."""
    model = await setup(dut)
    for i in range(300):
        spike, v = await step(dut, model, 50, cycle=i)
        assert spike == 0
    assert v == 800


@cocotb.test()
async def worked_example_fires(dut):
    """Input 100: fires every 16 steps."""
    model = await setup(dut)
    fire_steps = []
    for i in range(1, 101):
        spike, _ = await step(dut, model, 100, cycle=i)
        if spike:
            fire_steps.append(i)
    assert fire_steps == [16, 32, 48, 64, 80, 96], fire_steps


@cocotb.test()
async def truncation_dead_zone(dut):
    """Same input settles at 815 coming down from above, vs 800 coming up from below."""
    model = await setup(dut)
    for i in range(300):
        await step(dut, model, 60, cycle=i)
    for i in range(300):
        _, v = await step(dut, model, 50, cycle=300 + i)
    assert v == 815


@cocotb.test()
async def enable_holds_state(dut):
    """With en low, v holds and spike stays 0."""
    model = await setup(dut)
    for i in range(10):
        _, held = await step(dut, model, 70, cycle=i)
    for i in range(20):
        spike, v = await step(dut, model, 500, en=0, cycle=10 + i)
        assert (spike, v) == (0, held)


@cocotb.test()
async def random_vs_model(dut):
    """20k random cycles: extremes, negatives, random enable and resets."""
    rng = random.Random(1234)                          # fixed seed so failures are reproducible
    model = await setup(dut)
    spikes = 0
    for i in range(20_000):
        r = rng.random()
        if r < 0.05:
            x = rng.choice([IN_MIN, IN_MAX, 0, -1, 1, THRESHOLD - 1, THRESHOLD])
        elif r < 0.25:
            x = rng.randint(IN_MIN, IN_MAX)
        else:
            x = rng.randint(-50, 200)                  # the interesting range near threshold
        spike, _ = await step(dut, model, x,
                              en=int(rng.random() < 0.9),
                              rst=int(rng.random() < 0.002),
                              cycle=i)
        spikes += spike
    dut._log.info(f"20000 cycles matched the model, {spikes} spikes")
    assert spikes > 0                                  # make sure the test actually exercised firing

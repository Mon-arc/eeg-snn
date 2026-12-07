"""Demo (not a pass/fail test suite): run the fake neural recording through rtl/bandpass.v.

Run from the project root:  make demo-bandpass
  - the clock runs at the real 30 kHz sample rate, so waveform time = recording time
  - saves the RTL's output to sim/bandpass_demo.npz for model/plot_bandpass_rtl.py
  - writes a waveform (tests/sim_build/bandpass_demo/bandpass.fst) for `make wave-bandpass`
It still checks every output against the golden model, so the plot can be trusted.
"""
import os

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from bandpass_fixed import LSB_UV, BandpassFixed
from design_bandpass import FS, make_test_signal, sos

SECONDS = 0.5
SEED = 0                                   # same recording as docs/img/bandpass.png
STATE_BITS = int(os.environ.get("BANDPASS_STATE_BITS", "24"))
OUT = os.path.join(os.path.dirname(__file__), "..", "sim", "bandpass_demo.npz")


@cocotb.test()
async def demo(dut):
    period_ps = 2 * round(1e12 / FS / 2)                # 33,333,334 ps: one sample per clock
    cocotb.start_soon(Clock(dut.clk, period_ps, unit="ps").start())

    _, x_uv, spike_idx = make_test_signal(seconds=SECONDS, seed=SEED)
    x = np.round(x_uv / LSB_UV).astype(int)
    model = BandpassFixed(sos, io_bits=16, state_bits=STATE_BITS)
    expected = [model.step(int(v)) for v in x]

    dut.rst.value, dut.in_valid.value, dut.x.value = 1, 0, 0
    for _ in range(2):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst.value = 0

    y = []
    for i in range(len(x) + 3):                          # +3: let the last samples come out
        dut.in_valid.value = int(i < len(x))
        dut.x.value = int(x[i]) if i < len(x) else 0
        await RisingEdge(dut.clk)
        await ReadOnly()
        if int(dut.out_valid.value):
            y.append(dut.y.value.to_signed())
        await FallingEdge(dut.clk)

    assert y == expected, "RTL output differs from the golden model"
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    np.savez(OUT, x=x, y_rtl=np.array(y), spike_idx=spike_idx, fs=FS, lsb_uv=LSB_UV,
             state_bits=STATE_BITS)
    dut._log.info(f"{len(y)} samples, matches the golden model; saved {os.path.abspath(OUT)}")

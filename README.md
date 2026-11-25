# eeg-snn

Goal: detect patterns (e.g. seizures) in public EEG data using a spiking neural network written in Verilog, simulated with open-source tools, and later run on an FPGA.

## Setup
- Tools run in Docker using the **IIC-OSIC-TOOLS** image (`hpretl/iic-osic-tools`), which bundles Icarus Verilog, Verilator, Yosys, GTKWave, cocotb, OpenROAD and more.
- This folder is shared into the container at `/foss/designs/eeg-snn`, so files can be edited on the host and built inside the container.
- No FPGA board yet. Everything is simulation for now.

## What's working
- `rtl/lif_neuron.v`: a leaky integrate-and-fire neuron. Each step it leaks (`v -= v >>> 4`, a shift instead of a multiply), adds the input, and fires a spike and resets when it reaches the threshold.
- `tb/tb_lif_neuron.v`: a testbench with weak, medium and strong input. Results: 0, 8 and 50 spikes over 200 steps. Weak input never fires because the leak cancels it.
- `model/lif.py`: a bit-exact Python golden model of the neuron (`python3 model/lif.py` prints the worked examples).
- `tests/test_lif_neuron.py`: self-checking cocotb tests. Every cycle, the RTL is compared against the golden model and any mismatch fails the test. Covers the worked examples, the truncation dead zone (input 50 settles at 800 from below but 815 from above), enable/hold, and 20k random cycles with extremes and resets. All 5 pass, and a planted bug (`LEAK_SHIFT=3`) makes all 5 fail.
- Yosys synthesis: about 201 logic cells and no multipliers.
- Fixed-point note: THRESHOLD must be at most 2^(WIDTH-1)-1, or `v` can wrap negative when stored. The model raises an error on bad values.

## Commands (run from this folder)
| Command | What it does |
|---|---|
| `make up` | Start the container (once per boot) |
| `make sim` | Run the simulation, writes `sim/lif_neuron.vcd` |
| `make test` | Self-checking tests for every module: RTL vs golden model (fails on any mismatch) |
| `make test-<module>` | Tests for one module, e.g. `make test-moving_avg2` |
| `make synth` | Synthesize and show the resource count |
| `make wave` | Open the waveform in GTKWave |
| `make shell` | Open a shell inside the container |
| `make down` | Stop the container |

## Layout
- `rtl/`: the hardware design. Portable Verilog with no vendor-specific code.
- `tb/`: plain Verilog testbench (prints only).
- `model/`: Python golden models.
- `tests/`: cocotb self-checking tests.
- `boards/`: board-specific wrappers (pins, clocks, I/O) go here, so porting to a new FPGA means writing a new wrapper.
- `data/`: EEG data.
- `sim/`: simulation output.

## Next steps
Direction: **intracortical spike detector**. Implanted electrode arrays record many channels at ~30 kHz, far too much data to transmit wirelessly, so spikes are detected on-chip and only the events are sent (roughly 1000x less data).

Planned pipeline, each block with a Python golden model and a self-checking cocotb test:

```
samples -> [bandpass 300-3000 Hz] -> [noise estimator] -> [threshold compare] -> [refractory FSM] -> events
```

1. Bandpass filter as cascaded IIR biquads (coefficients designed in Python, quantized to fixed point).
2. Noise estimator: cheap running median of |x| (one register and a comparator per channel).
3. Threshold at -k*sigma, plus a refractory period so one spike isn't counted twice.
4. Score on recordings with known spike times (SpikeForest / MEArec): precision and recall.
5. Time-multiplex one pipeline across many channels; report resources and max channel count.

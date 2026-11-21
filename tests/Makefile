# cocotb test runner. Run via `make test` from the project root (inside the container).
SIM             ?= icarus
TOPLEVEL_LANG    = verilog
VERILOG_SOURCES  = $(CURDIR)/../rtl/lif_neuron.v
COCOTB_TOPLEVEL  = lif_neuron
COCOTB_TEST_MODULES = test_lif_neuron
export PYTHONPATH := $(CURDIR)/../model:$(PYTHONPATH)

# RTL parameters, must match tests/test_lif_neuron.py.
# Overridable for experiments, e.g. `make LEAK_SHIFT=3` (the tests should then fail).
WIDTH      ?= 16
LEAK_SHIFT ?= 4
THRESHOLD  ?= 1000
COMPILE_ARGS += -Plif_neuron.WIDTH=$(WIDTH) -Plif_neuron.LEAK_SHIFT=$(LEAK_SHIFT) -Plif_neuron.THRESHOLD=$(THRESHOLD)

include $(shell cocotb-config --makefiles)/Makefile.sim

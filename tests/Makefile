# cocotb test runner, one module at a time. Normally run from the project root:
#   make test                  all modules
#   make test-moving_avg2      one module
#
# Each module <dut> needs rtl/<dut>.v, tests/test_<dut>.py, and (usually) model/<dut>.py.
SIM             ?= icarus
TOPLEVEL_LANG    = verilog
DUT             ?= lif_neuron
RTL_DIR         ?= $(CURDIR)/../rtl
VERILOG_SOURCES  = $(RTL_DIR)/$(DUT).v
COCOTB_TOPLEVEL  = $(DUT)
COCOTB_TEST_MODULES = test_$(DUT)
SIM_BUILD        = sim_build/$(DUT)
COCOTB_RESULTS_FILE = sim_build/$(DUT)/results.xml
export PYTHONPATH := $(CURDIR)/../model:$(PYTHONPATH)

# Per-module RTL parameters. They must match the constants at the top of tests/test_<dut>.py.
# Overridable for experiments, e.g. `make DUT=lif_neuron LEAK_SHIFT=3` (tests should then fail).
ifeq ($(DUT),lif_neuron)
WIDTH      ?= 16
LEAK_SHIFT ?= 4
THRESHOLD  ?= 1000
COMPILE_ARGS += -Plif_neuron.WIDTH=$(WIDTH) -Plif_neuron.LEAK_SHIFT=$(LEAK_SHIFT) -Plif_neuron.THRESHOLD=$(THRESHOLD)
endif

ifeq ($(DUT),moving_avg2)
WIDTH ?= 16
COMPILE_ARGS += -Pmoving_avg2.WIDTH=$(WIDTH)
endif

include $(shell cocotb-config --makefiles)/Makefile.sim

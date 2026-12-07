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

# biquad: one build per filter section. The coefficients come straight from the golden
# model, so the RTL and the Python always use the same numbers.
# Usage: make DUT=biquad SECTION=1 STATE_BITS=24
ifeq ($(DUT),biquad)
WIDTH      ?= 16
SECTION    ?= 0
STATE_BITS ?= 16
COEFS   := $(shell python3 -c "import sys; sys.path.insert(0, '$(CURDIR)/../model'); \
             from bandpass_fixed import quantize_coeffs; from design_bandpass import sos; \
             c = quantize_coeffs(sos)[$(SECTION)]; \
             print(' '.join(f'-Pbiquad.{n}={v}' for n, v in zip(['B0','B1','B2','A1','A2'], c)))")
COMPILE_ARGS += -Pbiquad.WIDTH=$(WIDTH) -Pbiquad.STATE_BITS=$(STATE_BITS) $(COEFS)
SIM_BUILD           = sim_build/biquad_s$(SECTION)_w$(STATE_BITS)
COCOTB_RESULTS_FILE = $(SIM_BUILD)/results.xml
export BIQUAD_SECTION    := $(SECTION)
export BIQUAD_STATE_BITS := $(STATE_BITS)
endif

# bandpass: two biquads, so it needs both source files. Coefficients for both sections
# come from the golden model, as for the biquad. Usage: make DUT=bandpass STATE_BITS=16
ifeq ($(DUT),bandpass)
WIDTH      ?= 16
STATE_BITS ?= 24
VERILOG_SOURCES = $(RTL_DIR)/bandpass.v $(RTL_DIR)/biquad.v
COEFS   := $(shell python3 -c "import sys; sys.path.insert(0, '$(CURDIR)/../model'); \
             from bandpass_fixed import quantize_coeffs; from design_bandpass import sos; \
             print(' '.join(f'-Pbandpass.S{s}_{n}={v}' for s, c in enumerate(quantize_coeffs(sos)) \
                            for n, v in zip(['B0','B1','B2','A1','A2'], c)))")
COMPILE_ARGS += -Pbandpass.WIDTH=$(WIDTH) -Pbandpass.STATE_BITS=$(STATE_BITS) $(COEFS)
SIM_BUILD           = sim_build/bandpass_w$(STATE_BITS)
COCOTB_RESULTS_FILE = $(SIM_BUILD)/results.xml
export BANDPASS_STATE_BITS := $(STATE_BITS)
endif

include $(shell cocotb-config --makefiles)/Makefile.sim

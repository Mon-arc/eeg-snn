# Runs the tools inside the IIC-OSIC-TOOLS container.
# The project folder is mounted at /foss/designs/eeg-snn inside it.
#
#   make up      start the container (once per boot)
#   make sim     simulate the LIF neuron, writes sim/lif_neuron.vcd
#   make test    self-checking cocotb tests for every module: RTL vs Python golden model
#   make test-X  tests for one module, e.g. make test-moving_avg2
#   make synth   synthesize with Yosys and print a resource count (synth-X for one module)
#   make lint    strict Verilator checks on all RTL
#   make bandpass  design the bandpass filter in Python, write docs/img/bandpass.png
#   make fixed     measure the fixed-point filter vs the ideal one, write docs/img/bandpass_fixed.png
#   make wave    open the waveform in GTKWave
#   make shell   open a shell inside the container
#   make down    stop the container

SHELL     := /bin/bash
.SHELLFLAGS := -o pipefail -c

IMAGE     := hpretl/iic-osic-tools:latest
NAME      := osic
WORKDIR   := /foss/designs/eeg-snn
RUN       := docker exec -w $(WORKDIR) $(NAME) bash -lc

# Modules with cocotb tests (rtl/<name>.v + tests/test_<name>.py)
DUTS      := lif_neuron moving_avg2 biquad bandpass
SIMPLE    := $(filter-out biquad bandpass,$(DUTS))   # these two have their own rules below

.PHONY: up down shell sim test synth lint wave bandpass fixed noise clean demo-bandpass wave-bandpass
.PHONY: $(addprefix test-,$(DUTS)) $(addprefix synth-,$(DUTS))

up:
	@docker ps --format '{{.Names}}' | grep -qx $(NAME) || \
	docker run -d --name $(NAME) --rm \
	  --user $(shell id -u):$(shell id -g) \
	  -v $(CURDIR):$(WORKDIR) \
	  -e DISPLAY=$(DISPLAY) -v /tmp/.X11-unix:/tmp/.X11-unix \
	  $(IMAGE) --skip sleep infinity

down:
	docker stop $(NAME)

shell:
	docker exec -it -w $(WORKDIR) $(NAME) bash

sim:
	@$(RUN) "iverilog -g2012 -o sim/tb_lif_neuron.vvp rtl/lif_neuron.v tb/tb_lif_neuron.v && vvp -n sim/tb_lif_neuron.vvp" 2>&1 | grep -v "^\[INFO\]"

# Runs every module's tests, then fails if any module failed.
test:
	@failed=""; for d in $(DUTS); do $(MAKE) -s test-$$d || failed="$$failed $$d"; done; \
	if [ -n "$$failed" ]; then echo "FAILED:$$failed"; exit 1; else echo "ALL MODULES PASSED"; fi

# Removing sim_build/<dut> first means parameter or source changes are always picked up.
$(addprefix test-,$(SIMPLE)): test-%:
	@rm -rf tests/sim_build/$*
	@$(RUN) "make -s -C tests DUT=$*" 2>&1 | grep -v "^\[INFO\]"

# The biquad is tested per filter section (different coefficients) and per feedback width:
# 16-bit state (the original design) and 24-bit (the deadband fix chosen in `make fixed`).
test-biquad:
	@rm -rf tests/sim_build/biquad_s*
	@for w in 16 24; do for s in 0 1; do \
	  echo "--- biquad section $$s, $$w-bit state ---"; \
	  $(RUN) "make -s -C tests DUT=biquad SECTION=$$s STATE_BITS=$$w" 2>&1 | grep -v "^\[INFO\]" || exit 1; \
	done; done

# The full filter, with 16-bit and 24-bit feedback state.
test-bandpass:
	@rm -rf tests/sim_build/bandpass_w*
	@for w in 16 24; do \
	  echo "--- bandpass, $$w-bit state ---"; \
	  $(RUN) "make -s -C tests DUT=bandpass STATE_BITS=$$w" 2>&1 | grep -v "^\[INFO\]" || exit 1; \
	done

# Synthesize one module and print its cell count, e.g. make synth-moving_avg2 (plain `make synth` = lif_neuron)
synth: synth-lif_neuron
$(addprefix synth-,$(DUTS)): synth-%:
	@$(RUN) "yosys -q -p 'read_verilog rtl/*.v; synth -top $*; tee -o /dev/stdout stat'" 2>&1 | grep -v "^\[INFO\]"

# Strict static checks (Verilator) on every RTL file: width mismatches, unused signals, latches...
lint:
	@$(RUN) "for f in rtl/*.v; do verilator --lint-only -Wall -y rtl \$$f && echo \"clean: \$$f\"; done" 2>&1 | grep -v "^\[INFO\]"

bandpass:
	@$(RUN) "python3 model/design_bandpass.py" 2>&1 | grep -v "^\[INFO\]"

fixed:
	@$(RUN) "python3 model/analyze_bandpass_fixed.py" 2>&1 | grep -v "^\[INFO\]"

noise:
	@$(RUN) "python3 model/noise_explore.py" 2>&1 | grep -v "^\[INFO\]"

# Run the fake recording through rtl/bandpass.v at the real 30 kHz rate: checks it against
# the golden model, plots docs/img/bandpass_rtl.png, and saves a waveform for wave-bandpass.
demo-bandpass:
	@rm -rf tests/sim_build/bandpass_demo
	@$(RUN) "make -s -C tests DUT=bandpass COCOTB_TEST_MODULES=demo_bandpass WAVES=1 \
	  SIM_BUILD=sim_build/bandpass_demo && python3 model/plot_bandpass_rtl.py" 2>&1 | grep -v "^\[INFO\]"

# Open that waveform with a saved layout (docs/bandpass.gtkw: analog traces of x, mid, y).
wave-bandpass:
	@xhost +SI:localuser:$(shell id -un) >/dev/null
	@docker exec -d -w $(WORKDIR) $(NAME) bash -lc "gtkwave tests/sim_build/bandpass_demo/bandpass.fst docs/bandpass.gtkw"

# Open the waveform in GTKWave on your desktop (via XWayland).
# xhost only allows your own user account to connect, not everyone.
wave:
	@xhost +SI:localuser:$(shell id -un) >/dev/null
	@docker exec -d -w $(WORKDIR) $(NAME) bash -lc "gtkwave sim/lif_neuron.vcd"

clean:
	rm -rf sim/*.vvp sim/*.vcd tests/sim_build tests/results.xml tests/__pycache__ model/__pycache__

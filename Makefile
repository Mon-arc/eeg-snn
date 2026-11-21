# Runs the tools inside the IIC-OSIC-TOOLS container.
# The project folder is mounted at /foss/designs/eeg-snn inside it.
#
#   make up      start the container (once per boot)
#   make sim     simulate the LIF neuron, writes sim/lif_neuron.vcd
#   make test    self-checking cocotb tests: RTL vs Python golden model
#   make synth   synthesize with Yosys and print a resource count
#   make wave    open the waveform in GTKWave
#   make shell   open a shell inside the container
#   make down    stop the container

SHELL     := /bin/bash
.SHELLFLAGS := -o pipefail -c

IMAGE     := hpretl/iic-osic-tools:latest
NAME      := osic
WORKDIR   := /foss/designs/eeg-snn
RUN       := docker exec -w $(WORKDIR) $(NAME) bash -lc

.PHONY: up down shell sim test synth wave clean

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

test:
	@$(RUN) "make -s -C tests" 2>&1 | grep -v "^\[INFO\]"

synth:
	@$(RUN) "yosys -q -p 'read_verilog rtl/lif_neuron.v; synth -top lif_neuron; tee -o /dev/stdout stat'" 2>&1 | grep -v "^\[INFO\]"

# Open the waveform in GTKWave on your desktop (via XWayland).
# xhost only allows your own user account to connect, not everyone.
wave:
	@xhost +SI:localuser:$(shell id -un) >/dev/null
	@docker exec -d -w $(WORKDIR) $(NAME) bash -lc "gtkwave sim/lif_neuron.vcd"

clean:
	rm -rf sim/*.vvp sim/*.vcd tests/sim_build tests/results.xml tests/__pycache__ model/__pycache__

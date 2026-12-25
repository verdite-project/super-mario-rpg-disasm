# Use a build directory of your own: make BUILD=build/<name>
PYTHON ?= python
BUILD  ?= build/default

.PHONY: all setup build check trace lint moved sample clean

all: build

setup:
	$(PYTHON) tools/setup.py

build:
	$(PYTHON) tools/build.py --build-dir $(BUILD)

# after a change of the seeds
trace:
	$(PYTHON) tools/dis/trace.py
	$(PYTHON) tools/dis/reloc.py

lint:
	$(PYTHON) tools/lint.py

# the toolkit is the pinned commit, unmodified, the code map is what the seeds give, no entry of the
# database was dropped, the tools do what their own tests say, and the ROM is the original's
check:
	$(PYTHON) tools/check.py --build-dir $(BUILD)

# the same game with every file at another address ($(BUILD)-rot), and with bytes inserted ($(BUILD)-pad), side by side
moved:
	$(PYTHON) tools/build.py --build-dir $(BUILD) --moved

# the jobs of [emulator] sample in game.toml, on the original and on both moved ROMs
sample:
	$(PYTHON) tools/emu/movedcheck.py $(BUILD)-moved --sample --layout pad=pad=16,data=16 --layout even=shuffle=1,keep=2

clean:
	$(PYTHON) tools/build.py --build-dir $(BUILD) --clean -q

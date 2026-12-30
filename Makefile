SOURCES := Makefile $(wildcard src/*.nara std/*.nara std/extras/*.nara)
NARAI_SOURCES := $(wildcard src/narai/*.nara)

.PHONY: all bootstrap verify test bench install rollback wasm

all: build/stage2 build/stage2.asm

narai: build/narai
	cp $< build/narai.tmp && mv build/narai.tmp $@

wasm: build/nara.wasm

build/nara.wasm: build/stage2 $(SOURCES)
	build/stage2 --target wasm -o $@ src/web_main.nara

ifeq ($(wildcard nara),)
nara: bootstrap
endif

# Refresh the seed from build/stage3.asm after make verify and make test.
bootstrap: bootstrap/linux-x86_64.asm | build/std
	nasm -felf64 -O1 -o build/seed.o $<
	ld -o build/seed build/seed.o
	build/seed -o build/stage1 src/nara.nara
	$(call promote,build/stage1)

build/stage2 build/stage2.asm &: nara $(SOURCES) | build/std
	./nara --keep-asm -o build/stage2 src/nara.nara

build/narai: build/stage2 $(SOURCES) $(NARAI_SOURCES)
	build/stage2 -o $@ src/narai/narai.nara

verify: all
	build/stage2 --keep-asm -o build/stage3 src/nara.nara
	# An older ./nara may have generated different code for stage 2.
	cmp -s build/stage2.asm build/stage3.asm || build/stage3 --keep-asm -o build/stage2 src/nara.nara
	cmp build/stage2.asm build/stage3.asm

test: all
	pytest -q

# Compare the installed compiler with the edited one, or any two with OLD and NEW.
OLD ?= ./nara
NEW ?= build/stage2

bench: all
	python3 benchmarks/compare.py $(OLD) $(NEW)

define promote
	if test -f nara; then cp nara build/previous.tmp && mv build/previous.tmp build/previous; fi
	mv $(1) nara
endef

install: verify
	$(call promote,build/stage2)

rollback:
	mv build/previous nara
	touch nara

build/std:
	mkdir -p build
	ln -sfn ../std $@

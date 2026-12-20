NAME := $(notdir $(CURDIR))
.PHONY: build check test replay bootstrap
build:
	./tools/k1 build . --optimize
	mkdir -p bin
	cp ".k1-out/$(NAME)" bin/red-k1
check:
	./tools/k1 check .
test:
	./tools/k1 test .
replay: build
	python3 tests/replay.py --k1 bin/red-k1
bootstrap:
	./tools/bootstrap

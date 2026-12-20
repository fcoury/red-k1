NAME := $(notdir $(CURDIR))
.PHONY: build check test replay bootstrap
build:
	./tools/k1 build . --optimize
	mkdir -p bin
	# Replace the inode so running editors and macOS signatures stay valid.
	cp ".k1-out/$(NAME)" bin/.red-k1-next
	mv bin/.red-k1-next bin/red-k1
check:
	./tools/k1 check .
test:
	./tools/k1 test .
replay: build
	python3 tests/replay.py --k1 bin/red-k1
bootstrap:
	./tools/bootstrap

APP := bin/Red K1.app/Contents
.PHONY: desktop
desktop:
	./tools/k1 build . -Ddesktop --optimize
ifeq ($(shell uname -s),Darwin)
	mkdir -p "$(APP)/MacOS" "$(APP)/Resources"
	cp ".k1-out/$(NAME)" bin/.red-k1-desktop-next
	mv bin/.red-k1-desktop-next "$(APP)/MacOS/red-k1-desktop"
	cp desktop/Info.plist "$(APP)/"
	cp desktop/RedK1.icns "$(APP)/Resources/"
	codesign --force -s - "bin/Red K1.app"
	codesign --verify --strict "bin/Red K1.app"
else
	mkdir -p bin
	cp ".k1-out/$(NAME)" bin/.red-k1-desktop-next
	mv bin/.red-k1-desktop-next bin/red-k1-desktop
endif

.PHONY: windows stage-windows package-windows intel-mac package-intel-mac package
windows:
	python3 tools/windows.py
stage-windows:
	python3 tools/package.py --windows --stage-only
package-windows:
	python3 tools/package.py --windows
intel-mac:
	python3 tools/intel_mac.py
package-intel-mac: intel-mac
	python3 tools/package.py --intel-macos
package: build
	$(MAKE) desktop
	python3 tools/package.py

.PHONY: verify sanitize bench
verify: build
	bin/red-k1 --self-check
	@if [ "$$(uname -s)" = Linux ]; then (ulimit -v 131072 && bin/red-k1 --self-check); fi
	python3 tests/key_protocol.py
	./tools/k1 test .
	./tools/k1 test . --optimize
	python3 tests/replay.py --k1 bin/red-k1
	python3 -m unittest discover -s tests -p '*_test.py' -v
sanitize:
	./tools/k1 test . --sanitize
bench: build
	bin/red-k1 --bench
	python3 tools/latency.py

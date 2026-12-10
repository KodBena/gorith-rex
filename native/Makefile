# Native accelerator for gorith-rex (optional: the Python strategies are the contract).
#
#   make            build build/librex_kernel.so
#   make install    stage the native library and ABI sources inside the Python package
#   make asan       build build/librex_kernel_asan.so with AddressSanitizer and UBSan
#   make clean
#
# Run the sanitizer build from Python with:
#   LD_PRELOAD="$(g++ -print-file-name=libasan.so) $(g++ -print-file-name=libstdc++.so)" \
#   ASAN_OPTIONS=detect_leaks=0 \
#   REX_NATIVE_LIB=native/build/librex_kernel_asan.so python -m pytest tests/test_native.py
CXX ?= g++
CC ?= cc
CXXFLAGS ?= -O2 -Wall -Wextra -Wpedantic
PACKAGE_NATIVE_DIR := ../src/gorith_rex/_native

all: build/librex_kernel.so

build/librex_kernel.so: rex_kernel.cpp rex_kernel.h
	mkdir -p build
	$(CXX) $(CXXFLAGS) -std=c++20 -fPIC -shared -o $@ $<

install: build/librex_kernel.so
	mkdir -p $(PACKAGE_NATIVE_DIR)
	install -m 755 build/librex_kernel.so $(PACKAGE_NATIVE_DIR)/librex_kernel.so
	install -m 644 rex_kernel.cpp rex_kernel.h Makefile $(PACKAGE_NATIVE_DIR)/

header-check: rex_kernel.h
	printf '%s\n' '#include "rex_kernel.h"' 'int main(void) { return rex_abi_version() == REX_KERNEL_ABI_VERSION ? 0 : 1; }' | $(CC) -std=c11 -Wall -Wextra -Werror -I. -x c -fsyntax-only -

asan: rex_kernel.cpp rex_kernel.h
	mkdir -p build
	$(CXX) $(CXXFLAGS) -std=c++20 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -fPIC -shared -o build/librex_kernel_asan.so $<

clean:
	rm -rf build $(PACKAGE_NATIVE_DIR)

.PHONY: all install header-check asan clean

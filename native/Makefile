# Native accelerator for gorith-rex (optional: the Python strategies are the contract).
#
#   make            build build/librex_kernel.so
#   make asan       build build/librex_kernel_asan.so with AddressSanitizer and UBSan
#   make clean
#
# Run the sanitizer build from Python with:
#   LD_PRELOAD="$(g++ -print-file-name=libasan.so) $(g++ -print-file-name=libstdc++.so)" \
#   ASAN_OPTIONS=detect_leaks=0 \
#   REX_NATIVE_LIB=native/build/librex_kernel_asan.so python -m pytest tests/test_native.py
CXX ?= g++
CXXFLAGS ?= -std=c++20 -O2 -Wall -Wextra -Wpedantic -fPIC

all: build/librex_kernel.so

build/librex_kernel.so: rex_kernel.cpp rex_kernel.h
	mkdir -p build
	$(CXX) $(CXXFLAGS) -shared -o $@ $<

asan: rex_kernel.cpp rex_kernel.h
	mkdir -p build
	$(CXX) -std=c++20 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -fPIC -shared -o build/librex_kernel_asan.so $<

clean:
	rm -rf build

.PHONY: all asan clean

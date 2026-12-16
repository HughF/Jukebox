CC     ?= cc
CFLAGS ?= -O2 -Wall -Wextra -Werror -std=c11 -fPIC
CORE    = ../core

build/libjuke_host.so: $(CORE)/juke_core.c $(CORE)/juke_core.h host_hal.c
	mkdir -p build
	$(CC) $(CFLAGS) -I$(CORE) -shared -o $@ $(CORE)/juke_core.c host_hal.c

clean:
	rm -rf build

.PHONY: clean

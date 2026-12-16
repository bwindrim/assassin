target=as6809

objects=memory.o \
	addr.o \
	as.o \
	defop.o \
	err.o \
	eval.o \
	gen.o \
	globals.o \
	macro.o \
	optype.o \
	parseopt.o \
	recog.o \
	search.o \
	symbol.o

CC=gcc
DEFINES=
DBGFLAGS=-g
CFLAGS=$(DBGFLAGS) $(DEFINES) -Wall
LDFLAGS=$(DBGFLAGS)
PYTHON ?= python3

$(target) : $(objects)
	$(CC) $(LDFLAGS) -o $(target) $(objects)

$(objects): $(wildcard *.h)


.PHONY : clean test
test: $(target)
	$(PYTHON) -m unittest discover -s tests -v

clean :
	rm $(target) $(objects)



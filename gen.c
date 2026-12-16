#define _POSIX_C_SOURCE 200809L
/********************************
 *				*
 *   Assassin - 6809 assembler	*
 *				*
 *     Brian Windrim 6/11/88	*
 *				*
 *    gen.c - function module	*
 *				*
 ********************************/

#include <stdio.h>
#include <setjmp.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include "memory.h"

#include "const.h"
#include "typedefs.h"
#include "err.h"
#include "globals.h"
#include "gen.h"

byte genbuffer [GEN_BUFF_SIZE];
byte_ptr	genptr;

static FILE    *gen_file;
static char *output_name, *temporary_name;

void gen_abort (void)
{
  if (gen_file)
    { fclose (gen_file); gen_file = NULL; }
  if (temporary_name)
    { unlink (temporary_name); temporary_name = NULL; }
}
static unsigned int written_length;
static int emission_error;

/* Instruction handlers may reset error while selecting an opcode. Preserve
   emission failures until the complete source line has been processed. */
void gen_check_error (void)
{
  if (emission_error)
    error = emission_error;
  emission_error = noerror;
}

static void size_failure (void)
{
  fprintf (stderr, "** Error -  Output exceeds EX9 limits.\n");
  exit (1);
}

static void count_code (unsigned int length)
{
  if (length > 65535U || code_length > 65535U - length)
    size_failure ();
  code_length += length;
}

static void write_failure (void)
{
  fprintf (stderr, errfrmstr, errtext [outerrstr]);
  exit (1);
}


void	gen_init(unsigned int address)
{
  emission_error = noerror;
  load_addr =
  exe_addr  =
  genaddr   = address;
  genptr    = genbuffer;
}

void gen_org (unsigned int address)
{
  if (error) return;
  if (address > 65535U)
    size_failure ();
  if (address < genaddr)
    { error = orgbackerr; return; }
  if (genaddr == load_addr)
    {
      load_addr = exe_addr = genaddr = address;
    }
  else
    {
      /* EX9 represents one contiguous image. Fill a forward gap exactly
         as DS does instead of moving the address without writing bytes. */
      nextaddr = address;
    }
}

void gen_exec (unsigned int address)
{
    if (address > 65535U)
      size_failure ();
    error = noerror;

    if (load_addr == exe_addr)
	exe_addr = address;
    else
	error = exeadderr;
}

static int room_for (unsigned int length)
{
  unsigned int buffered = genptr - genbuffer;
  if (genaddr > 65536U || length > 65536U - genaddr ||
      buffered > 65536U - genaddr - length)
    { emission_error = error = addrwraperr; return FALSE; }
  return TRUE;
}

void genbyte (int data)
{
  if (data > 255 || data < -128)
    emission_error = error = byterrstr;
  else if (room_for (1))
    *genptr++ = data;
}

void genword (int data)
{
  if (data > 65535 || data < -32768)
    emission_error = error = worderrstr;
  else if (room_for (2))
    {
      unsigned int word = (unsigned int) data & 0xffffU;
      *genptr++ = word >> 8;
      *genptr++ = word;
    }
}

void	genbytebyte (int data1, int data2) /* FixMe */
{
  genbyte (data1);
  genbyte (data2);
}

void	genbyteword (int data1, int data2)
{
  genbyte (data1);
  genword (data2);
}

void	genwordword (int data1, int data2)
{
  genword (data1);
  genword (data2);
}

void	genstring (const char *ptr)
{
  if (NULL == ptr)
    error = badstrerr;
  else if (room_for (strlen (ptr)))
    while (*ptr)
      *genptr++ = *ptr++;
}

void	dumpcode (void)
{
  int length = genptr - genbuffer;

  if (length > 0)
    {
      if (!gen)
        {
          if (pass <= 1) count_code (length);
        }
      else
        {
          if (written_length > 65535U - (unsigned int) length)
            size_failure ();
          if ((size_t) length != fwrite (genbuffer, 1, length, gen_file))
            write_failure ();
          written_length += length;
        }

      genaddr += length;
      genptr = genbuffer;
    }
}

void	flushcode (void)
{
  if (1 < pass &&
      (symerrstr == error ||
       deferrstr == error))
    {
      if (!gen)
        { if (pass <= 1) count_code (genptr - genbuffer); }

      genaddr += genptr - genbuffer;
    }

  genptr = genbuffer;
}

void	fputmw (FILE *fp, unsigned int word)
{
  if (putc (word >> 8, fp) == EOF || putc (word & 0xff, fp) == EOF)
    write_failure ();
}

void	gen_open (const char *filename)
{
  const char *base = strrchr (filename, '/');
  const char *dot;
  size_t length;
  char *buffer;
  int fd;

  if (code_length > 65535U || load_addr > 65535U || exe_addr > 65535U)
    size_failure ();
  written_length = 0;
  base = base ? base + 1 : filename;
  dot = strrchr (base, '.');
  length = (dot && dot != base) ? (size_t) (dot - filename) : strlen (filename);
  buffer = assembly_alloc (length + sizeof (".ex9"));
  memcpy (buffer, filename, length);
  strcpy (buffer + length, ".ex9");

  output_name = buffer;
  temporary_name = assembly_alloc (strlen (buffer) + sizeof (".tmp.XXXXXX"));
  strcpy (temporary_name, buffer);
  strcat (temporary_name, ".tmp.XXXXXX");
  if (atexit (gen_abort) != 0)
    { temporary_name = NULL; write_failure (); }
  fd = mkstemp (temporary_name);
  if (fd == -1)
    {
      fprintf (stderr, filerrstr, output_name, "writing");
      temporary_name = NULL;
      exit (1);
    }
  gen_file = fdopen (fd, "wb");
  if (gen_file == NULL)
    { close (fd); write_failure (); }

  fputmw (gen_file, load_addr);
  fputmw (gen_file, code_length);
}

void gen_close (void)
{
    if (err_count)
      { gen_abort (); return; }
    if (exe_addr > 65535U || written_length != code_length)
      size_failure ();
    fputmw (gen_file, exe_addr);
    {
      FILE *file = gen_file;
      gen_file = NULL;
      if (fclose (file) == EOF) write_failure ();
    }
    if (rename (temporary_name, output_name) != 0)
      {
        fprintf (stderr, "** Error -  Can't publish output file %s.\n", output_name);
        exit (1);
      }
    temporary_name = NULL;
}

void	dumpblock (void)
{

  if (!gen)
    {
      if (pass <= 1) count_code (nextaddr - genaddr);
      genaddr = nextaddr;
    }
  else
    while (genaddr < nextaddr)
      {
        if (written_length == 65535U)
          size_failure ();
        ++written_length;
	if (putc (0, gen_file) == EOF)
	  write_failure ();
	++genaddr;
      }
}

#include "memory.h"
/********************************
 *				*
 *   Assassin - 6809 assembler	*
 *				*
 *     Brian Windrim 15/10/89	*
 *				*
 *   macro.c - function module	*
 *				*
 ********************************/

#include <stdio.h>
#include <setjmp.h>
#include <string.h>
#include <ctype.h>
#include <stdlib.h>

#include "const.h"
#include "typedefs.h"
#include "err.h"
#include "globals.h"
#include "search.h"
#include "symbol.h"
#include "recog.h"

#include "macro.h"

static unsigned int expansion_depth;

static void macro_failure (int code, const char *fname, int lno)
{
  fprintf (stderr, err2frmstr, fname, lno, errtext [code]);
  exit (1);
}

/* Copy into a bounded buffer, always leaving room for the terminating NUL. */
static void append_text (char **dst, char *end, const char *src,
                         const char *fname, int lno)
{
  size_t length = strlen (src);
  if (length >= (size_t) (end - *dst))
    macro_failure (maclongerr, fname, lno);
  memcpy (*dst, src, length + 1);
  *dst += length;
}

static int directive_is (const char *ptr, const char *word)
{
  while (*word)
    if (toupper ((unsigned char) *ptr++) != *word++)
      return 0;
  return *ptr == NUL || isspace ((unsigned char) *ptr) || *ptr == ';';
}


void	def_macro (char *linebuffer, FILE *inp, const char *fname, int lno)
{
  static char	*ptr;
  static char	**param_ptr, **scan_ptr, **best,
		*param [MAX_MACRO_PARAMS] = {"?", "sym", "tail"};
/*  char	buffer [TEXT_BUFF_SIZE];*/
  Line_ptr	curr_line, new_line;
  Obj_ptr	new_mac;


  error = noerror;

  if (NULL == curr_name)
    {
      error = laberrstr;
      outline (linebuffer, fname, lno);
      return;
    }

  for (param_ptr = param + 3;
       param_ptr < param + MAX_MACRO_PARAMS;
       ++param_ptr)
    {
	  if (NULL == (*param_ptr = next_field ()))
	break;

      if (!check_name (*param_ptr))
	{
	  error = paraerrstr;
	  break;
	}
    }

  if (param_ptr >= param + MAX_MACRO_PARAMS)
  {
    error = nparerrstr;
    return;
  }

  new_mac = add_macro (strupper (curr_name), param_ptr - param, *block_ptr);
  if (error)
    macro_failure (error, fname, lno);
  curr_line = NULL;


/*if (debug) fprintf (stderr, curr_name);*/


  while (!error)
    {
      outline (linebuffer, fname, lno);

      if (inp == NULL || !fgets (linebuffer, TEXT_BUFF_SIZE, inp))
        macro_failure (macenderr, fname, lno);
      ++lno;
      if (strchr (linebuffer, '\n') == NULL &&
          strlen (linebuffer) == TEXT_BUFF_SIZE - 1 && fgetc (inp) != EOF)
        macro_failure (linelongerr, fname, lno);

      ptr = linebuffer;

      if (*ptr != ';' && !isspace ((unsigned char) *ptr))
	{
	  while (*ptr && !isspace (*ptr) && (*ptr != COLON))
	    ++ptr;
	  if (*ptr == COLON)
	    ++ptr;
	}

      skipspace (&ptr);

      if (*linebuffer != ';' && directive_is (ptr, "ENDM"))
	{
	  if (*linebuffer != ';' && !isspace (*linebuffer))
	    error = endmerrstr;

	  break;
	}

      if (*linebuffer != ';' && directive_is (ptr, "MACRO"))
	{
	  error = defmerrstr;
	  break;
	}


      /* process line for arguments */
      for (ptr = linebuffer;
	   *ptr;
	   ++ptr)
	{
	  if ('?' == *ptr)
	    {
                best = NULL;
                for (scan_ptr = param; scan_ptr < param_ptr; ++scan_ptr)
                  if (0 == strncmp (*scan_ptr, ptr + 1, strlen (*scan_ptr)) &&
                      (best == NULL || strlen (*scan_ptr) > strlen (*best)))
                    best = scan_ptr;
                if (best != NULL)
                  {
                    size_t length = strlen (*best);
                    *++ptr = '1' + (best - param);
                    memmove (ptr + 1, ptr + length, strlen (ptr + length) + 1);
                  }

	      if ('?' == *ptr)
		{
		  memmove (ptr, ptr + 1, strlen (ptr + 1) + 1);
		  error = paraerrstr;
		  --ptr;
		}
	    }
	}

      if (error)
        macro_failure (error, fname, lno);
      if (1 < pass)
        continue; /* Validate parameters on both passes; store lines only once. */

      new_line = (Line_ptr) assembly_alloc (sizeof (struct macline)
				      + strlen (linebuffer)
				     );
      if (new_line == NULL)
        macro_failure (memerrstr, fname, lno);
      new_line->next_line = NULL;

      if (NULL == curr_line)
	new_mac->var.mac.lines = new_line;
      else
	curr_line->next_line = new_line;

      curr_line = new_line;

      strcpy (new_line->text, linebuffer);

      error = noerror;
    }

  if (error)
    macro_failure (error, fname, lno);
}


Obj_ptr	get_macro (const char *name)
{
  return find_name_sym (name, strend (name), MACRO);
}


void	exp_macro (Obj_ptr macro, const char *fname, int lno)
{
  char	exp_buff [TEXT_BUFF_SIZE];
  char	param_buff [TEXT_BUFF_SIZE];
  char count_buff [16];
  char	**param_ptr, *param [MAX_MACRO_PARAMS];
  char	*src, *dst;
  Line_ptr line;
  int	param_count, param_num;
  int	save_list;

  if (expansion_depth >= MAX_MACRO_DEPTH)
    macro_failure (macdeptherr, fname, lno);
  ++expansion_depth;

  /* set list = exp_flag during macro expansion */
  save_list = list;
  if (list)
      list  = exp_flag;

  dst = param_buff;
  param_ptr = param;


  for (param_ptr = param + 3;
       param_ptr < (param + macro->var.mac.no_params);
       ++param_ptr)
    {
      if (NULL == (src = next_field ()))
        break;

      *param_ptr = dst;
      append_text (&dst, param_buff + sizeof (param_buff), src, fname, lno);
      ++dst;
    }

  param [0] = "?";
  param_count = param_ptr - param;
  snprintf (count_buff, sizeof (count_buff), "%d", param_count - 3);
  param [1] = count_buff;
  param [2] = dst;
  append_text (&dst, param_buff + sizeof (param_buff), addr_str, fname, lno);

  for (line = macro->var.mac.lines;
       NULL != line;
       line = line->next_line)
    {
      src = line->text;
      dst = exp_buff;

      while (*src)
	{
	  if ('?' == *src)
	    {
	      param_num = *++src - '1';


	      if (0 <= param_num && param_count > param_num)
		{
                  append_text (&dst, exp_buff + sizeof (exp_buff),
                               param [param_num], fname, lno);
		  ++src;
		}
	      else
		{
		  error = parsuperr;
		  break;
		}
	    }
	  else
	    {
              if (dst >= exp_buff + sizeof (exp_buff) - 1)
                macro_failure (maclongerr, fname, lno);
	      *dst++ = *src++;
	    }
	}

      *dst = NUL;

      if (error)
	outline (line->text, fname, lno);
      else
	parse (exp_buff, NULL, fname, lno); /* Todo: check these args */
    }

  /* restore list_flag */
  list = save_list;
  --expansion_depth;
}

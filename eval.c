/********************************
 *				*
 *   Assassin - 6809 assembler	*
 *				*
 *     Brian Windrim 6/11/88	*
 *				*
 *   eval.c - function module	*
 *				*
 ********************************/

#include <stdio.h>
#include <setjmp.h>
#include <ctype.h>
#include <limits.h>

#include "const.h"
#include "typedefs.h"
#include "err.h"
#include "globals.h"
#include "search.h"
#include "symbol.h"

#include "eval.h"


int eval_str (const char *str)
{
static	char	*cut;


  if (str == (cut = strend (str)))
    {
      error = miserrstr;
      return (0);
    }

  if (0 == setjmp (termbuf))
    {
      return (eval (str, cut));
    }
  else
    {
      return (0);
    }
}


static int expression_error (int code)
{
  error = code;
  longjmp (termbuf, 2);
  return 0;
}

static int checked_value (long long value)
{
  if (value < INT_MIN || value > INT_MAX)
    return expression_error (expovererr);
  return (int) value;
}

/* Check before accumulating: even a very long literal must not overflow. */
static unsigned int number (const char *start, const char *end,
                            unsigned int base, int digit_error,
                            unsigned int limit)
{
  unsigned int value = 0, digit;
  if (start == end)
    return expression_error (experrstr);
  for (; start < end; ++start)
    {
      if (*start >= '0' && *start <= '9') digit = *start - '0';
      else if (*start >= 'a' && *start <= 'f') digit = *start - 'a' + 10;
      else if (*start >= 'A' && *start <= 'F') digit = *start - 'A' + 10;
      else return expression_error (digit_error);
      if (digit >= base)
        return expression_error (digit_error);
      if (value > (limit - digit) / base)
        return expression_error (expovererr);
      value = value * base + digit;
    }
  return value;
}

int eval (const char *start, const char *end)
{
  const char *ptr, *cut = NULL;
  int paren, level, precedence, expect_operand;
  int left, right;
  long long factor;

  while (start < end && isspace ((unsigned char) *start)) ++start;
  while (start < end && isspace ((unsigned char) end[-1])) --end;
  if (start == end)
    return expression_error (experrstr);

  /* Select the rightmost lowest-precedence binary operator. Unary signs
     leave us expecting an operand, including after another binary operator. */
  paren = 0;
  level = 0;
  expect_operand = TRUE;
  for (ptr = start; ptr < end; ++ptr)
    {
      if (isspace ((unsigned char) *ptr)) continue;
      if (*ptr == '\'')
        {
          while (++ptr < end && *ptr != '\'')
            if (*ptr == '\\' && ptr + 1 < end) ++ptr;
          if (ptr == end) return expression_error (chrerrstr);
          expect_operand = FALSE;
          continue;
        }
      if (*ptr == '(') { ++paren; expect_operand = TRUE; continue; }
      if (*ptr == ')')
        {
          if (--paren < 0) return expression_error (experrstr);
          expect_operand = FALSE;
          continue;
        }
      if ((*ptr == '+' || *ptr == '-' || *ptr == '!') && expect_operand)
        continue;
      precedence = 0;
      switch (*ptr)
        {
          case '|': case '^': precedence = 5; break;
          case '&': precedence = 4; break;
          case '+': case '-': precedence = 3; break;
          case '*': case '/': case '%': precedence = 2; break;
          case '<': case '>':
            if (ptr + 1 == end || ptr[1] != *ptr)
              return expression_error (experrstr);
            precedence = 2;
            break;
        }
      if (precedence)
        {
          if (!paren && precedence >= level)
            { cut = ptr; level = precedence; }
          if (*ptr == '<' || *ptr == '>') ++ptr;
          expect_operand = TRUE;
        }
      else expect_operand = FALSE;
    }
  if (paren || expect_operand)
    return expression_error (experrstr);

  if (cut != NULL)
    {
      left = eval (start, cut);
      right = eval (cut + ((*cut == '<' || *cut == '>') ? 2 : 1), end);
      switch (*cut)
        {
          case '|': return left | right;
          case '^': return left ^ right;
          case '&': return left & right;
          case '+': return checked_value ((long long) left + right);
          case '-': return checked_value ((long long) left - right);
          case '*': return checked_value ((long long) left * right);
          case '/': case '%':
            if (!right) return expression_error (experrstr);
            if (left == INT_MIN && right == -1)
              return expression_error (expovererr);
            return *cut == '/' ? left / right : left % right;
          case '<': case '>':
            /* Preserve the dialect's four-bit count mask. Multiplication
               and division avoid undefined/implementation-defined shifts. */
            factor = 1LL << (right & 15);
            if (*cut == '<') return checked_value ((long long) left * factor);
            if (left >= 0) return (int) (left / factor);
            return (int) (-1 - (-(long long) left - 1) / factor);
        }
    }

  switch (*start)
    {
      case '(': if (end[-1] == ')') return eval (start + 1, end - 1);
                return expression_error (experrstr);
      case '!': return ~eval (start + 1, end);
      case '+': return eval (start + 1, end);
      case '-':
        ptr = start + 1;
        while (ptr < end && isspace ((unsigned char) *ptr)) ++ptr;
        /* Permit the magnitude of INT_MIN only as a negated literal. */
        if (ptr < end && (isdigit ((unsigned char) *ptr) || *ptr == '$' || *ptr == '@'))
          {
            unsigned int magnitude;
            unsigned int limit = (unsigned int) INT_MAX + 1U;
            if (*ptr == '$') magnitude = number (ptr + 1, end, 16, hexerrstr, limit);
            else if (*ptr == '@') magnitude = number (ptr + 1, end, 2, binerrstr, limit);
            else magnitude = number (ptr, end, 10, decerrstr, limit);
            return magnitude == limit ? INT_MIN : -(int) magnitude;
          }
        return checked_value (-(long long) eval (start + 1, end));
      case '$': return hex_conv (start + 1, end);
      case '@': return bin_conv (start + 1, end);
      case '\'': return chr_conv (start + 1, end);
      case '.': if (end - start == 1) return checked_value (genaddr);
    }
  if (isdigit ((unsigned char) *start)) return dec_conv (start, end);
  if (check_name (bound_str (start, end))) return symbol_val (start, end);
  return expression_error (experrstr);
}

int dec_conv (const char *start, const char *end)
{
  return (int) number (start, end, 10, decerrstr, INT_MAX);
}

int hex_conv (const char *start, const char *end)
{
  return (int) number (start, end, 16, hexerrstr, INT_MAX);
}

int bin_conv (const char *start, const char *end)
{
  return (int) number (start, end, 2, binerrstr, INT_MAX);
}

int	chr_conv (const char *start, const char *end)
{
  static int retval;
  static int count;
  static char ch;

  retval = 0;

  for (count = 0;
       count < 3 && start < end;
       ++count)
    {
      switch (ch = *start++)
	{
	  case '\\':switch (ch = *start++)
		      {
		  	case 'n':
		  	case 'N':ch = 10;
			         break;
			case 't':
		        case 'T':ch = 9;
			         break;
			case 'b':
		        case 'B':ch = 8;
			         break;
		        case 'r':
		        case 'R':ch = 13;
			         break;
			case 'f':
		        case 'F':ch = 12;
			         break;
		      }
		    break;

	  case '\'':if (0 == count)
		      {
		        error = chrerrstr;
			longjmp (termbuf, 6);
		      }
		    else
		      return (retval);
        }

      retval = (retval << 8) + ch;
    }
  error = chrerrstr;
  longjmp (termbuf, 6);

  return 0;  /* keeps compiler happy */
}

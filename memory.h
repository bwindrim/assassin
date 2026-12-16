#ifndef ASSASSIN_MEMORY_H
#define ASSASSIN_MEMORY_H
#include <stddef.h>
void *assembly_alloc(size_t size);
char *assembly_copy(const char *text);
void assembly_cleanup(void);
#endif

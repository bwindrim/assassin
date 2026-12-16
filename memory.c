#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "memory.h"

/* Ownership is independent of symbol links, which can share parent tails. */
struct allocation { void *data; struct allocation *next; };
static struct allocation *allocations;

void assembly_cleanup(void)
{
    while (allocations) {
        struct allocation *item = allocations;
        allocations = item->next;
        free(item->data);
        free(item);
    }
}

void *assembly_alloc(size_t size)
{
    struct allocation *item = malloc(sizeof *item);
    void *data = malloc(size);
    if (!item || !data) {
        free(item);
        free(data);
        fprintf(stderr, "** Error -  Out of memory.\n");
        exit(1);
    }
    item->data = data;
    item->next = allocations;
    allocations = item;
    return data;
}

char *assembly_copy(const char *text)
{
    char *copy;
    if (!text) return NULL;
    copy = assembly_alloc(strlen(text) + 1);
    strcpy(copy, text);
    return copy;
}

// ============================================================
// ORIGINAL SOFTWARE
//
// Creator: Randy Vickers
// Software Architect: Randy Vickers
// Copyright (c) 2026 Randy Vickers
//
// License: MIT (see the LICENSE file)
// PlainSight is distributed under the MIT License, permitting use,
// modification, redistribution, and commercial application, subject to
// preservation of the original copyright and license notices.
// ============================================================
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_ITEMS 100
#define DOUBLE(x) ((x) * 2)

/* One thing on the list. */
typedef struct item {
    char name[32];
    int count;
    struct item *next;
} item;

enum state { OPEN, CLOSED = 5 };

static item *first = NULL;

/* Adds a thing in front of the list. */
static int add(const char *name, int count)
{
    item *it = malloc(sizeof *it);
    if (it == NULL)
        return -1;
    strncpy(it->name, name, sizeof it->name - 1);
    it->count = count;
    it->next = first;
    first = it;
    return 0;
}

int total(void)
{
    int sum = 0;
    for (item *it = first; it; it = it->next)
        sum += it->count;
#ifdef VERBOSE
    printf("total %d\n", sum);
#endif
    return sum;
}

int main(int argc, char **argv)
{
    enum state now = OPEN;
    for (int i = 1; i < argc; i++) {
        if (add(argv[i], i) < 0) {
            fprintf(stderr, "no memory for %s\n", argv[i]);
            goto done;
        }
    }
    switch (now) {
    case OPEN:
        printf("%d things\n", total());
        break;
    default:
        puts("closed");
    }
done:
    while (first) {
        item *next = first->next;
        free(first);
        first = next;
    }
    return total() > MAX_ITEMS ? EXIT_FAILURE : EXIT_SUCCESS;
}

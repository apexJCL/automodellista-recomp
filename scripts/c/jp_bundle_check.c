/*
 * jp_bundle_check.c - the bundled tables against an ELF's (openspec change
 * am-jp-handling, task 5.5; scripts/test_jp_bundle.py).
 *
 *   jp_bundle_check SLPM_651.24        jp_tables_load, sha256 checked
 *   jp_bundle_check --any FILE.elf     jp_tables_parse, no hash (synthetic)
 *
 * Prints "same" when every word of struct jp_tables is the same bit for
 * bit, else "differ N FIELD[i]"; exit 0, or 1 when the file does not load.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "jp_tables.h"

int main(int argc, char **argv)
{
    static struct jp_tables t;
    char why[256] = "";
    int rc, n;

    if (argc == 3 && !strcmp(argv[1], "--any")) {
        FILE *f = fopen(argv[2], "rb");
        uint8_t *d;
        long len;
        if (!f || fseek(f, 0, SEEK_END) || (len = ftell(f)) < 0 || fseek(f, 0, SEEK_SET))
            return 1;
        d = malloc((size_t)len);
        if (!d || fread(d, 1, (size_t)len, f) != (size_t)len)
            return 1;
        fclose(f);
        rc = jp_tables_parse(d, (size_t)len, &t, why, sizeof why);
        free(d);
    } else if (argc == 2) {
        rc = jp_tables_load(argv[1], &t, why, sizeof why);
    } else {
        fprintf(stderr, "usage: jp_bundle_check [--any] FILE\n");
        return 2;
    }
    if (rc != JP_LOAD_OK) {
        fprintf(stderr, "%s\n", why);
        return 1;
    }
    n = jp_tables_diff(&jp_bundled, &t, why, sizeof why);
    if (n)
        printf("differ %d %s\n", n, why);
    else
        printf("same\n");
    return 0;
}

/*
 * jp_records_check.c - jp_records_file.c in a temp dir
 * (scripts/test_jp_records.py): a write and a read back, a write over an
 * existing file (the replace), the fallback to <path>.tmp when <path> is
 * missing (a crash before the first replace), and the files that are not
 * a records file. No game file. argv[1]: the dir.
 */
#include <stdio.h>
#include <string.h>

#include "jp_records_file.h"

static int s_checks, s_failed;
#define CHECK(c) do { s_checks++; if (!(c)) { s_failed++; \
    fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

#define MAGIC "AMJPREC1"
#define ML (sizeof MAGIC - 1)
#define N 2720u                     /* RankingWork's 0xAA0 bytes */

static void put(const char *path, const void *a, size_t na, const void *b, size_t nb)
{
    FILE *f = fopen(path, "wb");
    if (!f)
        return;
    fwrite(a, 1, na, f);
    if (b)
        fwrite(b, 1, nb, f);
    fclose(f);
}

int main(int argc, char **argv)
{
    static uint8_t a[N], b[N], got[N];
    char path[1024], tmp[1100];
    int from_tmp = -1;
    unsigned i;

    if (argc < 2)
        return 2;
    snprintf(path, sizeof path, "%s/jp_records", argv[1]);
    snprintf(tmp, sizeof tmp, "%s.tmp", path);
    for (i = 0; i < N; i++) {
        a[i] = (uint8_t)(i * 7 + 1);
        b[i] = (uint8_t)(i * 13 + 5);
    }

    /* Nothing yet. */
    memset(got, 0xEE, sizeof got);
    CHECK(jp_records_file_read(path, MAGIC, ML, got, N, &from_tmp) == JP_REC_MISSING);
    CHECK(got[0] == 0xEE && from_tmp == 0);

    /* A write, then a second over it: the read has the second, no .tmp left. */
    CHECK(jp_records_file_write(path, MAGIC, ML, a, N));
    CHECK(jp_records_file_read(path, MAGIC, ML, got, N, &from_tmp) == JP_REC_OK);
    CHECK(!memcmp(got, a, N) && from_tmp == 0);
    CHECK(jp_records_file_write(path, MAGIC, ML, b, N));
    CHECK(jp_records_file_read(path, MAGIC, ML, got, N, &from_tmp) == JP_REC_OK);
    CHECK(!memcmp(got, b, N) && from_tmp == 0);
    CHECK(fopen(tmp, "rb") == NULL);

    /* A crash before the first replace: no <path>, a whole .tmp. */
    remove(path);
    put(tmp, MAGIC, ML, a, N);
    CHECK(jp_records_file_read(path, MAGIC, ML, got, N, &from_tmp) == JP_REC_OK);
    CHECK(!memcmp(got, a, N) && from_tmp == 1);
    /* ... and the next write puts <path> back from it. */
    CHECK(jp_records_file_write(path, MAGIC, ML, b, N));
    CHECK(jp_records_file_read(path, MAGIC, ML, got, N, &from_tmp) == JP_REC_OK);
    CHECK(!memcmp(got, b, N) && from_tmp == 0);

    /* A .tmp cut short, no <path>: missing (the defaults), not a crash. */
    remove(path);
    put(tmp, MAGIC, ML, a, N / 2);
    memset(got, 0xEE, sizeof got);
    CHECK(jp_records_file_read(path, MAGIC, ML, got, N, &from_tmp) == JP_REC_MISSING);
    CHECK(got[0] == 0xEE && from_tmp == 0);

    /* <path> not a records file: bad, out untouched, and the .tmp is not
     * used over it. */
    put(path, "NOTRECS!", ML, a, N);
    put(tmp, MAGIC, ML, a, N);
    CHECK(jp_records_file_read(path, MAGIC, ML, got, N, &from_tmp) == JP_REC_BAD);
    CHECK(got[0] == 0xEE);
    put(path, MAGIC, ML, a, N - 1);
    CHECK(jp_records_file_read(path, MAGIC, ML, got, N, &from_tmp) == JP_REC_BAD);

    /* A dir that does not exist: the write fails, says so. */
    CHECK(!jp_records_file_write("/nonexistent-dir-jp/jp_records", MAGIC, ML, a, N));
    CHECK(jp_records_file_read(NULL, MAGIC, ML, got, N, NULL) == JP_REC_MISSING);

    remove(path);
    remove(tmp);
    printf("jp_records: %d checks, %d failed\n", s_checks, s_failed);
    return s_failed != 0;
}

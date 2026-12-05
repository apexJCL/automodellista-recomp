/*
 * jp_records_file.c - the JP records file on disk (jp_records_file.h).
 */
#include "jp_records_file.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#endif

#define PATH_MAX_ 1200

static int tmp_of(const char *path, char *tmp, size_t n)
{
    return (size_t)snprintf(tmp, n, "%s.tmp", path) < n;
}

/* <to> replaced by <from> in one step. Windows' rename refuses an existing
 * target, and a remove before it would leave no file at all if the game
 * died between the two. */
static int replace(const char *from, const char *to)
{
#ifdef _WIN32
    return MoveFileExA(from, to, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0;
#else
    return rename(from, to) == 0;
#endif
}

int jp_records_file_write(const char *path, const char *magic, size_t mlen,
                          const uint8_t *data, size_t n)
{
    char tmp[PATH_MAX_];
    FILE *f;
    int ok;

    if (!path || !magic || !data || !tmp_of(path, tmp, sizeof tmp))
        return 0;
    if ((f = fopen(tmp, "wb")) == NULL)
        return 0;
    ok = fwrite(magic, 1, mlen, f) == mlen && fwrite(data, 1, n, f) == n;
    ok &= fclose(f) == 0;
    return ok && replace(tmp, path);
}

/* JP_REC_MISSING when path does not open. */
static int read_one(const char *path, const char *magic, size_t mlen, uint8_t *out, size_t n)
{
    char head[64];
    uint8_t *buf;
    FILE *f;
    int ok;

    if (mlen > sizeof head || (f = fopen(path, "rb")) == NULL)
        return JP_REC_MISSING;
    if ((buf = malloc(n ? n : 1)) == NULL) {
        fclose(f);
        return JP_REC_BAD;
    }
    ok = fread(head, 1, mlen, f) == mlen && !memcmp(head, magic, mlen) &&
         fread(buf, 1, n, f) == n;
    fclose(f);
    if (ok)
        memcpy(out, buf, n);
    free(buf);
    return ok ? JP_REC_OK : JP_REC_BAD;
}

int jp_records_file_read(const char *path, const char *magic, size_t mlen, uint8_t *out,
                         size_t n, int *from_tmp)
{
    char tmp[PATH_MAX_];
    int st;

    if (from_tmp)
        *from_tmp = 0;
    if (!path || !magic || !out)
        return JP_REC_MISSING;
    st = read_one(path, magic, mlen, out, n);
    if (st != JP_REC_MISSING || !tmp_of(path, tmp, sizeof tmp))
        return st;
    st = read_one(tmp, magic, mlen, out, n);
    if (st == JP_REC_OK && from_tmp)
        *from_tmp = 1;
    /* A short or foreign .tmp is a write cut off: no file, the defaults. */
    return st == JP_REC_OK ? JP_REC_OK : JP_REC_MISSING;
}

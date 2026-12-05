/*
 * jp_records_file.h - the JP records file's bytes on disk (openspec change
 * am-jp-handling, task 5.2, design D9.3): a tag, then the rankings table.
 *
 * The write goes to <path>.tmp, then replaces <path> in one step
 * (MoveFileExA with MOVEFILE_REPLACE_EXISTING on Windows, rename
 * elsewhere), so a crash leaves the old file or the new one, never none.
 * The read falls back to <path>.tmp when <path> is missing: the only way
 * that happens is a crash before the first replace, and the .tmp then
 * holds a set the player made.
 *
 * Pure: no mod API, so scripts/c/jp_records_check.c tests it on a temp
 * dir. jp_mod.c logs.
 */
#ifndef JP_RECORDS_FILE_H
#define JP_RECORDS_FILE_H

#include <stddef.h>
#include <stdint.h>

enum {
    JP_REC_OK = 0,          /* read: out holds the set */
    JP_REC_MISSING = 1,     /* neither <path> nor <path>.tmp */
    JP_REC_BAD = 2,         /* the file is not one: the wrong tag or short */
};

/* Write magic (mlen bytes) then n bytes of data. Returns 1 on success. */
int jp_records_file_write(const char *path, const char *magic, size_t mlen,
                          const uint8_t *data, size_t n);

/* Read n bytes after magic into out (untouched unless JP_REC_OK). from_tmp
 * (may be NULL) is set when the set came from <path>.tmp. */
int jp_records_file_read(const char *path, const char *magic, size_t mlen, uint8_t *out,
                         size_t n, int *from_tmp);

#endif /* JP_RECORDS_FILE_H */

/*
 * jp_sha256.h - SHA-256 of a buffer, for the jp_handling mod's check of a
 * JP ELF it compares the bundled tables with (openspec change
 * am-jp-handling, design D7).
 */
#ifndef JP_SHA256_H
#define JP_SHA256_H

#include <stddef.h>
#include <stdint.h>

/* out: the 32-byte digest of data[0..n). */
void jp_sha256(const void *data, size_t n, uint8_t out[32]);

#endif

/*
 * jp_tables.c - read the JP handling tables out of SLPM_651.24 (jp_tables.h;
 * design D7). The ELF keeps its section and symbol tables, so every table
 * is found by name; the one unnamed constant (friction_circle_control's
 * scales, the compiler's local "@610") is found at its address, which the
 * hash check pins, and checked against its symbol.
 */
#include "jp_tables.h"
#include "jp_car_fields.h"
#include "jp_sha256.h"

#include <stdarg.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define AXLE_SCALE_VA 0x0039E7B0u
#define ALPHA_GEAR_VA 0x004097F0u
#define STATUS_SIZE   912u

_Static_assert(JP_CAR_FIELDS <= JP_CAR_WORDS, "jp_car_fields.h outgrew JP_CAR_WORDS");

struct elf {
    const uint8_t *d;
    size_t n;
    uint32_t shoff, shnum, symoff, symn, stroff, strn;
};

static uint32_t u16(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8; }
static uint32_t u32(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static int failk(int kind, char *why, size_t whyn, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    if (why && whyn)
        vsnprintf(why, whyn, fmt, ap);
    va_end(ap);
    return kind;
}
#define fail(why, whyn, ...) failk(JP_LOAD_BAD, why, whyn, __VA_ARGS__)

static int elf_open(struct elf *e, const uint8_t *d, size_t n)
{
    uint32_t i;

    memset(e, 0, sizeof *e);
    e->d = d;
    e->n = n;
    if (n < 0x34 || memcmp(d, "\x7f" "ELF", 4) || d[4] != 1 || d[5] != 1)
        return -1;
    e->shoff = u32(d + 0x20);
    e->shnum = u16(d + 0x30);
    if ((uint64_t)e->shoff + 40u * e->shnum > n)
        return -1;
    for (i = 0; i < e->shnum; i++) {
        const uint8_t *s = d + e->shoff + 40u * i;
        if (u32(s + 4) == 2) {   /* SHT_SYMTAB */
            uint32_t link = u32(s + 24);
            const uint8_t *st;
            if (link >= e->shnum)
                return -1;
            st = d + e->shoff + 40u * link;
            e->symoff = u32(s + 16);
            e->symn = u32(s + 20) / 16u;
            e->stroff = u32(st + 16);
            e->strn = u32(st + 20);
            if ((uint64_t)e->symoff + 16u * e->symn > n || (uint64_t)e->stroff + e->strn > n)
                return -1;
            return 0;
        }
    }
    return -1;
}

/* The bytes at guest address va, len of them inside one loaded section. */
static const uint8_t *elf_at(const struct elf *e, uint32_t va, uint32_t len)
{
    uint32_t i;

    for (i = 0; i < e->shnum; i++) {
        const uint8_t *s = e->d + e->shoff + 40u * i;
        uint32_t type = u32(s + 4), addr = u32(s + 12), off = u32(s + 16), size = u32(s + 20);
        if (type == 8 || !addr)   /* SHT_NOBITS, or not loaded */
            continue;
        if (va >= addr && (uint64_t)va + len <= (uint64_t)addr + size &&
            (uint64_t)off + (va - addr) + len <= e->n)
            return e->d + off + (va - addr);
    }
    return NULL;
}

/* The object symbol name's address and size; 0 when absent. */
static uint32_t elf_sym(const struct elf *e, const char *name, uint32_t *size)
{
    uint32_t i;
    size_t ln = strlen(name);

    for (i = 0; i < e->symn; i++) {
        const uint8_t *s = e->d + e->symoff + 16u * i;
        uint32_t nm = u32(s);
        if ((s[12] & 0xF) != 1 || nm + ln + 1 > e->strn)   /* STT_OBJECT */
            continue;
        if (!memcmp(e->d + e->stroff + nm, name, ln + 1)) {
            if (size)
                *size = u32(s + 8);
            return u32(s + 4);
        }
    }
    return 0;
}

/* Whether an object symbol name sits at va with size bytes. */
static int elf_sym_at(const struct elf *e, const char *name, uint32_t va, uint32_t size)
{
    uint32_t i;
    size_t ln = strlen(name);

    for (i = 0; i < e->symn; i++) {
        const uint8_t *s = e->d + e->symoff + 16u * i;
        uint32_t nm = u32(s);
        if (u32(s + 4) != va || u32(s + 8) != size || nm + ln + 1 > e->strn)
            continue;
        if (!memcmp(e->d + e->stroff + nm, name, ln + 1))
            return 1;
    }
    return 0;
}

/* Whether an object symbol "*_status" of size bytes sits at va. */
static int elf_status_at(const struct elf *e, uint32_t va, uint32_t size)
{
    uint32_t i;

    for (i = 0; i < e->symn; i++) {
        const uint8_t *s = e->d + e->symoff + 16u * i;
        uint32_t nm = u32(s);
        const char *name, *z;
        size_t ln;
        if ((s[12] & 0xF) != 1 || u32(s + 4) != va || u32(s + 8) != size || nm >= e->strn)
            continue;
        name = (const char *)e->d + e->stroff + nm;
        /* memchr, not strnlen: glibc hides strnlen under plain -std=c11. */
        z = memchr(name, 0, e->strn - nm);
        ln = z ? (size_t)(z - name) : e->strn - nm;
        if (ln >= 7 && ln < e->strn - nm && !memcmp(name + ln - 7, "_status", 7))
            return 1;
    }
    return 0;
}

int jp_car_fields(void)
{
    return JP_CAR_FIELDS;
}

void jp_car_field(int i, unsigned *car, unsigned *off)
{
    *car = k_jp_car_fields[i].car;
    *off = k_jp_car_fields[i].off;
}

static float f32(const uint8_t *p)
{
    uint32_t v = u32(p);
    float f;
    memcpy(&f, &v, sizeof f);
    return f;
}

/* The table name at its expected size, or NULL with why filled. */
static const uint8_t *table(const struct elf *e, const char *name, uint32_t want,
                            char *why, size_t whyn)
{
    uint32_t size = 0, va = elf_sym(e, name, &size);
    const uint8_t *p;

    if (!va) {
        fail(why, whyn, "no symbol %s", name);
        return NULL;
    }
    if (size != want) {
        fail(why, whyn, "%s is %u bytes, not %u", name, size, want);
        return NULL;
    }
    p = elf_at(e, va, size);
    if (!p)
        fail(why, whyn, "%s at 0x%X is outside the file", name, va);
    return p;
}

/* traction_control's tables: name is four pointers, one per tyre grade,
 * each at JP_AXLE_ROWS pairs of floats (a 40-byte object). 0, or
 * JP_LOAD_BAD with why filled. */
static int pairs_by_grade(const struct elf *e, const char *name,
                          float out[JP_GRADES][JP_AXLE_ROWS][2], char *why, size_t whyn)
{
    const uint8_t *p = table(e, name, 4u * JP_GRADES, why, whyn), *q;
    int g, k;

    if (!p)
        return JP_LOAD_BAD;
    for (g = 0; g < JP_GRADES; g++) {
        if (!(q = elf_at(e, u32(p + 4 * g), 8u * JP_AXLE_ROWS)))
            return fail(why, whyn, "%s[%d] points outside the file", name, g);
        for (k = 0; k < JP_AXLE_ROWS; k++) {
            out[g][k][0] = f32(q + 8 * k);
            out[g][k][1] = f32(q + 8 * k + 4);
        }
    }
    return 0;
}

int jp_tables_parse(const uint8_t *d, size_t n, struct jp_tables *t, char *why, size_t whyn)
{
    struct elf e;
    const uint8_t *p, *q;
    int g, s, k;

    memset(t, 0, sizeof *t);
    if (elf_open(&e, d, n))
        return fail(why, whyn, "not a 32-bit little-endian ELF with a symbol table");

    if (!(p = table(&e, "tire_grip_spec", 4u * JP_GRADES, why, whyn)))
        return JP_LOAD_BAD;
    for (g = 0; g < JP_GRADES; g++)
        t->grip_spec[g] = f32(p + 4 * g);

    /* Four pointers, one per grade, at a 20-float row each. */
    if (!(p = table(&e, "tire_stage_adjust_tbl", 4u * JP_GRADES, why, whyn)))
        return JP_LOAD_BAD;
    for (g = 0; g < JP_GRADES; g++) {
        if (!(q = elf_at(&e, u32(p + 4 * g), 4u * JP_STAGES)))
            return fail(why, whyn, "tire_stage_adjust_tbl[%d] points outside the file", g);
        for (s = 0; s < JP_STAGES; s++)
            t->stage_adjust[g][s] = f32(q + 4 * s);
    }

    /* The compiler named it "@610", a name other units reuse: take it at
     * its address and check the symbol there. */
    if (!elf_sym_at(&e, "@610", AXLE_SCALE_VA, 8u * JP_AXLE_ROWS))
        return fail(why, whyn, "no @610 at 0x%X: not SLPM_651.24's layout", AXLE_SCALE_VA);
    if (!(p = elf_at(&e, AXLE_SCALE_VA, 8u * JP_AXLE_ROWS)))
        return fail(why, whyn, "friction_circle_control's scales are outside the file");
    for (k = 0; k < JP_AXLE_ROWS; k++) {
        t->axle_scale[k][0] = f32(p + 8 * k);
        t->axle_scale[k][1] = f32(p + 8 * k + 4);
    }

    /* 20 rows of {surfaces, ?, ground effect rows, ?}; 40-byte rows. */
    if (!(p = table(&e, "stgae_material_data", 16u * JP_STAGES, why, whyn)))
        return JP_LOAD_BAD;
    for (s = 0; s < JP_STAGES; s++) {
        uint32_t ns = u32(p + 16 * s), rows = u32(p + 16 * s + 8), nr;
        if (ns > JP_MAT_MAX)
            return fail(why, whyn, "stage %d has %u surfaces", s, ns);
        if (!(q = elf_at(&e, rows, 40u * ns)))
            return fail(why, whyn, "stage %d's surfaces are outside the file", s);
        /* The rows past the count that the file holds (see jp_tables.h). */
        for (nr = ns; nr < JP_MAT_MAX && elf_at(&e, rows, 40u * (nr + 1)); nr++)
            ;
        t->stage[s].n = ns;
        t->stage[s].rows = nr;
        for (k = 0; k < (int)nr; k++) {
            t->stage[s].grip[k] = f32(q + 40 * k + 0x18);
            t->stage[s].roll[k] = f32(q + 40 * k + 0x1C);
            t->stage[s].shake[k] = f32(q + 40 * k + 0x0C);
        }
    }

    if (!(p = table(&e, "tire_side_force_param", 8u * JP_GRADES, why, whyn)))
        return JP_LOAD_BAD;
    for (g = 0; g < JP_GRADES; g++) {
        t->side_force[g][0] = f32(p + 8 * g);
        t->side_force[g][1] = f32(p + 8 * g + 4);
    }

    /* Another compiler name ("@3059"): taken at its address, as @610. */
    if (!elf_sym_at(&e, "@3059", ALPHA_GEAR_VA, 4u * JP_GEARS))
        return fail(why, whyn, "no @3059 at 0x%X: not SLPM_651.24's layout", ALPHA_GEAR_VA);
    if (!(p = elf_at(&e, ALPHA_GEAR_VA, 4u * JP_GEARS)))
        return fail(why, whyn, "get_alpha_vec's table is outside the file");
    for (k = 0; k < JP_GEARS; k++)
        t->alpha_gear[k] = f32(p + 4 * k);

    /* A pointer per tyre grade, each at five rows of a front and a rear. */
    if (pairs_by_grade(&e, "drive_friction_tbl", t->drive_friction, why, whyn) ||
        pairs_by_grade(&e, "drive_adjust_limit_param", t->drive_limit, why, whyn))
        return JP_LOAD_BAD;

    if (!(p = table(&e, "brake_pad_spec_tbl", 4u * JP_PADS, why, whyn)))
        return JP_LOAD_BAD;
    for (k = 0; k < JP_PADS; k++)
        t->brake_pad[k] = f32(p + 4 * k);
    if (!(p = table(&e, "engine_spec_tbl", 4u * JP_ENGINES, why, whyn)))
        return JP_LOAD_BAD;
    for (k = 0; k < JP_ENGINES; k++)
        t->engine_spec[k] = f32(p + 4 * k);
    if (!(p = table(&e, "cpu_spec_tbl", 4u * JP_CPU_SPECS, why, whyn)))
        return JP_LOAD_BAD;
    for (k = 0; k < JP_CPU_SPECS; k++)
        t->cpu_spec[k] = f32(p + 4 * k);

    {
        static const char *const names[JP_STEER_TABLES] = {
            "ff_steer_max_deg_tbl", "fr_steer_max_deg_tbl", "drive_4_steer_max_deg_tbl",
            "gtforce_ff_max_deg_tbl", "gtforce_fr_max_deg_tbl", "gtforce_4d_max_deg_tbl",
        };
        for (g = 0; g < JP_STEER_TABLES; g++) {
            if (!(p = table(&e, names[g], 8u * JP_STEER_ROWS, why, whyn)))
                return JP_LOAD_BAD;
            for (k = 0; k < 2 * JP_STEER_ROWS; k++)
                t->steer_max[g][k] = f32(p + 4 * k);
        }
    }
    if (!(p = table(&e, "tire_sat_spec", 4u * JP_GRADES, why, whyn)))
        return JP_LOAD_BAD;
    for (g = 0; g < JP_GRADES; g++)
        t->sat_spec[g] = f32(p + 4 * g);
    if (!(p = table(&e, "sus_eff_center_grav_tbl", 4u * JP_DAMPERS, why, whyn)))
        return JP_LOAD_BAD;
    for (k = 0; k < JP_DAMPERS; k++)
        t->sus_eff[k] = f32(p + 4 * k);

    /* Each car's words, through car_status_tbl (task 2.3): the index is
     * the car id on every disc, the entry a 912-byte *_status struct. */
    if (!(p = table(&e, "car_status_tbl", 4u * JP_CAR_IDS, why, whyn)))
        return JP_LOAD_BAD;
    for (k = 0; k < JP_CAR_FIELDS; k++) {
        uint32_t car = k_jp_car_fields[k].car, off = k_jp_car_fields[k].off;
        uint32_t st = car < JP_CAR_IDS ? u32(p + 4 * car) : 0;
        if (!st || !elf_status_at(&e, st, STATUS_SIZE) || off + 4u > STATUS_SIZE ||
            !(q = elf_at(&e, st + off, 4)))
            return fail(why, whyn, "car_status_tbl[%u] is not a car's status", car);
        t->car_word[k] = u32(q);
    }
    return JP_LOAD_OK;
}

/* Each field of struct jp_tables as words: the bundle, the ELF and the
 * diff all walk the same list. */
static const struct {
    const char *name;
    size_t off, words;
} k_fields[] = {
#define F(m) { #m, offsetof(struct jp_tables, m), sizeof(((struct jp_tables *)0)->m) / 4u }
    F(grip_spec), F(stage_adjust), F(axle_scale), F(stage), F(side_force), F(alpha_gear),
    F(drive_friction), F(drive_limit), F(brake_pad), F(engine_spec), F(cpu_spec),
    F(steer_max), F(sat_spec), F(sus_eff), F(car_word),
#undef F
};

_Static_assert(sizeof(struct jp_tables) % 4u == 0, "struct jp_tables is not whole words");

int jp_tables_diff(const struct jp_tables *a, const struct jp_tables *b, char *why, size_t whyn)
{
    const uint8_t *pa = (const uint8_t *)a, *pb = (const uint8_t *)b;
    size_t f, i, total = 0;
    int n = 0;

    for (f = 0; f < sizeof k_fields / sizeof k_fields[0]; f++) {
        total += k_fields[f].words;
        for (i = 0; i < k_fields[f].words; i++) {
            size_t o = k_fields[f].off + 4u * i;
            if (!memcmp(pa + o, pb + o, 4))
                continue;
            if (!n++ && why && whyn)
                snprintf(why, whyn, "%s[%zu]", k_fields[f].name, i);
        }
    }
    /* A field added to struct jp_tables but not to k_fields. */
    if (4u * total != sizeof(struct jp_tables) && why && whyn)
        snprintf(why, whyn, "k_fields misses a field of struct jp_tables");
    return 4u * total != sizeof(struct jp_tables) ? -1 : n;
}

int jp_tables_load(const char *path, struct jp_tables *t, char *why, size_t whyn)
{
    FILE *f = fopen(path, "rb");
    uint8_t *d, sum[32];
    char hex[65];
    long n;
    int i, rc;

    if (!f)
        return failk(JP_LOAD_MISSING, why, whyn, "%s: not found", path);
    if (fseek(f, 0, SEEK_END) || (n = ftell(f)) < 0 || fseek(f, 0, SEEK_SET)) {
        fclose(f);
        return fail(why, whyn, "%s: cannot read", path);
    }
    if ((unsigned long)n != JP_ELF_SIZE) {
        fclose(f);
        return failk(JP_LOAD_WRONG, why, whyn, "%s: %ld bytes, not SLPM_651.24 (%u)", path, n,
                     JP_ELF_SIZE);
    }
    d = (uint8_t *)malloc((size_t)n);
    if (!d || fread(d, 1, (size_t)n, f) != (size_t)n) {
        free(d);
        fclose(f);
        return fail(why, whyn, "%s: cannot read", path);
    }
    fclose(f);
    jp_sha256(d, (size_t)n, sum);
    for (i = 0; i < 32; i++)
        snprintf(hex + 2 * i, 3, "%02x", sum[i]);
    if (strcmp(hex, JP_ELF_SHA256)) {
        free(d);
        return failk(JP_LOAD_WRONG, why, whyn, "%s: sha256 %.16s..., not SLPM_651.24's", path,
                     hex);
    }
    rc = jp_tables_parse(d, (size_t)n, t, why, whyn);
    free(d);
    return rc;
}

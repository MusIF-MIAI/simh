/* Experimental Linux x86-64 backend for straight-line Alpha integer code. */
#include "alpha_jit.h"
#include "alpha_ev5_defs.h"

t_bool alpha_jit_enabled;
t_uint64 alpha_jit_instructions;
static t_uint64 translations;

#if defined(__linux__) && defined(__x86_64__) && !defined(__ILP32__)
#define ALPHA_JIT_NATIVE
#include <sys/mman.h>
#include <unistd.h>

#define BLOCK_WORDS 16
#define CACHE_SLOTS 4096
#define COMPILE_VISITS 8

typedef struct {
    t_uint64 pa;
    t_uint64 candidate_pa;
    uint32 visits;
    uint32 replacements;
    uint32 count;
    uint32 checked;
    uint32 words[BLOCK_WORDS];
} JIT_BLOCK;

static JIT_BLOCK cache[CACHE_SLOTS];
static uint8 *arena;
static size_t page_size;

static void disable_jit (void)
{
    if (arena)
        munmap (arena, CACHE_SLOTS * page_size);
    arena = NULL;
    memset (cache, 0, sizeof (cache));
    alpha_jit_enabled = FALSE;
}

/* Linux SysV ABI: RDI points to the guest register file, RAX is scratch.
   Encode a 64-bit instruction with RAX and [RDI + reg * 8]. */
static uint8 *register_operand (uint8 *out, uint8 opcode, uint32 reg)
{
    uint32 offset = reg * 8;
    *out++ = 0x48;
    *out++ = opcode;
    *out++ = 0x87;
    memcpy (out, &offset, sizeof (offset));
    return out + sizeof (offset);
}

/* Emit at most 21 bytes. NULL ends the block before this instruction. */
static uint8 *emit_integer (uint8 *out, uint32 word)
{
    uint32 op = I_GETOP (word);
    uint32 src = I_GETRA (word), dst = I_GETRC (word);
    uint32 imm = I_GETLIT8 (word);
    t_bool immediate = (word & I_ILIT) != 0;
    uint8 opcode, group;

    if (op == OP_LDA || op == OP_LDAH) {
        src = I_GETRB (word);
        dst = I_GETRA (word);
        imm = (uint32) SEXT_MDSP (I_GETMDSP (word));
        if (op == OP_LDAH)
            imm <<= 16;
        immediate = TRUE;
        group = 0;
        opcode = 0x03;
    } else if (op == OP_IALU) {
        switch (I_GETIFNC (word)) {
        case 0x20: group = 0; opcode = 0x03; break; /* ADDQ */
        case 0x29: group = 5; opcode = 0x2b; break; /* SUBQ */
        default: return NULL;
        }
    } else if (op == OP_ILOG) {
        switch (I_GETIFNC (word)) {
        case 0x00: group = 4; opcode = 0x23; break; /* AND */
        case 0x20: group = 1; opcode = 0x0b; break; /* BIS */
        case 0x40: group = 6; opcode = 0x33; break; /* XOR */
        default: return NULL;
        }
    } else
        return NULL;

    if (dst == 31)
        return out;
    out = register_operand (out, 0x8b, src); /* MOV RAX, [src] */
    if (immediate) {
        *out++ = 0x48;
        *out++ = 0x81;
        *out++ = (uint8)(0xc0 | (group << 3));
        memcpy (out, &imm, sizeof (imm));
        out += sizeof (imm);
    } else
        out = register_operand (out, opcode, I_GETRB (word));
    return register_operand (out, 0x89, dst); /* MOV [dst], RAX */
}
#endif

t_stat alpha_set_jit (UNIT *uptr, int32 enable, CONST char *cptr, void *desc)
{
    if (cptr && *cptr)
        return SCPE_ARG;
#ifdef ALPHA_JIT_NATIVE
    if (!enable) {
        disable_jit ();
        return SCPE_OK;
    }
    if (!arena) {
        long size = sysconf (_SC_PAGESIZE);
        if (size < 5 + BLOCK_WORDS * 21)
            return SCPE_NOFNC;
        page_size = (size_t)size;
        arena = mmap (NULL, CACHE_SLOTS * page_size, PROT_NONE,
            MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (arena == MAP_FAILED) {
            arena = NULL;
            return SCPE_MEM;
        }
        alpha_jit_instructions = 0;
        translations = 0;
    }
    alpha_jit_enabled = TRUE;
#else
    if (enable)
        return sim_messagef (SCPE_NOFNC, "Alpha JIT requires Linux x86-64\n");
#endif
    return SCPE_OK;
}

t_stat alpha_show_jit (FILE *st, UNIT *uptr, int32 val, CONST void *desc)
{
    fprintf (st, "JIT %s, %llu guest instructions executed natively, %llu blocks compiled",
        alpha_jit_enabled ? "enabled" : "disabled",
        (unsigned long long)alpha_jit_instructions, (unsigned long long)translations);
    return SCPE_OK;
}

uint32 alpha_jit_run (t_uint64 pa, const t_uint64 *memory, t_uint64 capacity,
    t_uint64 *regs, uint32 budget, uint32 *last_ir)
{
#ifdef ALPHA_JIT_NATIVE
    uint32 slot = (uint32)((pa >> 2) ^ (pa >> VA_N_OFF)) % CACHE_SLOTS;
    JIT_BLOCK *block = &cache[slot];
    uint8 *code = arena + slot * page_size;
    const uint8 *bytes = (const uint8 *)memory + pa;
    uint32 n = block->count;

    if (!block->checked || block->pa != pa) {
        /* Keep the resident translation while a colliding address warms up.
           Raise the admission cost in slots that repeatedly replace code. */
        if (!block->visits || block->candidate_pa != pa) {
            block->candidate_pa = pa;
            block->visits = 1;
            return 0;
        }
        if (++block->visits < (COMPILE_VISITS << block->replacements))
            return 0;
        if (block->count && block->replacements < 6)
            block->replacements++;
        block->pa = pa;
        block->visits = 0;
        block->checked = 0;
    }
    /* Revalidate against live RAM on every entry, including after DMA,
       a console deposit, a remap, or a switch to a smaller RAM size. */
    if (!block->checked || block->checked * 4 > capacity - pa ||
        memcmp (block->words, bytes, block->checked * 4) != 0) {
        uint8 staging[4 + BLOCK_WORDS * 21 + 1] = {0xf3, 0x0f, 0x1e, 0xfa}; /* ENDBR64 */
        uint8 *out = staging + 4;
        uint32 limit = (VA_PAGSIZE - VA_GETOFF (pa)) / 4;
        block->count = 0;
        block->checked = 0;
        for (n = 0; n < BLOCK_WORDS && n < limit && (n + 1) * 4 <= capacity - pa; ++n) {
            uint8 *next;
            uint32 word = alpha_ram_read_longword (memory, pa + n * 4);
            block->words[n] = word;
            block->checked = n + 1;
            next = emit_integer (out, word);
            if (!next)
                break;
            out = next;
        }
        if (n < 2)
            return 0;
        block->checked = n; /* The following opcode cannot affect this block. */
        *out++ = 0xc3; /* RET */
        if (mprotect (code, page_size, PROT_READ | PROT_WRITE) == 0) {
            memcpy (code, staging, (size_t)(out - staging));
            if (mprotect (code, page_size, PROT_READ | PROT_EXEC) == 0)
                block->count = n;
        }
        if (!block->count) {
            disable_jit ();
            sim_printf ("Alpha JIT disabled: could not protect code page\n");
            return 0;
        }
        translations++;
    }
    if (!n || n > budget)
        return 0;
    ((void (*)(t_uint64 *))code) (regs);
    *last_ir = block->words[n - 1];
    alpha_jit_instructions += n;
    return n;
#else
    return 0;
#endif
}

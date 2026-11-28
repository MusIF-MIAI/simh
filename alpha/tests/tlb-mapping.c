/* From the SIMH root on Linux:
 * cc -I. -Ialpha -DUSE_INT64 -DUSE_ADDR64 -ffunction-sections -fdata-sections \
 *    alpha/tests/tlb-mapping.c alpha/alpha_ev5_tlb.c -Wl,--gc-sections -o /tmp/tlb-mapping
 */
#include "alpha_defs.h"
#include "alpha_ev5_defs.h"
#include <assert.h>

jmp_buf save_env;
uint32 cpu_model;
/* The linked TLB module only uses SIMH logging on diagnostic paths. */
void sim_printf (const char *fmt, ...)
{
    va_list args;
    va_start (args, fmt);
    vfprintf (stderr, fmt, args);
    va_end (args);
}

int Fprintf (FILE *stream, const char *fmt, ...)
{
    va_list args;
    int count;
    va_start (args, fmt);
    count = vfprintf (stream, fmt, args);
    va_end (args);
    return count;
}
extern t_stat tlb_reset (DEVICE *);

static void check_mapping (TLBENT *(*load)(uint32, t_uint64),
    TLBENT *(*lookup)(uint32), void (*set_asn)(uint32), uint32 side)
{
    uint32 vpn = 0x42;
    t_uint64 pte = ((t_uint64) 0x182 << PTE_V_PFN) | PTE_V | PTE_KRE |
        (1u << PTE_V_GH);
    TLBENT *entry;

    tlb_reset (NULL);
    set_asn (3);
    load (0x100, pte);
    entry = load (vpn, pte);
    assert (TLB_PHYS_ADDR (entry, (t_uint64)vpn << VA_N_OFF) ==
        ((t_uint64)0x182 << VA_N_OFF));
    assert (lookup (0x40)->pfn == 0x180);
    assert (lookup (0x47)->pfn == 0x187);
    set_asn (4);
    assert (lookup (vpn) == NULL);
    load (vpn, pte);
    tlb_is ((t_uint64)0x44 << VA_N_OFF, side);
    assert (lookup (vpn) == NULL);
    set_asn (3);
    assert (lookup (vpn) != NULL);
    tlb_is ((t_uint64)vpn << VA_N_OFF, side);
    assert (lookup (vpn) == NULL);
    assert (lookup (0x100) != NULL);
}

int main (void)
{
    cpu_model = ALPHA_MODEL_MIKASA_4_266;
    assert (alpha_sp43_address (0xFFFFFCFF12345678ULL) == 0x312345678ULL);
    cpu_model = ALPHA_MODEL_500AU;
    assert (alpha_sp43_address (0xFFFFFCFF12345678ULL) == 0xFF12345678ULL);
    check_mapping (itlb_load, itlb_lookup, itlb_set_asn, TLB_CI);
    check_mapping (dtlb_load, dtlb_lookup, dtlb_set_asn, TLB_CD);
    return 0;
}

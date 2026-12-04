#ifndef SIM_ALPHA_JIT_H
#define SIM_ALPHA_JIT_H

#include "alpha_defs.h"

extern t_bool alpha_jit_enabled;
extern t_uint64 alpha_jit_instructions;
t_stat alpha_set_jit (UNIT *uptr, int32 enable, CONST char *cptr, void *desc);
t_stat alpha_show_jit (FILE *st, UNIT *uptr, int32 val, CONST void *desc);
uint32 alpha_jit_run (t_uint64 pa, const t_uint64 *memory, t_uint64 capacity,
    t_uint64 *regs, uint32 budget, uint32 *last_ir);

#endif

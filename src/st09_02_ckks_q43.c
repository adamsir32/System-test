#include "app_support.h"
#include "q43_stream.h"
#include <stdlib.h>
#include <string.h>

static const struct q43_command *commands;
static uint32_t count;
static int issue(void) {
  for (uint32_t i = 0; i < count; ++i) {
    register uintptr_t a __asm__("x10") = commands[i].line;
    register uintptr_t b __asm__("x11") = commands[i].count;
#define Q43_WORD(w) __asm__ volatile(".word " #w : : "r"(a), "r"(b) : "memory")
    switch (commands[i].word) {
#include "issue.inc"
    default:
      return ST_ERR_ARG;
    }
#undef Q43_WORD
  }
  return ST_OK;
}
static int run_tile(uint32_t *raw, uint32_t used, const struct q43_page *pages,
                    uint32_t np, const struct q43_command *cmd, uint32_t nc) {
  if (used + 64 > ST_WINDOW_LINES)
    return ST_ERR_ARG;
  int rc = st_v2_prepare(0, ST_MOD_Q0, ST_MOD_Q1);
  if (!rc)
    rc = st_v2_copy(0, raw, (used + 64) * 64);
  for (uint32_t i = 0; !rc && i < np; ++i)
    if (pages[i].write)
      rc = st_v2_allow_output(pages[i].line, pages[i].count);
  if (!rc)
    rc = st_config_window(used, (uint32_t)st_mem_base(),
                          (uint32_t)(st_mem_base() >> 32));
  commands = cmd;
  count = nc;
  if (!rc)
    rc = app_run(issue);
  if (!rc)
    rc = st_v2_check_memory("q43-readonly-and-guard");
  if (!rc) {
    st_cache_invalidate((void *)g_mem, used * 256u);
    for (uint32_t i = 0; i < np; ++i)
      if (pages[i].write)
        memcpy(raw + (size_t)pages[i].line * 64,
               (const void *)(g_mem + (size_t)pages[i].line * 64),
               pages[i].count * 256u);
  }
  return rc;
}
static int q43_case(void) {
  int rc = app_bind_lane();
  if (rc)
    return app_close(rc);
  const char *dir = getenv("ST_OUTPUT_DIR");
  if (!dir)
    dir = ".";
  char path[4096];
  int n = snprintf(path, sizeof path, "%s/q43-lane%u.u32.bin", dir, st_lane);
  FILE *f = n > 0 && (size_t)n < sizeof path ? fopen(path, "wbx") : NULL;
  if (!f)
    return app_close(ST_ERR_ARG);
  rc = q43_stream("build/q43", f, run_tile) ? ST_ERR_COMPARE : ST_OK;
  if (fclose(f) && !rc)
    rc = ST_ERR_ARG;
  return app_close(rc);
}
ST_CASE_MAIN("09_02_ckks_q43", "Poseidon Q43 full real bootstrap", q43_case)

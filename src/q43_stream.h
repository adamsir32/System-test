#ifndef Q43_STREAM_H
#define Q43_STREAM_H
#include <stdint.h>
#include <stdio.h>
struct q43_command {
  uint32_t word, line, count;
};
struct q43_page {
  uint32_t object, line, count, read, write;
};
/* backend runs a fixed tile, then replaces the supplied buffer with its actual
 * DDR result */
typedef int (*q43_backend)(uint32_t *, uint32_t, const struct q43_page *,
                           uint32_t, const struct q43_command *, uint32_t);
#ifdef __cplusplus
extern "C" {
#endif
int q43_stream(const char *dir, FILE *output, q43_backend run);
#ifdef __cplusplus
}
#endif
#endif

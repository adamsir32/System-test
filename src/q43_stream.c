#define _FILE_OFFSET_BITS 64
#include "q43_stream.h"
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { LINE = 256, LIMIT = 120000, GUARD = 64 };
struct object {
  uint32_t lines;
  int64_t initial;
  uint64_t scratch;
  int written;
};
struct files {
  FILE *graph, *blobs, *scratch, *output;
  struct object *objects;
  uint32_t count;
};
static int get(FILE *f, void *buf, size_t size) {
  return fread(buf, 1, size, f) == size ? 0 : -1;
}
static FILE *part(const char *dir, const char *name) {
  char path[4096];
  int n = snprintf(path, sizeof(path), "%s/%s", dir, name);
  return n > 0 && (size_t)n < sizeof(path) ? fopen(path, "rb") : NULL;
}
static int page_io(struct files *f, uint32_t id, uint32_t n, void *buf,
                   int writing) {
  if (id >= f->count || f->objects[id].lines != n)
    return -1;
  struct object *o = &f->objects[id];
  if (writing && o->initial >= 0)
    return -1;
  if (!writing && !o->written && o->initial < 0)
    return -1;
  const int ram = writing || o->written;
  FILE *file = ram ? f->scratch : f->blobs;
  const uint64_t line = ram ? o->scratch : (uint64_t)o->initial;
  size_t bytes = (size_t)n * LINE;
  if (fseeko(file, (off_t)(line * LINE), SEEK_SET))
    return -1;
  if (!writing)
    return get(file, buf, bytes);
  if (fwrite(buf, 1, bytes, file) != bytes)
    return -1;
  o->written = 1;
  return 0;
}
static int tile(struct files *f, q43_backend run) {
  uint32_t h[3];
  if (get(f->graph, h, sizeof h) || !h[0] || h[0] + (uint64_t)GUARD > LIMIT ||
      !h[1] || h[1] > h[0] || !h[2] || h[2] > 1000000)
    return -1;
  struct q43_page *pages = calloc(h[1], sizeof *pages);
  struct q43_command *cmd = calloc(h[2], sizeof *cmd);
  uint32_t *raw = calloc((size_t)h[0] + GUARD, LINE);
  int rc = -1;
  if (!pages || !cmd || !raw || get(f->graph, pages, h[1] * sizeof *pages) ||
      get(f->graph, cmd, h[2] * sizeof *cmd))
    goto done;
  memset(raw + (size_t)h[0] * 64, 0xa5, GUARD * LINE);
  uint32_t packed = 0;
  for (uint32_t i = 0; i < h[1]; ++i) {
    struct q43_page p = pages[i];
    if (!p.count || p.line != packed || p.count > h[0] - packed || p.read > 1 ||
        p.write > 1 || p.object >= f->count ||
        f->objects[p.object].lines != p.count)
      goto done;
    packed += p.count;
    if (p.read && page_io(f, p.object, p.count, raw + (size_t)p.line * 64, 0))
      goto done;
  }
  if (packed != h[0] || cmd[h[2] - 1].word != 0x7000005b)
    goto done;
  for (uint32_t i = 0; i < h[2]; ++i) {
    if ((cmd[i].word & 127) == 0x2b) {
      if (!cmd[i].count || cmd[i].line >= h[0] ||
          cmd[i].count > h[0] - cmd[i].line)
        goto done;
    } else if ((cmd[i].word & 127) != 0x5b || cmd[i].line || cmd[i].count)
      goto done;
  }
  rc = run(raw, h[0], pages, h[1], cmd, h[2]);
  if (rc)
    goto done;
  for (uint32_t i = 0; i < h[1]; ++i) {
    struct q43_page p = pages[i];
    if (p.write &&
        page_io(f, p.object, p.count, raw + (size_t)p.line * 64, 1)) {
      rc = -1;
      break;
    }
  }
done:
  free(pages);
  free(cmd);
  free(raw);
  return rc;
}
static int compare(struct files *f, uint32_t n, int capture) {
  uint32_t *a = malloc(1024 * LINE), *b = malloc(1024 * LINE);
  int rc = -1;
  if (!a || !b || n == 0 || n > 86)
    goto done;
  for (uint32_t i = 0; i < n; ++i) {
    uint32_t row[3];
    if (get(f->graph, row, sizeof row) || row[2] != 1024 ||
        row[1] >= f->count || f->objects[row[1]].initial < 0 ||
        page_io(f, row[0], 1024, a, 0) || page_io(f, row[1], 1024, b, 0))
      goto done;
    if (capture && f->output && fwrite(a, LINE, 1024, f->output) != 1024)
      goto done;
    if (memcmp(a, b, 1024 * LINE)) {
      fprintf(stderr, "Q43 Golden mismatch at output limb %u\n", i);
      goto done;
    }
  }
  rc = 0;
done:
  free(a);
  free(b);
  return rc;
}

int q43_stream(const char *dir, FILE *output, q43_backend run) {
  struct files f = {0};
  FILE *table = part(dir, "objects.bin");
  f.graph = part(dir, "tiles.bin");
  f.blobs = part(dir, "data.bin");
  char scratch_path[] = ".q43-lane-XXXXXX";
  int scratch_fd = mkstemp(scratch_path);
  if (scratch_fd >= 0) {
    unlink(scratch_path);
    f.scratch = fdopen(scratch_fd, "w+b");
    if (!f.scratch)
      close(scratch_fd);
  }
  f.output = output;
  int rc = -1;
  uint32_t h[2];
  if (!table || !f.graph || !f.blobs || !f.scratch || get(table, &f.count, 4) ||
      !f.count || f.count > 1000000 || get(f.graph, h, sizeof h) ||
      h[0] != 0x51343331 || !h[1] || h[1] > 1000)
    goto done;
  f.objects = calloc(f.count, sizeof *f.objects);
  if (!f.objects)
    goto done;
  for (unsigned i = 0; i < f.count; ++i) {
    struct object *o = &f.objects[i];
    if (get(table, &o->lines, 4) || get(table, &o->initial, 8) ||
        get(table, &o->scratch, 8) || !o->lines || o->lines > 1024 ||
        o->initial < -1)
      goto done;
    if (o->scratch > UINT32_MAX || o->initial > (int64_t)UINT32_MAX)
      goto done;
  }
  for (uint32_t s = 0; s < h[1]; ++s) {
    uint32_t len, n;
    char name[96] = {0};
    if (get(f.graph, &len, 4) || !len || len >= sizeof name ||
        get(f.graph, name, len) || get(f.graph, &n, 4) || !n || n > 10000)
      goto done;
    for (uint32_t i = 0; i < n; ++i)
      if (tile(&f, run)) {
        fprintf(stderr, "Q43 %s tile %u failed\n", name, i);
        goto done;
      }
    if (get(f.graph, &n, 4) || (!n && s + 1 == h[1]) ||
        (n && compare(&f, n, s + 1 == h[1]))) {
      fprintf(stderr, "Q43 %s output check failed\n", name);
      goto done;
    }
    if (n)
      printf("[Q43] %s checked %u limbs\n", name, n);
    fflush(stdout);
  }
  if (fgetc(f.graph) == EOF && !ferror(f.graph) && (!output || !fflush(output)))
    rc = 0;
done:
  if (table)
    fclose(table);
  if (f.graph)
    fclose(f.graph);
  if (f.blobs)
    fclose(f.blobs);
  if (f.scratch)
    fclose(f.scratch);
  free(f.objects);
  return rc;
}

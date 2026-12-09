// Developer replay of the exact tile stream via the Producer ISA model.
#include "hpu/model/instruction_executor.hpp"
#include "q43_stream.h"
#include <algorithm>
#include <cstdio>
#include <stdexcept>
#include <vector>
static int replay(uint32_t *raw, uint32_t used, const q43_page *pages,
                  uint32_t count, const q43_command *commands, uint32_t nc) {
  using namespace hpu::runtime;
  HpuMemImage image(used + 64);
  for (uint32_t i = 0; i < count; ++i) {
    auto &p = pages[i];
    auto start = raw + size_t(p.line) * 64;
    image.add(std::to_string(i),
              std::vector<uint32_t>(start, start + size_t(p.count) * 64),
              AllocationKind::workspace, !p.write);
  }
  image.add("guard", std::vector<uint32_t>(64 * 64, 0xa5a5a5a5),
            AllocationKind::constant);
  std::vector<hpu::EncodedInstruction> prog(nc);
  std::vector<HpuMemSpan> spans;
  for (size_t i = 0; i < nc; ++i) {
    prog[i].word = commands[i].word;
    if (commands[i].count)
      spans.push_back({commands[i].line, commands[i].count});
  }
  auto result = hpu::model::execute_instructions(prog, spans, image);
  if (!result.report.completed()) {
    fprintf(stderr, "tile instruction %zu: %s\n",
            result.report.instruction_index, result.report.message.c_str());
    return 1;
  }
  std::copy(result.words.begin(), result.words.end(), raw);
  return 0;
}
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  try {
    return q43_stream(argv[1], nullptr, replay) ? 1 : 0;
  } catch (const std::exception &e) {
    fprintf(stderr, "%s\n", e.what());
    return 1;
  }
}

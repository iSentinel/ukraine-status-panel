#include "memory-page-gate.h"
#include <cassert>
#include <cstdio>
using namespace usp_memory_window;
int main() {
  usp::LcdTaskSnapshot page;
  assert(!same_context(page_gate(page), page_gate(page)));
  page.accept_page(1);
  auto first = page_gate(page);
  assert(same_context(first, page_gate(page)));
  page.accept_page(2);
  page.accept_page(1);
  assert(!same_context(first, page_gate(page)));
  usp::LcdTaskSnapshot saturated(0, usp::LcdTaskSnapshot::kEpochSentinel);
  saturated.accept_page(1);
  assert(!same_context(page_gate(saturated), page_gate(saturated)));
  assert(!same_context(first, page_gate(saturated)));
  std::puts("MEMORY_PAGE_GATE=PASS positive=1 negative=4");
}

// Checks of the "What is new" window (usp_whats_new.h).
#include "usp_whats_new.h"

#include <algorithm>
#include <cassert>
#include <cstdio>

/** Letters of a UTF-8 line, not bytes. */
size_t letters(const std::string &line) {
  size_t count = 0;
  for (unsigned char byte : line) count += (byte & 0xC0) != 0x80;
  return count;
}

int main() {
  namespace news = usp_whats_new;
  assert(news::unseen(0) && news::unseen(news::NEWS_ID - 1));
  assert(!news::unseen(news::NEWS_ID) && !news::unseen(news::NEWS_ID + 1));
  for (unsigned language = 0; language < 3; ++language) {
    const std::string text = news::text(language);
    size_t lines = 0;
    for (size_t from = 0; from <= text.size(); ++lines) {
      const size_t end = std::min(text.find('\n', from), text.size());
      const std::string line = text.substr(from, end - from);
      assert(!line.empty() && letters(line) <= 58);
      from = end + 1;
    }
    assert(lines <= 4);
    assert(news::title("0.1", language).find("0.1") != std::string::npos);
  }
  std::puts("text of the news: ok");
}

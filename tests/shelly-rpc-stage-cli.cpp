#include "shelly_rpc_stage.h"

#include <cerrno>
#include <fcntl.h>
#include <iomanip>
#include <iostream>
#include <string>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>

using usp_shelly_stage::Profile;
using usp_shelly_stage::parse;

// Open each path component relative to a trusted directory descriptor.
int open_safe_input(std::string_view path) {
  if (path.empty() || path.size() > 4096) return -1;
  const bool absolute = path.front() == '/';
  int directory = open(absolute ? "/" : ".",
                       O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
  if (directory < 0) return -1;
  std::size_t start = absolute ? 1 : 0;
  while (start < path.size()) {
    const auto end = path.find('/', start);
    const bool final = end == std::string_view::npos;
    const auto piece = path.substr(start, final ? end : end - start);
    if (piece.empty() || piece == "." || piece == "..") {
      close(directory);
      return -1;
    }
    const std::string name(piece);
    const int flags = O_RDONLY | O_NOFOLLOW | O_CLOEXEC |
                      (final ? O_NONBLOCK : O_DIRECTORY);
    const int next = openat(directory, name.c_str(), flags);
    close(directory);
    if (next < 0) return -1;
    directory = next;
    if (final) return directory;
    start = end + 1;
  }
  close(directory);
  return -1;
}

// Read only a stable, small ordinary file; reject devices and pipes.
bool read_safe_input(int descriptor, std::string &result) {
  struct stat before{}, after{};
  if (fstat(descriptor, &before) != 0 || !S_ISREG(before.st_mode) ||
      before.st_size <= 0 || before.st_size > 2048) return false;
  char buffer[2049];
  std::size_t size = 0;
  while (size < sizeof(buffer)) {
    const auto count = read(descriptor, buffer + size, sizeof(buffer) - size);
    if (count < 0 && errno == EINTR) continue;
    if (count < 0) return false;
    if (count == 0) break;
    size += static_cast<std::size_t>(count);
  }
  if (size > 2048 || static_cast<off_t>(size) != before.st_size ||
      fstat(descriptor, &after) != 0) return false;
  if (before.st_dev != after.st_dev || before.st_ino != after.st_ino ||
      before.st_size != after.st_size ||
      before.st_mtim.tv_sec != after.st_mtim.tv_sec ||
      before.st_mtim.tv_nsec != after.st_mtim.tv_nsec ||
      before.st_ctim.tv_sec != after.st_ctim.tv_sec ||
      before.st_ctim.tv_nsec != after.st_ctim.tv_nsec) return false;
  result.assign(buffer, size);
  return true;
}

// Only canonical small channel/phase selectors can reach the parser.
int canonical_index(std::string_view token) {
  if (token == "0") return 0;
  if (token == "1") return 1;
  if (token == "2") return 2;
  return -2;
}

int main(int argc, char **argv) {
  if (argc != 5) return 3;
  const int descriptor = open_safe_input(argv[1]);
  if (descriptor < 0) return 3;
  std::string body;
  const bool file_ok = read_safe_input(descriptor, body);
  close(descriptor);
  if (!file_ok) return 3;
  const std::string mode = argv[2];
  if (mode != "EM1" && mode != "TRIPHASE") return 3;
  const int component = canonical_index(argv[3]);
  const int phase = mode == "EM1" && std::string_view(argv[4]) == "-1"
                        ? -1 : canonical_index(argv[4]);
  if (component < 0 || (mode == "TRIPHASE" && component != 0) ||
      (mode == "EM1" && phase != -1) ||
      (mode == "TRIPHASE" && phase < 0)) return 3;
  const auto reading = parse(body, mode == "EM1" ? Profile::EM1 :
      Profile::TRIPHASE, component, phase);
  if (!reading.valid) return 4;
  std::cout << std::fixed << std::setprecision(4) << reading.voltage << "\n";
  return 0;
}

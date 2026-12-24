#include <cassert>
#include <cstring>
#include <iostream>
#include <string>

#include "../include/usp_webui_qr_url.h"

namespace {

void valid_addresses() {
  const char *accepted[] = {
      "192.0.2.209", "10.0.0.1", "172.16.0.255",
      "100.64.1.2", "169.254.1.7", "223.255.255.254"};
  for (const char *address : accepted) {
    assert(usp_webui_qr::valid_ipv4(address));
    const std::string expected = std::string("http://") + address + "/";
    assert(usp_webui_qr::local_url(true, address) == expected);
    assert(usp_webui_qr::local_url(false, address).empty());
  }
}

void rejected_addresses() {
  const char *invalid[] = {
      "", "0.0.0.0", "127.0.0.1", "224.0.0.1", "255.255.255.255",
      "192.168.001.1", "192.168.1.256", "192.168.1", "1.2.3.4.5",
      "192.168.1.1:80", "192.168.1.1/admin", "192.168.1.1?key=123",
      "192.168..1", "10.-2.3.4", "10.2.3.4\n", "1e2.1.1.1",
      "[fe80::1]", "10.0.0.1@evil.test", " 10.0.0.1", "1.1.1.1 ",
      "1.1.1.1#", "1.1.1.1\\0evil"};
  for (const char *address : invalid) {
    assert(!usp_webui_qr::valid_ipv4(address));
    assert(usp_webui_qr::local_url(true, address).empty());
  }
  assert(!usp_webui_qr::valid_ipv4(nullptr));
  assert(usp_webui_qr::local_url(true, nullptr).empty());
}

void localized_labels() {
  for (unsigned language = 0; language < 3; ++language) {
    assert(std::strlen(usp_webui_qr::hint(language, false)) > 15);
    assert(std::strlen(usp_webui_qr::hint(language, true)) > 15);
    assert(std::strlen(usp_webui_qr::expand(language)) > 6);
    assert(std::strlen(usp_webui_qr::close(language)) > 4);
    assert(std::strlen(usp_webui_qr::title(language)) > 10);
  }
  assert(std::strcmp(usp_webui_qr::title(99),
                     usp_webui_qr::title(0)) == 0);
}

}  // namespace

int main() {
  valid_addresses();
  rejected_addresses();
  localized_labels();
  std::cout << "WEBUI_QR_URL_NATIVE=PASS valid=6 invalid=23 languages=3\n";
}

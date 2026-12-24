#pragma once

// Only a local panel address may enter the Web UI QR code.
#include <cstdint>
#include <string>

namespace usp_webui_qr {

/** Parse a dotted IPv4 host without aliases, signs, or leading zeroes. */
inline bool valid_ipv4(const char *ip) {
  if (ip == nullptr || *ip == '\0') return false;
  unsigned octets[4] = {};
  const char *part = ip;
  for (unsigned index = 0; index < 4; ++index) {
    if (*part < '0' || *part > '9') return false;
    if (*part == '0' && part[1] >= '0' && part[1] <= '9') return false;
    unsigned digits = 0;
    unsigned value = 0;
    while (*part >= '0' && *part <= '9') {
      if (++digits > 3) return false;
      value = 10 * value + static_cast<unsigned>(*part++ - '0');
    }
    if (value > 255) return false;
    octets[index] = value;
    if (index < 3) {
      if (*part++ != '.') return false;
    } else if (*part != '\0') {
      return false;
    }
  }
  // Never advertise loopback, unspecified, multicast or reserved hosts.
  return octets[0] > 0 && octets[0] != 127 && octets[0] < 224;
}

/** Build a credential-free link to the panel's existing HTTP port 80. */
inline std::string local_url(bool connected, const char *ip) {
  if (!connected || !valid_ipv4(ip)) return {};
  return std::string("http://") + ip + "/";
}

/** A short message for an unreachable panel or an accessible QR code. */
inline const char *hint(unsigned language, bool ready) {
  constexpr const char *text[3][2] = {
      {"Немає Wi-Fi або локальної IPv4-адреси.",
       "Наведіть камеру. Телефон має бути в цій мережі."},
      {"Нет Wi-Fi или локального IPv4-адреса.",
       "Наведите камеру. Телефон должен быть в этой сети."},
      {"No Wi-Fi or local IPv4 address.",
       "Scan with your phone on the same network."},
  };
  return text[language < 3 ? language : 0][ready ? 1 : 0];
}

/** Localized button labels; no secrets or credentials in the URL. */
inline const char *expand(unsigned language) {
  constexpr const char *text[] = {
      "ЗБІЛЬШИТИ QR", "УВЕЛИЧИТЬ QR", "ENLARGE QR"};
  return text[language < 3 ? language : 0];
}

inline const char *close(unsigned language) {
  constexpr const char *text[] = {"ЗАКРИТИ", "ЗАКРЫТЬ", "CLOSE"};
  return text[language < 3 ? language : 0];
}

inline const char *title(unsigned language) {
  constexpr const char *text[] = {
      "ВЕБІНТЕРФЕЙС", "ВЕБ-ИНТЕРФЕЙС", "WEB INTERFACE"};
  return text[language < 3 ? language : 0];
}

}  // namespace usp_webui_qr

#pragma once
// The network calls of the panel, done by the computer that runs the test.
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>

inline int lwip_socket(int domain, int type, int protocol) {
  return ::socket(domain, type, protocol);
}
inline int lwip_fcntl(int fd, int command, int value) {
  return ::fcntl(fd, command, value);
}
inline int lwip_connect(int fd, const sockaddr *target, socklen_t size) {
  return ::connect(fd, target, size);
}
inline int lwip_send(int fd, const void *data, size_t size, int flags) {
  return static_cast<int>(::send(fd, data, size, flags | MSG_NOSIGNAL));
}
inline int lwip_recv(int fd, void *data, size_t size, int flags) {
  return static_cast<int>(::recv(fd, data, size, flags));
}
inline int lwip_close(int fd) { return ::close(fd); }

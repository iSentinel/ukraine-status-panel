#pragma once
#include <arpa/inet.h>
#define IPADDR_NONE INADDR_NONE
#define ipaddr_addr(text) ::inet_addr(text)

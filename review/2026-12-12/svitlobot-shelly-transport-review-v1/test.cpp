#include "usp_shelly_transport_failure.h"
#include <iostream>
#include <stdexcept>
using namespace usp_shelly_transport;
unsigned checks=0;
void check(bool ok,const char *name) {
  if(!ok) throw std::runtime_error(name);
  ++checks; std::cout<<"PASS "<<name<<'\n';
}
int main() {
  check(initial_connect_failed(ESP_ERR_HTTP_CONNECT,-1,ETIMEDOUT,false),"timeout");
  check(initial_connect_failed(ESP_ERR_HTTP_CONNECT,0,EHOSTUNREACH,false),"host unreachable");
  check(initial_connect_failed(ESP_ERR_HTTP_CONNECT,0,ECONNREFUSED,false),"connection refused");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,0,0,false),"missing errno");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,0,-1,false),"invalid errno");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,0,ENOMEM,false),"memory failure");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,0,ENETUNREACH,false),"network unreachable");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,0,EINVAL,false),"invalid argument");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,401,ETIMEDOUT,false),"HTTP auth response");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,403,ETIMEDOUT,false),"HTTP forbidden");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,503,ETIMEDOUT,false),"HTTP server response");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECT,0,ETIMEDOUT,true),"overflow");
  check(!initial_connect_failed(ESP_ERR_HTTP_FETCH_HEADER,0,ETIMEDOUT,false),"header read");
  check(!initial_connect_failed(ESP_ERR_HTTP_WRITE_DATA,0,ETIMEDOUT,false),"write");
  check(!initial_connect_failed(ESP_ERR_HTTP_EAGAIN,0,ETIMEDOUT,false),"again");
  check(!initial_connect_failed(ESP_ERR_HTTP_CONNECTION_CLOSED,0,ETIMEDOUT,false),"closed");
  check(!initial_connect_failed(ESP_ERR_HTTP_INVALID_TRANSPORT,0,ETIMEDOUT,false),"invalid transport");
  check(!initial_connect_failed(ESP_ERR_HTTP_READ_TIMEOUT,0,ETIMEDOUT,false),"read timeout");
  check(!initial_connect_failed(0,0,ETIMEDOUT,false),"success with stale errno");
  check(meter_unreachable(false,true,false,true),"identity connect failed");
  check(!meter_unreachable(true,true,false,true),"identity succeeded");
  check(!meter_unreachable(false,false,false,true),"not connect error");
  check(!meter_unreachable(false,true,true,true),"auth exclusion");
  check(!meter_unreachable(false,true,false,false),"LAN exclusion");
  std::cout<<"CHECKS="<<checks<<'\n';
}

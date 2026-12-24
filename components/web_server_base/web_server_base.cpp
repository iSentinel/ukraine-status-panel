#include "web_server_base.h"
#if defined(USE_NETWORK) && !defined(USE_ZEPHYR)

namespace esphome::web_server_base {

WebServerBase *global_web_server_base = nullptr;  // NOLINT(cppcoreguidelines-avoid-non-const-global-variables)

void WebServerBase::add_handler(AsyncWebHandler *handler) {
#ifdef USE_WEBSERVER_AUTH
  if (credentials_.is_set()) {
    handler = new internal::AuthMiddlewareHandler(handler, &credentials_);
  }
#endif
  this->add_handler_without_auth(handler);
}

void WebServerBase::add_handler_without_auth(AsyncWebHandler *handler) {
  this->handlers_.push_back(handler);
  if (this->server_ != nullptr) {
    this->server_->addHandler(handler);
  }
}

void WebServerBase::add_first_handler_without_auth(AsyncWebHandler *handler) {
  this->handlers_.insert(this->handlers_.begin(), handler);
  if (this->server_ == nullptr) {
    return;  // init() adds the handlers later in this same order
  }
#if USE_ESP32
  this->server_->addHandlerFirst(handler);
#else
  this->server_->addHandler(handler);  // other platforms keep the old order
#endif
}

}  // namespace esphome::web_server_base
#endif

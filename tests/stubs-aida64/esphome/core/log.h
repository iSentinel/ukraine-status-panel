#pragma once
#define ESP_LOGI(tag, ...) static_cast<void>(tag)
#define ESP_LOGCONFIG(tag, ...) static_cast<void>(tag)
#define YESNO(value) ((value) ? "YES" : "NO")

#pragma once
#define ESP_LOGI(tag, fmt, ...) do { (void)(tag); (void)(fmt); } while (0)
#define ESP_LOGW(tag, fmt, ...) do { (void)(tag); (void)(fmt); } while (0)
#define ESP_LOGCONFIG(tag, fmt, ...) do { (void)(tag); (void)(fmt); } while (0)
#define LOG_I2C_DEVICE(obj) do { (void)(obj); } while (0)
#define YESNO(x) ((x) ? "yes" : "no")

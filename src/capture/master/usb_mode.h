#ifndef L6_USB_MODE_H
#define L6_USB_MODE_H
#include <stdint.h>

#define USB_TOGGLE_MAGIC 0x4c365553u
void usb_toggle(void);
uint32_t usb_start(uint16_t *request);
void usb_capture(const uint32_t *samples,uint32_t frames);
#endif

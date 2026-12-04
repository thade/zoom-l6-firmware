/* Optional inputs-first build: offer stock's stereo/multichannel profile,
 * with a stereo-only fallback selected at USB start. The negotiated capture
 * count, not the saved preference, determines what the audio task sends. */
#include "usb_mode.h"
#include "master_ref.h"
#include "stock.h"
#include "../retention.h"

#define USB_MODE (*(volatile uint16_t *)(CONFIG+0x312u))
#define USB_STEREO 0x6996u
#define START ((uint32_t (*)(uint16_t *))AT(0x8003b5a9u,0x8003cac9u))
#define CAPTURE ((void (*)(const uint32_t *,uint32_t))AT(0x8003b281u,0x8003c7a1u))
#define CAPTURE_CHANNELS B8(AT(0x80212e0du,0x800ffe0du))

KEEP uint32_t usb_toggles,usb_refused;

KEEP void usb_toggle(void) {
    if(panel_recording()){usb_refused++;return;}
    uint32_t stereo=USB_MODE!=USB_STEREO;
    USB_MODE=stereo?USB_STEREO:0;
    SAVE();
    panel_show(2,3,stereo);   /* MID, LOW: blink for stereo-only, steady for automatic */
    usb_toggles++;
}

KEEP uint32_t usb_start(uint16_t *request) {
    uint32_t stereo=USB_MODE==USB_STEREO;
    /* Update the worker's request before stock copies it, so the retained
     * configuration and selected descriptors have the same product ID. */
    switch(request[2]) {
    case 0x89e:case 0x89f:request[2]=stereo?0x89d:0x89f;break;
    case 0x88e:case 0x88f:request[2]=stereo?0x88d:0x88f;break;
    }
    return START(request);
}

KEEP void usb_capture(const uint32_t *samples,uint32_t frames) {
    /* Stock's stereo path extracts a pair from each twelve-sample frame.
     * The reordered buffer keeps MASTER in its last two slots. */
    if(CAPTURE_CHANNELS==2u)samples+=10;
    CAPTURE(samples,frames);
}

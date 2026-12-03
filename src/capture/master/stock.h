/* Stock addresses (v1.10, v1.20: stock_target.h) and access helpers shared by the master-reference
 * sources (take chain, history, anchors, switches, stereo AUX, status). */
#ifndef L6_STOCK_H
#define L6_STOCK_H
#include <stdint.h>
#include "stock_target.h"

#define LD(p) __atomic_load_n((p),__ATOMIC_ACQUIRE)
#define ST(p,v) __atomic_store_n((p),(v),__ATOMIC_RELEASE)
#define W(a) (*(volatile uint32_t *)(a))
#define B8(a) (*(volatile uint8_t *)(a))

#define TICKS W(AT(0x801f9050u,0x800e6060u))          /* 1 ms tick */
#define POST ((void (*)(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t))AT(0x80020ca1u,0x80021051u))   /* post an event to Main */
#define SAVE ((void (*)(void))AT(0x80006ab9u,0x80006b49u))   /* request a settings save (as record start does) */
#define REC_STATE B8(AT(0x80578ebcu,0x80465ebcu))     /* recorder: 1 recording (any target), 2 playing, else 0 */
#define RECORDER_BUSY W(AT(0x80578ec0u,0x80465ec0u))  /* RecPlayCtl is running a callback (RecStop includes finalize) */

/* Global settings, saved to internal flash. Two byte pairs stock code never
 * uses, checks or puts in scenes hold our switches: on only for the exact
 * pair, so a mixer that never switched (zero) behaves as stock. */
#define CONFIG AT(0x80440dc8u,0x8032ddc8u)
#define AUX_MODE ((volatile uint8_t *)(CONFIG+0x30du))     /* A5 5A: stereo AUX */
#define CHAIN_MODE ((volatile uint8_t *)(CONFIG+0x30fu))   /* C3 3C: take chain on */
#define CONFIG_PATH(p) ((const volatile uint16_t *)(CONFIG+0x798u+(p)*0x20au))   /* saved pad paths */

/* Main's category 2 codes for the delayed USB stop and start that the
 * Editor's File Transfer Mode arms. v1.20 inserted two codes below them, so
 * they moved by 2; its 0xa2/0xa3 are MIDI clock detected and lost. */
#define USB_STOP_EVENT AT(0xa2u,0xa4u)
#define USB_START_EVENT AT(0xa3u,0xa5u)

/* v1.20's SD card test, started from ZOOM L6 Editor: its own task writes 12
 * files under A:\Work through the stock recorder's writer while this byte is
 * 1 (quick) or 2 (full); 0xff when no test runs, 0 while the Editor's test
 * page is open. v1.10 has no test. */
#if L6_STOCK==120
#define CARD_TESTING() ((uint8_t)(B8(0x800e2f0cu)-1u)<2u)
#else
#define CARD_TESTING() 0
#endif
#endif

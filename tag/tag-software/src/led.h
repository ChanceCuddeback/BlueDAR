/* RadarGun tag: single red debug LED (P0.13, active high). */
#ifndef TAG_LED_H_
#define TAG_LED_H_

#include <stdint.h>

int led_init(void);
void led_set(bool on);
/* Blocking: LED on for on_ms, then off. */
void led_flash(uint32_t on_ms);

#endif

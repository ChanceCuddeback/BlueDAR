/* RadarGun tag: red debug LED (P0.13), dimmed with PWM. */
#ifndef TAG_LED_H_
#define TAG_LED_H_

#include <stdbool.h>
#include <stdint.h>

int led_init(void);
/* On = CONFIG_TAG_LED_BRIGHTNESS_PCT duty, off = 0. */
void led_set(bool on);
/* Blocking: LED on for on_ms, then off. */
void led_flash(uint32_t on_ms);

#endif

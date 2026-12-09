/*
 * RadarGun tag: single red debug LED, brightness set at build time
 * (tag.yaml led.brightness_percent). Replaces the C209's RGB GPIO driver.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/pwm.h>
#include "led.h"

static const struct pwm_dt_spec led = PWM_DT_SPEC_GET(DT_ALIAS(pwm_led0));

int led_init(void)
{
	if (!pwm_is_ready_dt(&led)) {
		return -ENODEV;
	}
	return pwm_set_pulse_dt(&led, 0);
}

void led_set(bool on)
{
	uint32_t pulse = on ? (uint32_t)((uint64_t)led.period * CONFIG_TAG_LED_BRIGHTNESS_PCT / 100)
			    : 0;

	(void)pwm_set_pulse_dt(&led, pulse);
}

void led_flash(uint32_t on_ms)
{
	if (CONFIG_TAG_LED_BRIGHTNESS_PCT == 0) {
		return;
	}
	led_set(true);
	k_msleep(on_ms);
	led_set(false);
}

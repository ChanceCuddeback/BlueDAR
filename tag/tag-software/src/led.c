/*
 * RadarGun tag: single red debug LED.
 * Replaces the C209's RGB LED driver (leds.c); the green and blue LEDs do
 * not exist on this board.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include "led.h"

static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);

int led_init(void)
{
	if (!gpio_is_ready_dt(&led)) {
		return -ENODEV;
	}
	return gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE);
}

void led_set(bool on)
{
	(void)gpio_pin_set_dt(&led, on ? 1 : 0);
}

void led_flash(uint32_t on_ms)
{
	led_set(true);
	k_msleep(on_ms);
	led_set(false);
}

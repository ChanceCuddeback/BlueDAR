/*
 * RadarGun AoA tag firmware.
 *
 * Copyright 2021 u-blox (original c209-aoa-tag main.c), Apache-2.0.
 * Reduced for the RadarGun tag: no sensors, buttons, NUS or RGB LED.
 * See ../README.md for the feature list and the differences from the C209.
 */
#include <zephyr/kernel.h>
#include <zephyr/random/random.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/logging/log.h>
#include <app_version.h>
#include "at_host.h"
#include "led.h"
#include "storage.h"
#include "tag_adv.h"

LOG_MODULE_REGISTER(tag, CONFIG_TAG_LOG_LEVEL);

#define LOOP_INTERVAL_MS   5000
#define HEARTBEAT_ON_MS    10
#define BOOT_FLASH_MS      200

/* Eddystone instance ID = identity address, most significant byte first
 * (matches what the C209 sends and what AT+UMLA=1 prints).
 */
static int get_instance_id(uint8_t id[TAG_INSTANCE_ID_LEN])
{
	bt_addr_le_t addrs[CONFIG_BT_ID_MAX];
	size_t count = ARRAY_SIZE(addrs);

	bt_id_get(addrs, &count);
	if (count == 0) {
		return -ENOENT;
	}
	for (int i = 0; i < TAG_INSTANCE_ID_LEN; i++) {
		id[i] = addrs[0].a.val[TAG_INSTANCE_ID_LEN - 1 - i];
	}
	return 0;
}

int main(void)
{
	uint8_t instance_id[TAG_INSTANCE_ID_LEN];
	int err;

	LOG_INF("RadarGun tag %s (%s)", APP_VERSION_STRING, STRINGIFY(APP_BUILD_VERSION));

	/* Tags powered on together would advertise in lockstep: add a random
	 * offset of up to 255 ms.
	 */
	k_msleep(sys_rand32_get() & 0xFF);

	if (led_init() == 0) {
		led_flash(BOOT_FLASH_MS);
	}
	storage_init(); /* on failure the getters fall back to Kconfig defaults */
	at_host_start();

	err = bt_enable(NULL);
	if (err) {
		LOG_ERR("bt_enable failed: %d", err);
		return 0;
	}
	err = get_instance_id(instance_id);
	if (err) {
		LOG_ERR("no identity address: %d", err);
		return 0;
	}
	LOG_HEXDUMP_INF(instance_id, sizeof(instance_id), "instance ID (MAC)");

	err = tag_adv_init(instance_id, storage_get_tx_power(), storage_get_per_adv_int_ms());
	if (err) {
		return 0;
	}
	tag_adv_start();

	int64_t last_restart = k_uptime_get();

	while (true) {
		k_msleep(LOOP_INTERVAL_MS);

		if (IS_ENABLED(CONFIG_TAG_HEARTBEAT_LED) && tag_adv_is_running()) {
			led_flash(HEARTBEAT_ON_MS);
		}

		if (CONFIG_TAG_ADV_RESTART_INTERVAL_S > 0 &&
		    k_uptime_get() - last_restart >= CONFIG_TAG_ADV_RESTART_INTERVAL_S * 1000LL) {
			last_restart = k_uptime_get();
			if (tag_adv_is_running()) {
				/* Shift our timing so a collision with another tag
				 * does not repeat every event.
				 */
				LOG_INF("restarting advertising to avoid collisions");
				tag_adv_stop();
				k_msleep(sys_rand32_get() & 0xFF);
				tag_adv_start();
			}
		}
	}
	return 0;
}

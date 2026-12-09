/*
 * RadarGun AoA tag firmware.
 *
 * Copyright 2021 u-blox (original c209-aoa-tag main.c), Apache-2.0.
 * Reduced for the RadarGun tag: no sensors, buttons, NUS or RGB LED;
 * settings (name, TX power/interval, LED) compiled in from tag.yaml.
 * See ../README.md for the feature list and the differences from the C209.
 */
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/random/random.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/logging/log.h>
#include <app_version.h>
#include "at_host.h"
#include "led.h"
#include "tag_adv.h"

LOG_MODULE_REGISTER(tag, CONFIG_TAG_LOG_LEVEL);

#define BOOT_FLASH_MS 200
/* Main loop period: the heartbeat interval, or 1 s with no heartbeat. */
#define LOOP_INTERVAL_MS                                                                           \
	(CONFIG_TAG_LED_BLINK_INTERVAL_MS > 0 ? CONFIG_TAG_LED_BLINK_INTERVAL_MS : 1000)

BUILD_ASSERT(sizeof(CONFIG_TAG_NAME) - 1 <= TAG_INSTANCE_ID_LEN,
	     "CONFIG_TAG_NAME is longer than the 6-byte Eddystone instance ID");

/* Eddystone instance ID, which the anchor reports as the tag ID and the
 * radar shows as the label:
 * - CONFIG_TAG_NAME set: the name in ASCII, zero-padded to 6 bytes. The
 *   radar GUI decodes it back to text.
 * - otherwise: the identity address, most significant byte first (what the
 *   C209 sends and AT+UMLA=1 prints). Random static addresses start with a
 *   byte >= 0xC0, so the GUI never mistakes one for a name.
 */
static int get_instance_id(uint8_t id[TAG_INSTANCE_ID_LEN])
{
	if (sizeof(CONFIG_TAG_NAME) > 1) {
		memset(id, 0, TAG_INSTANCE_ID_LEN);
		memcpy(id, CONFIG_TAG_NAME, sizeof(CONFIG_TAG_NAME) - 1);
		return 0;
	}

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
	LOG_INF("name: \"%s\"", CONFIG_TAG_NAME);
	LOG_HEXDUMP_INF(instance_id, sizeof(instance_id), "instance ID");

	err = tag_adv_init(instance_id, CONFIG_TAG_TX_POWER_DBM, CONFIG_TAG_PER_ADV_INT_MS);
	if (err) {
		return 0;
	}
	tag_adv_start();

	int64_t last_restart = k_uptime_get();

	while (true) {
		k_msleep(LOOP_INTERVAL_MS);

		if (CONFIG_TAG_LED_BLINK_INTERVAL_MS > 0 && tag_adv_is_running()) {
			led_flash(CONFIG_TAG_LED_BLINK_ON_MS);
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

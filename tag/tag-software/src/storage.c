/*
 * Copyright 2021 u-blox (original c209-aoa-tag storage.c), Apache-2.0.
 * Modified for the RadarGun tag: Zephyr 4.x flash map API, adds the
 * periodic advertising interval (the C209 changed it with a button,
 * this board has none).
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/kvss/nvs.h>
#include <zephyr/logging/log.h>
#include "storage.h"

LOG_MODULE_REGISTER(storage, CONFIG_TAG_LOG_LEVEL);

#define NVS_ID_TX_POWER    1	/* same ID as the C209 */
#define NVS_ID_PER_ADV_INT 2

static struct nvs_fs fs;
static bool mounted;

int storage_init(void)
{
	struct flash_pages_info info;
	int rc;

	fs.flash_device = PARTITION_DEVICE(storage_partition);
	fs.offset = PARTITION_OFFSET(storage_partition);
	if (!device_is_ready(fs.flash_device)) {
		LOG_ERR("flash device not ready");
		return -ENODEV;
	}

	rc = flash_get_page_info_by_offs(fs.flash_device, fs.offset, &info);
	if (rc) {
		LOG_ERR("flash page info failed: %d", rc);
		return rc;
	}
	fs.sector_size = info.size;
	fs.sector_count = PARTITION_SIZE(storage_partition) / info.size;

	rc = nvs_mount(&fs);
	if (rc) {
		LOG_WRN("NVS mount failed (%d), erasing storage", rc);
		rc = flash_erase(fs.flash_device, fs.offset,
				 fs.sector_size * fs.sector_count);
		if (rc == 0) {
			rc = nvs_mount(&fs);
		}
	}
	mounted = (rc == 0);
	LOG_INF("NVS %s", mounted ? "ready" : "unavailable");
	return rc;
}

static int write_item(uint16_t id, const void *data, size_t len)
{
	if (!mounted) {
		return -ENODEV;
	}
	ssize_t rc = nvs_write(&fs, id, data, len);

	/* 0 means the value was already stored. */
	return (rc == (ssize_t)len || rc == 0) ? 0 : (int)rc;
}

static bool read_item(uint16_t id, void *data, size_t len)
{
	return mounted && nvs_read(&fs, id, data, len) == (ssize_t)len;
}

int8_t storage_get_tx_power(void)
{
	int8_t v;

	return read_item(NVS_ID_TX_POWER, &v, sizeof(v)) ? v
							 : CONFIG_TAG_DEFAULT_TX_POWER_DBM;
}

int storage_set_tx_power(int8_t dbm)
{
	return write_item(NVS_ID_TX_POWER, &dbm, sizeof(dbm));
}

uint16_t storage_get_per_adv_int_ms(void)
{
	uint16_t v;

	return read_item(NVS_ID_PER_ADV_INT, &v, sizeof(v)) ? v : CONFIG_TAG_PER_ADV_INT_MS;
}

int storage_set_per_adv_int_ms(uint16_t ms)
{
	return write_item(NVS_ID_PER_ADV_INT, &ms, sizeof(ms));
}

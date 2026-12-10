/*
 * Copyright 2021 u-blox (original c209-aoa-tag bt_adv.c), Apache-2.0.
 * Modified for the RadarGun tag: Zephyr 4.x / SoftDevice Controller APIs,
 * no NUS (no connectable legacy advertising), no periodic adv payload,
 * TX power applied per advertising set, locking for AT-host callers,
 * instance ID can carry a build-time name (CONFIG_TAG_NAME).
 */
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/hci.h>
#include <zephyr/bluetooth/hci_vs.h>
#include <zephyr/bluetooth/direction.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/logging/log.h>
#include "tag_adv.h"

LOG_MODULE_REGISTER(tag_adv, CONFIG_TAG_LOG_LEVEL);

/* CTE length in 8 us units: 20 -> 160 us, the maximum. Same as the C209. */
#define CTE_LEN 0x14U
/* CTEs per periodic event: more gives the anchor more samples but costs power. */
#define CTE_COUNT 1

#define MS_TO_ADV_UNITS(ms)     ((ms) * 8U / 5U) /* 0.625 ms units */
#define MS_TO_PER_ADV_UNITS(ms) ((ms) * 4U / 5U) /* 1.25 ms units */

BUILD_ASSERT(sizeof(CONFIG_TAG_EDDYSTONE_NAMESPACE) - 1 == TAG_NAMESPACE_LEN,
	     "CONFIG_TAG_EDDYSTONE_NAMESPACE must be exactly 10 characters");

/* Eddystone-UID service data, byte offsets into eddystone_uid[]. */
#define EDDY_OFF_TX_POWER  3
#define EDDY_OFF_NAMESPACE 4
#define EDDY_OFF_INSTANCE  14

static uint8_t eddystone_uid[] = {
	0xaa, 0xfe,           /* Eddystone UUID */
	0x00,                 /* frame type: UID */
	0x00,                 /* TX power, filled in */
	0, 0, 0, 0, 0, 0, 0, 0, 0, 0, /* namespace, filled in */
	0, 0, 0, 0, 0, 0,     /* instance ID, filled in */
	0x00, 0x00,           /* reserved */
};

static const struct bt_data ad[] = {
	BT_DATA_BYTES(BT_DATA_FLAGS, BT_LE_AD_NO_BREDR),
	BT_DATA_BYTES(BT_DATA_UUID16_ALL, 0xaa, 0xfe),
	BT_DATA(BT_DATA_SVC_DATA16, eddystone_uid, sizeof(eddystone_uid)),
	BT_DATA(BT_DATA_NAME_COMPLETE, CONFIG_BT_DEVICE_NAME, sizeof(CONFIG_BT_DEVICE_NAME) - 1),
};

static const struct bt_le_adv_param ext_adv_param =
	BT_LE_ADV_PARAM_INIT(BT_LE_ADV_OPT_EXT_ADV,
			     MS_TO_ADV_UNITS(CONFIG_TAG_EXT_ADV_INT_MS_MIN),
			     MS_TO_ADV_UNITS(CONFIG_TAG_EXT_ADV_INT_MS_MAX), NULL);

static const struct bt_df_adv_cte_tx_param cte_params = {
	.cte_len = CTE_LEN,
	.cte_count = CTE_COUNT,
	.cte_type = BT_DF_CTE_TYPE_AOA,
	.num_ant_ids = 0,
	.ant_ids = NULL,
};

static struct bt_le_ext_adv *adv_set;
static bool running;
static int8_t cur_tx_power;
static uint16_t cur_per_int_ms;
static K_MUTEX_DEFINE(lock);

static int set_per_param(uint16_t ms)
{
	const struct bt_le_per_adv_param p = {
		.interval_min = MS_TO_PER_ADV_UNITS(ms),
		.interval_max = MS_TO_PER_ADV_UNITS(ms),
		/* No BT_LE_PER_ADV_OPT_USE_TX_POWER: the SoftDevice Controller
		 * rejects it (HCI 0x11). The Eddystone frame carries TX power.
		 */
		.options = BT_LE_PER_ADV_OPT_NONE,
	};

	return bt_le_per_adv_set_param(adv_set, &p);
}

static int hci_set_tx_power(int8_t dbm)
{
	struct bt_hci_cp_vs_write_tx_power_level *cp;
	struct bt_hci_rp_vs_write_tx_power_level *rp;
	struct net_buf *buf, *rsp = NULL;
	uint8_t handle;
	int err;

	err = bt_hci_get_adv_handle(adv_set, &handle);
	if (err) {
		return err;
	}

	buf = bt_hci_cmd_alloc(K_FOREVER);
	if (!buf) {
		return -ENOBUFS;
	}
	cp = net_buf_add(buf, sizeof(*cp));
	cp->handle = sys_cpu_to_le16(handle);
	cp->handle_type = BT_HCI_VS_LL_HANDLE_TYPE_ADV;
	cp->tx_power_level = dbm;

	err = bt_hci_cmd_send_sync(BT_HCI_OP_VS_WRITE_TX_POWER_LEVEL, buf, &rsp);
	if (err) {
		LOG_ERR("set TX power failed: %d", err);
		return err;
	}
	rp = (void *)rsp->data;
	LOG_INF("TX power requested %d dBm, selected %d dBm", dbm, rp->selected_tx_power);
	net_buf_unref(rsp);
	return 0;
}

static int start_locked(void)
{
	int err;

	if (running) {
		return 0;
	}
	err = bt_le_per_adv_start(adv_set);
	if (err && err != -EALREADY) {
		LOG_ERR("periodic adv start failed: %d", err);
		return err;
	}
	err = bt_le_ext_adv_start(adv_set, BT_LE_EXT_ADV_START_DEFAULT);
	if (err && err != -EALREADY) {
		LOG_ERR("ext adv start failed: %d", err);
		return err;
	}
	running = true;
	LOG_INF("advertising started");
	return 0;
}

static int stop_locked(void)
{
	int err;

	if (!running) {
		return 0;
	}
	err = bt_le_per_adv_stop(adv_set);
	if (err && err != -EALREADY) {
		LOG_ERR("periodic adv stop failed: %d", err);
	}
	err = bt_le_ext_adv_stop(adv_set);
	if (err) {
		LOG_ERR("ext adv stop failed: %d", err);
	}
	running = false;
	LOG_INF("advertising stopped");
	return err;
}

int tag_adv_init(const uint8_t instance_id[TAG_INSTANCE_ID_LEN], int8_t tx_power_dbm,
		 uint16_t per_adv_int_ms)
{
	int err;

	memcpy(&eddystone_uid[EDDY_OFF_NAMESPACE], CONFIG_TAG_EDDYSTONE_NAMESPACE,
	       TAG_NAMESPACE_LEN);
	memcpy(&eddystone_uid[EDDY_OFF_INSTANCE], instance_id, TAG_INSTANCE_ID_LEN);
	eddystone_uid[EDDY_OFF_TX_POWER] = (uint8_t)tx_power_dbm;
	cur_tx_power = tx_power_dbm;

	err = bt_le_ext_adv_create(&ext_adv_param, NULL, &adv_set);
	if (err) {
		LOG_ERR("ext adv create failed: %d", err);
		return err;
	}
	err = hci_set_tx_power(tx_power_dbm);
	if (err) {
		/* Not fatal: the controller default is used. */
		LOG_WRN("keeping default TX power");
	}
	err = bt_le_ext_adv_set_data(adv_set, ad, ARRAY_SIZE(ad), NULL, 0);
	if (err) {
		LOG_ERR("ext adv set data failed: %d", err);
		return err;
	}
	err = bt_df_set_adv_cte_tx_param(adv_set, &cte_params);
	if (err) {
		LOG_ERR("CTE param failed: %d", err);
		return err;
	}
	err = set_per_param(per_adv_int_ms);
	if (err) {
		LOG_ERR("periodic adv param failed: %d", err);
		return err;
	}
	cur_per_int_ms = per_adv_int_ms;
	err = bt_df_adv_cte_tx_enable(adv_set);
	if (err) {
		LOG_ERR("CTE enable failed: %d", err);
		return err;
	}
	LOG_INF("adv ready: periodic %u ms, ext %u-%u ms", per_adv_int_ms,
		CONFIG_TAG_EXT_ADV_INT_MS_MIN, CONFIG_TAG_EXT_ADV_INT_MS_MAX);
	return 0;
}

int tag_adv_start(void)
{
	k_mutex_lock(&lock, K_FOREVER);
	int err = start_locked();

	k_mutex_unlock(&lock);
	return err;
}

int tag_adv_stop(void)
{
	k_mutex_lock(&lock, K_FOREVER);
	int err = stop_locked();

	k_mutex_unlock(&lock);
	return err;
}

bool tag_adv_is_running(void)
{
	return running;
}

int tag_adv_set_per_interval(uint16_t ms)
{
	if (ms < TAG_PER_ADV_INT_MS_MIN || ms > TAG_PER_ADV_INT_MS_MAX) {
		return -EINVAL;
	}

	k_mutex_lock(&lock, K_FOREVER);
	bool was_running = running;

	/* Periodic parameters can only change while periodic adv is off. */
	stop_locked();
	int err = set_per_param(ms);

	if (err) {
		LOG_ERR("periodic adv param failed: %d", err);
	} else {
		cur_per_int_ms = ms;
	}
	if (was_running) {
		int start_err = start_locked();

		err = err ? err : start_err;
	}
	k_mutex_unlock(&lock);
	return err;
}

int tag_adv_set_tx_power(int8_t dbm)
{
	k_mutex_lock(&lock, K_FOREVER);
	int err = hci_set_tx_power(dbm);

	if (!err) {
		eddystone_uid[EDDY_OFF_TX_POWER] = (uint8_t)dbm;
		cur_tx_power = dbm;
		err = bt_le_ext_adv_set_data(adv_set, ad, ARRAY_SIZE(ad), NULL, 0);
	}
	k_mutex_unlock(&lock);
	return err;
}

int8_t tag_adv_get_tx_power(void)
{
	return cur_tx_power;
}

uint16_t tag_adv_get_per_interval(void)
{
	return cur_per_int_ms;
}

/*
 * Copyright 2021 u-blox (original c209-aoa-tag at_host.c), Apache-2.0.
 * Modified for the RadarGun tag: interrupt-driven UART instead of the async
 * rx-disable/re-enable cycle, sensor test and AT-over-NUS removed,
 * AT+ADVINT? / AT+ADVENABLE? / AT+NAME? added. Settings changed here last
 * until reset; the build-time values come from tag.yaml.
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/pm/device.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/sys/util.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/logging/log.h>
#include <app_version.h>
#include "at_host.h"
#include "tag_adv.h"

LOG_MODULE_REGISTER(at_host, CONFIG_TAG_LOG_LEVEL);

#define AT_MAX_CMD_LEN 64
#define OK_STR         "\r\nOK\r\n"
#define ERROR_STR      "\r\nERROR\r\n"

static const struct device *const uart = DEVICE_DT_GET(DT_NODELABEL(uart0));

/* Line being received (ISR context) and the line handed to the work item. */
static char rx_line[AT_MAX_CMD_LEN + 1];
static size_t rx_len;
static char cmd_line[AT_MAX_CMD_LEN + 1];
static atomic_t cmd_busy;
static bool session_active; /* a valid command arrived: keep the UART on */

static void handle_cmd_work(struct k_work *work);
static void window_closed_work(struct k_work *work);
static K_WORK_DEFINE(cmd_work, handle_cmd_work);
static K_WORK_DELAYABLE_DEFINE(window_work, window_closed_work);

static void send(const char *s)
{
	while (*s) {
		uart_poll_out(uart, *s++);
	}
}

/* TX power steps the nRF52833 radio supports. */
static bool valid_tx_power(long dbm)
{
	static const int8_t steps[] = {-40, -20, -16, -12, -8, -4, 0, 2, 3, 4, 5, 6, 7, 8};

	for (size_t i = 0; i < ARRAY_SIZE(steps); i++) {
		if (dbm == steps[i]) {
			return true;
		}
	}
	return false;
}

/* Parse a whole decimal integer argument; false on junk or empty. */
static bool parse_long(const char *s, long *out)
{
	char *end;

	if (*s == '\0') {
		return false;
	}
	errno = 0;
	*out = strtol(s, &end, 10);
	return errno == 0 && *end == '\0';
}

static void mac_string(char *out, size_t out_len)
{
	bt_addr_le_t addrs[CONFIG_BT_ID_MAX];
	size_t count = ARRAY_SIZE(addrs);

	bt_id_get(addrs, &count);
	if (count == 0) {
		snprintf(out, out_len, "000000000000");
		return;
	}
	/* Most significant byte first, as printed by the C209. */
	const uint8_t *a = addrs[0].a.val;

	snprintf(out, out_len, "%02X%02X%02X%02X%02X%02X", a[5], a[4], a[3], a[2], a[1], a[0]);
}

/* Returns true if the command was recognised and succeeded. */
static bool handle_command(const char *cmd)
{
	char out[96];
	long v;

	if (strcmp(cmd, "AT") == 0) {
		send(OK_STR);
	} else if (strcmp(cmd, "ATI9") == 0) {
		snprintf(out, sizeof(out), "\r\n\"%s\",\"%s %s\",\"%s\"\r\n",
			 STRINGIFY(APP_BUILD_VERSION), __DATE__, __TIME__, APP_VERSION_STRING);
		send(out);
		send("OK\r\n");
	} else if (strcmp(cmd, "AT+GMM") == 0) {
		send("\r\n\"RADARGUN-TAG\"\r\nOK\r\n");
	} else if (strcmp(cmd, "AT+UMLA=1") == 0) {
		char mac[13];

		mac_string(mac, sizeof(mac));
		snprintf(out, sizeof(out), "\r\n+UMLA:%s\r\nOK\r\n", mac);
		send(out);
	} else if (strncmp(cmd, "AT+TXPWR=", 9) == 0) {
		if (!parse_long(&cmd[9], &v) || !valid_tx_power(v) ||
		    tag_adv_set_tx_power((int8_t)v) != 0) {
			send(ERROR_STR);
			return false;
		}
		send(OK_STR);
	} else if (strcmp(cmd, "AT+TXPWR?") == 0) {
		snprintf(out, sizeof(out), "\r\n+TXPWR:%d\r\nOK\r\n", tag_adv_get_tx_power());
		send(out);
	} else if (strncmp(cmd, "AT+ADVINT=", 10) == 0) {
		if (!parse_long(&cmd[10], &v) || v < TAG_PER_ADV_INT_MS_MIN ||
		    v > TAG_PER_ADV_INT_MS_MAX || tag_adv_set_per_interval((uint16_t)v) != 0) {
			send(ERROR_STR);
			return false;
		}
		send(OK_STR);
	} else if (strcmp(cmd, "AT+ADVINT?") == 0) {
		snprintf(out, sizeof(out), "\r\n+ADVINT:%u\r\nOK\r\n",
			 tag_adv_get_per_interval());
		send(out);
	} else if (strncmp(cmd, "AT+ADVENABLE=", 13) == 0) {
		if (!parse_long(&cmd[13], &v) || (v != 0 && v != 1) ||
		    (v ? tag_adv_start() : tag_adv_stop()) != 0) {
			send(ERROR_STR);
			return false;
		}
		send(OK_STR);
	} else if (strcmp(cmd, "AT+ADVENABLE?") == 0) {
		snprintf(out, sizeof(out), "\r\n+ADVENABLE:%d\r\nOK\r\n", tag_adv_is_running());
		send(out);
	} else if (strcmp(cmd, "AT+NAME?") == 0) {
		snprintf(out, sizeof(out), "\r\n+NAME:\"%s\"\r\nOK\r\n", CONFIG_TAG_NAME);
		send(out);
	} else if (strcmp(cmd, "AT+CPWROFF") == 0) {
		send(OK_STR);
		k_msleep(200);
		sys_reboot(SYS_REBOOT_WARM);
	} else {
		send(ERROR_STR);
		return false;
	}
	return true;
}

static void handle_cmd_work(struct k_work *work)
{
	ARG_UNUSED(work);
	LOG_DBG("cmd: %s", cmd_line);

	if (handle_command(cmd_line) && !session_active) {
		session_active = true;
		k_work_cancel_delayable(&window_work);
		LOG_INF("AT session active, UART stays on");
	}
	atomic_clear(&cmd_busy);
}

static void window_closed_work(struct k_work *work)
{
	ARG_UNUSED(work);
	if (session_active) {
		return;
	}
	uart_irq_rx_disable(uart);
	int err = pm_device_action_run(uart, PM_DEVICE_ACTION_SUSPEND);

	LOG_INF("AT window closed, UART %s", err ? "suspend failed" : "suspended");
}

static void uart_isr(const struct device *dev, void *user_data)
{
	uint8_t c;

	ARG_UNUSED(user_data);
	if (!uart_irq_update(dev) || !uart_irq_rx_ready(dev)) {
		return;
	}
	while (uart_fifo_read(dev, &c, 1) == 1) {
		if (c == '\r' || c == '\n') {
			if (rx_len == 0) {
				continue; /* blank line or the LF of CRLF */
			}
			if (atomic_cas(&cmd_busy, 0, 1)) {
				memcpy(cmd_line, rx_line, rx_len);
				cmd_line[rx_len] = '\0';
				k_work_submit(&cmd_work);
			}
			rx_len = 0;
		} else if (rx_len < AT_MAX_CMD_LEN) {
			rx_line[rx_len++] = (char)c;
			uart_poll_out(dev, c); /* echo, like the C209 */
		}
	}
}

int at_host_start(void)
{
	if (!device_is_ready(uart)) {
		LOG_ERR("UART not ready");
		return -ENODEV;
	}
	uart_irq_callback_set(uart, uart_isr);
	uart_irq_rx_enable(uart);
	k_work_schedule(&window_work, K_SECONDS(CONFIG_TAG_AT_UART_WINDOW_S));
	LOG_INF("AT host listening for %d s", CONFIG_TAG_AT_UART_WINDOW_S);
	return 0;
}

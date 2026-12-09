/*
 * Minimal AT command host on uart0 (edge pads J2.3/J2.4, 115200 8N1).
 * Derived from u-blox c209-aoa-tag at_host.c (Apache-2.0).
 *
 * The UART listens for CONFIG_TAG_AT_UART_WINDOW_S seconds after boot and
 * is then powered down. Any valid command in that window keeps it on until
 * reset. Commands end with CR or LF. See README.md for the command list.
 */
#ifndef TAG_AT_HOST_H_
#define TAG_AT_HOST_H_

int at_host_start(void);

#endif

/*
 * Persistent settings in NVS (internal flash, storage_partition).
 * Derived from u-blox c209-aoa-tag storage.c (Apache-2.0).
 */
#ifndef TAG_STORAGE_H_
#define TAG_STORAGE_H_

#include <stdint.h>

int storage_init(void);

/* Getters return the Kconfig default if nothing is stored or init failed. */
int8_t storage_get_tx_power(void);
int storage_set_tx_power(int8_t dbm);

uint16_t storage_get_per_adv_int_ms(void);
int storage_set_per_adv_int_ms(uint16_t ms);

#endif

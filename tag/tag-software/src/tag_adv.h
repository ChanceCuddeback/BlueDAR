/*
 * AoA advertising: extended adv (Eddystone-UID) + periodic adv carrying an
 * AoA Constant Tone Extension, which the ANT-B10 anchor syncs to and
 * measures. Derived from u-blox c209-aoa-tag bt_adv.c (Apache-2.0).
 */
#ifndef TAG_ADV_H_
#define TAG_ADV_H_

#include <stdbool.h>
#include <stdint.h>

#define TAG_INSTANCE_ID_LEN 6
#define TAG_NAMESPACE_LEN   10

/* Valid range for the periodic advertising interval, in ms. */
#define TAG_PER_ADV_INT_MS_MIN 8
#define TAG_PER_ADV_INT_MS_MAX 10000

/* bt_enable() must have completed. Does not start advertising. */
int tag_adv_init(const uint8_t instance_id[TAG_INSTANCE_ID_LEN], int8_t tx_power_dbm,
		 uint16_t per_adv_int_ms);
int tag_adv_start(void);
int tag_adv_stop(void);
bool tag_adv_is_running(void);

/* Change the periodic interval; restarts advertising if it was running. */
int tag_adv_set_per_interval(uint16_t ms);
/* Change TX power (and the Eddystone TX power field) on the fly. */
int tag_adv_set_tx_power(int8_t dbm);

/* Current values (build-time defaults until changed over AT). */
int8_t tag_adv_get_tx_power(void);
uint16_t tag_adv_get_per_interval(void);

#endif

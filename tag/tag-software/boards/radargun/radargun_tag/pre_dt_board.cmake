# Same as the stock nRF52 boards: suppress the known overlapping-peripheral
# address warnings (power/clock/bprot, acl/flash-controller).
list(APPEND EXTRA_DTC_FLAGS "-Wno-unique_unit_address_if_enabled")

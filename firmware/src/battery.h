// Li-ion cell on VBAT (GPIO29 through a 1/2 divider) and the TP4054 CHRG pin.
#pragma once
#include <stdbool.h>

void battery_init(void);
float battery_volts(void);
int battery_percent(float volts);   // rough open-circuit estimate, 0..100
bool battery_charging(void);

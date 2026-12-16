#include "battery.h"

#include "board.h"
#include "hardware/adc.h"
#include "hardware/gpio.h"

void battery_init(void) {
    adc_init();
    adc_gpio_init(PIN_VBAT_ADC);
    gpio_init(PIN_CHRG);
    gpio_pull_up(PIN_CHRG);                  // open drain, low = charging
    adc_select_input(PIN_VBAT_ADC - 26);
    for (int i = 0; i < 8; i++)              // the first conversions after power-up read low
        (void)adc_read();
}

float battery_volts(void) {
    adc_select_input(PIN_VBAT_ADC - 26);
    uint32_t sum = 0;
    for (int i = 0; i < 32; i++)
        sum += adc_read();
    return sum / 32.0f * 3.3f / 4095.0f * 2.0f;
}

int battery_percent(float v) {
    static const struct { float v; int p; } T[] = {
        {4.15f, 100}, {4.05f, 90}, {3.97f, 80}, {3.90f, 70}, {3.84f, 60}, {3.79f, 50},
        {3.75f, 40},  {3.71f, 30}, {3.67f, 20}, {3.61f, 10}, {3.50f, 5},  {3.30f, 0},
    };
    if (v >= T[0].v)
        return 100;
    for (unsigned i = 1; i < sizeof T / sizeof T[0]; i++)
        if (v >= T[i].v)
            return T[i].p + (int)((v - T[i].v) / (T[i - 1].v - T[i].v) * (T[i - 1].p - T[i].p));
    return 0;
}

bool battery_charging(void) { return !gpio_get(PIN_CHRG); }

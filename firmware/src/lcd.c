#include "lcd.h"

#include <string.h>

#include "board.h"
#include "hardware/dma.h"
#include "hardware/gpio.h"
#include "hardware/irq.h"
#include "hardware/spi.h"
#include "pico/time.h"

static int dma_ch = -1;
static volatile bool busy;
static repeating_timer_t com_timer;

static uint16_t rev10(uint16_t n) {
    uint16_t r = 0;
    for (int i = 0; i < 10; i++)
        r = (r << 1) | ((n >> i) & 1);
    return r;
}

static bool com_toggle(repeating_timer_t *t) {     // EXTCOMIN: 2 Hz square wave
    (void)t;
    gpio_xor_mask(1u << PIN_LCD_COM);
    return true;
}

static void dma_done(void) {
    dma_hw->ints0 = 1u << dma_ch;
    while (spi_is_busy(LCD_SPI))                   // last bytes still shifting out
        tight_loop_contents();
    busy_wait_us_32(1);
    gpio_put(PIN_LCD_SCS, 0);
    busy = false;
}

// The SPI runs 16-bit frames: in 8-bit mode the PL022 idles ~1.5 clocks
// between bytes (CPHA = 0), which made a 530-line frame take 18.4 ms instead
// of 15.5 ms.  Buffers stay byte streams; the DMA swaps each halfword.
void lcd_clear(void) {
    static const uint16_t cmd = 0x2000;            // M2: all clear, then dummy
    lcd_wait();
    gpio_put(PIN_LCD_SCS, 1);
    busy_wait_us_32(3);
    spi_write16_blocking(LCD_SPI, &cmd, 1);
    busy_wait_us_32(1);
    gpio_put(PIN_LCD_SCS, 0);
    busy_wait_us_32(1);
}

void lcd_init(uint32_t want_baud) {
    gpio_init(PIN_LCD_SCS);  gpio_set_dir(PIN_LCD_SCS, GPIO_OUT);  gpio_put(PIN_LCD_SCS, 0);
    gpio_init(PIN_LCD_COM);  gpio_set_dir(PIN_LCD_COM, GPIO_OUT);  gpio_put(PIN_LCD_COM, 0);
    gpio_init(PIN_LCD_DISP); gpio_set_dir(PIN_LCD_DISP, GPIO_OUT); gpio_put(PIN_LCD_DISP, 0);
    gpio_set_drive_strength(PIN_LCD_DISP, GPIO_DRIVE_STRENGTH_12MA);   // 1 nF on DISP

    spi_init(LCD_SPI, want_baud);                  // closest rate <= want_baud
    spi_set_format(LCD_SPI, 16, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);
    gpio_set_function(PIN_LCD_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_LCD_MOSI, GPIO_FUNC_SPI);

    dma_ch = dma_claim_unused_channel(true);
    dma_channel_config c = dma_channel_get_default_config(dma_ch);
    channel_config_set_transfer_data_size(&c, DMA_SIZE_16);
    channel_config_set_bswap(&c, true);            // buffer byte 0 goes out first
    channel_config_set_read_increment(&c, true);
    channel_config_set_write_increment(&c, false);
    channel_config_set_dreq(&c, spi_get_dreq(LCD_SPI, true));
    dma_channel_configure(dma_ch, &c, &spi_get_hw(LCD_SPI)->dr, NULL, 0, false);
    dma_channel_set_irq0_enabled(dma_ch, true);
    irq_add_shared_handler(DMA_IRQ_0, dma_done, PICO_SHARED_IRQ_HANDLER_DEFAULT_ORDER_PRIORITY);
    irq_set_enabled(DMA_IRQ_0, true);

    lcd_clear();
    gpio_put(PIN_LCD_DISP, 1);
    add_repeating_timer_ms(250, com_toggle, NULL, &com_timer);
}

uint32_t lcd_baud(void) { return spi_get_baudrate(LCD_SPI); }   // as set now (it can be changed after init)

void lcd_region_init(uint8_t *buf, int first, int n) {
    for (int i = 0; i < n; i++) {
        uint16_t a = rev10((uint16_t)(first + i + 1));     // addresses are 1-based
        buf[i * LINE_BYTES] = (uint8_t)(a >> 8);
        buf[i * LINE_BYTES + 1] = (uint8_t)a;
        memset(buf + i * LINE_BYTES + 2, 0xFF, LINE_BYTES - 2);
    }
    buf[0] |= 0x80;                                // M0: data update
    buf[n * LINE_BYTES] = buf[n * LINE_BYTES + 1] = 0;   // trailing dummy
}

void lcd_send_async(const uint8_t *buf, int n) {
    lcd_wait();
    busy = true;
    gpio_put(PIN_LCD_SCS, 1);
    busy_wait_us_32(3);
    dma_channel_transfer_from_buffer_now(dma_ch, buf, LCD_REGION_BYTES(n) / 2);   // halfwords; buffers are 2-aligned
}

bool lcd_busy(void) { return busy; }

void lcd_wait(void) {
    while (busy)
        tight_loop_contents();
}

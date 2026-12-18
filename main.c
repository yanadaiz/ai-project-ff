#include <inttypes.h>
#include <stdio.h>
#include "pico/stdlib.h"
#include "pico/stdio_usb.h"

int main(void) {
    const uint sensor_pin = 26;
    gpio_init(sensor_pin);
    gpio_set_dir(sensor_pin, GPIO_IN);
    stdio_init_all();

    while (!stdio_usb_connected()) {
        sleep_ms(10);
    }

    bool previous = gpio_get(sensor_pin);
    printf("%" PRIu32 ",%u\n", to_ms_since_boot(get_absolute_time()), (unsigned) previous);
    while (true) {
        const bool current = gpio_get(sensor_pin);
        if (current != previous) {
            printf("%" PRIu32 ",%u\n", to_ms_since_boot(get_absolute_time()), (unsigned) current);
            previous = current;
        }
        sleep_ms(1);
    }
}

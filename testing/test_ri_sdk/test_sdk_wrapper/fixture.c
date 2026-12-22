// ABI subset of librisdk.h 1.0.0.405. No SDK or hardware required.
#include <stdint.h>
#include <string.h>

typedef unsigned long long Address;
static unsigned char data[64];
static int size;

int RI_SDK_CreateBasic(int *descriptor, char *error) {
    if (!descriptor || !error) return 1;
    *descriptor = 42;
    return 0;
}

int RI_SDK_DestroySDK(_Bool force, char *error) {
    size = 0;
    return force && error ? 0 : 1;
}

int RI_SDK_Device_ModelList(char *name, char *models, char *error) {
    if (!models || !error || strcmp(name, "servodrive")) return 1;
    memset(models, 0, 1000);
    strcpy(models, "mg90s,a0090");
    return 0;
}

int RI_SDK_sensor_VoltageSensor_Voltage(int d, float *value, char *error) {
    if (!value || !error) return 1;
    *value = 12.25f;
    return 0;
}

int RI_SDK_sensor_VoltageSensor_CustomDeviceInit(
    int d, float a, float b, float c, char *error, uint8_t shunt, uint8_t bus
) {
    if (shunt != 3 || bus != 7 || a != 1 || b != 2 || c != 3) return 1;
    if (d < 0) {
        strcpy(error, "invalid sensor");
        return 17;
    }
    return 0;
}

static int store(Address addr, int length) {
    if (!addr || length < 1 || length > (int)sizeof(data)) return 1;
    memcpy(data, (void *)(uintptr_t)addr, length);
    size = length;
    return 0;
}

// Descriptor selects an invalid response or short write for negative tests.
#define WRITE(name) \
int name(int d, uint8_t reg, Address addr, int length, int *count, char *error) { \
    if (!count || !error || store(addr, length)) return 1; \
    *count = d == -1 ? length + 1 : d == -2 ? -1 : d == -3 ? length - 1 : length; \
    return 0; \
}

#define READ(name) \
int name(int d, uint8_t reg, Address *addr, int length, int *count, char *error) { \
    if (!addr || !count || !error || length <= 0) return 1; \
    *addr = d == -3 ? 0 : (Address)(uintptr_t)data; \
    *count = d == -1 ? length + 1 : d == -2 ? -1 : size < length ? size : length; \
    return 0; \
}

WRITE(RI_SDK_connector_i2c_WriteBytes)
WRITE(RI_SDK_sigmod_PWM_WriteRegBytes)
WRITE(RI_SDK_sensor_VoltageSensor_WriteRegBytes)
READ(RI_SDK_connector_i2c_ReadBytes)
READ(RI_SDK_sigmod_PWM_ReadRegBytes)
READ(RI_SDK_sensor_VoltageSensor_ReadRegBytes)

int RI_SDK_connector_i2c_WriteByte(int d, uint8_t reg, Address addr, char *error) {
    return store(addr, 1);
}

int RI_SDK_sigmod_PWM_WriteByte(int d, uint8_t reg, Address addr, char *error) {
    return store(addr, 1);
}

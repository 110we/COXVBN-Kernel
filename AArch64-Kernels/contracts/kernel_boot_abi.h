#ifndef CORECOME_KERNEL_BOOT_ABI_H
#define CORECOME_KERNEL_BOOT_ABI_H

#include <stdint.h>

/*
 * Shared freestanding Boot/Platform ABI contract (v1) for the two maintained
 * AArch64 kernels in corecome-systems:
 *   1. COXVBN (kernels/bare/kernel)
 *   2. OpenKernel (kernels/openkernel)
 */
#define KERNEL_BOOT_ABI_VERSION          1U
#define KERNEL_ARCH_NAME                 "aarch64"
#define KERNEL_PLATFORM_NAME             "qemu-virt"
#define KERNEL_PLATFORM_VIRT_PL011_BASE  0x09000000UL
#define KERNEL_FDT_MAGIC_BE              0xd00dfeedU

typedef enum {
    KERNEL_FDT_NONE = 0,
    KERNEL_FDT_VALID = 1,
    KERNEL_FDT_INVALID = 2
} kernel_fdt_state_t;

static inline uint32_t kernel_be32_load(uintptr_t addr)
{
    const volatile uint8_t *bytes = (const volatile uint8_t *)addr;
    return ((uint32_t)bytes[0] << 24) |
           ((uint32_t)bytes[1] << 16) |
           ((uint32_t)bytes[2] << 8) |
           (uint32_t)bytes[3];
}

static inline kernel_fdt_state_t kernel_probe_fdt(uintptr_t fdt_addr)
{
    if (fdt_addr == 0U) {
        return KERNEL_FDT_NONE;
    }
    if ((fdt_addr & 3U) != 0U) {
        return KERNEL_FDT_INVALID;
    }
    return kernel_be32_load(fdt_addr) == KERNEL_FDT_MAGIC_BE
        ? KERNEL_FDT_VALID
        : KERNEL_FDT_INVALID;
}

static inline const char *kernel_fdt_state_name(kernel_fdt_state_t state)
{
    switch (state) {
    case KERNEL_FDT_VALID:
        return "ok";
    case KERNEL_FDT_INVALID:
        return "invalid";
    case KERNEL_FDT_NONE:
    default:
        return "none";
    }
}

#endif /* CORECOME_KERNEL_BOOT_ABI_H */

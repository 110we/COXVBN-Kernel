#include "../platform/uart.h"
#include "../../../contracts/kernel_boot_abi.h"

void openkernel_main(unsigned long boot_info)
{
    kernel_fdt_state_t fdt_state = kernel_probe_fdt((uintptr_t)boot_info);

    openkernel_uart_init();
    openkernel_uart_write("\nOpenKernel: independent AArch64 kernel entry reached.\n");
    openkernel_uart_write("[KERNEL-CONTRACT v1] name=openkernel arch=" KERNEL_ARCH_NAME
                          " platform=" KERNEL_PLATFORM_NAME " fdt=");
    openkernel_uart_write(kernel_fdt_state_name(fdt_state));
    openkernel_uart_write("\n");
    openkernel_uart_write("OpenKernel: scheduler, MMU, drivers and user ABI are not implemented yet.\n");

    for (;;) {
        __asm__ volatile("wfe");
    }
}

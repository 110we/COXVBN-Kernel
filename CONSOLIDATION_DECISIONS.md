# Kernel family normalization plan

Date: 2026-11-30

## User-confirmed final classification
Maintain two kernels:
1. **COXVBN** — the main monolithic AArch64 kernel. The earlier `bare-kernel` name and later `COXVBN` name refer to the same codebase across the main/refactor line.
2. **OpenKernel** — independent minimal AArch64 boot/serial kernel.

**RedLab is a library/component, not a kernel.**

## Source evidence
- `corecome-out/refactor/kernel-directory-layout` contains the monolithic kernel under `kernels/COXVBN/`, with shared `drivers/`, `filesystems/`, `userspace/`, and tests at the repository level.
- `corecome-systems/main` contains the same monolithic kernel under `kernels/bare/kernel/` plus `kernels/bare/drivers/`, `kernels/bare/filesystems/`, `kernels/bare/userspace/`.
- After normalizing these path prefixes, 34 paths match: 24 have identical blob SHAs and 10 have different blobs. The `corecome-systems` bare tree has 30 additional paths (drivers, filesystems, tests, and userspace content) that must be mapped into the final COXVBN layout.
- `corecome-systems/kernels/coxvbn/` is an additional early bring-up code set (FDT, allocator, MMU, GICv2, UART, exceptions, key-vault/module-registry and recovery). It is not to be advertised as a third maintained kernel. Review it as a source of reusable COXVBN platform/security modules and merge only compatible pieces into the main monolithic COXVBN codebase.
- `corecome-systems/kernels/openkernel/` remains the independent OpenKernel source.
- `corecome-out/rewrite/standalone-security-kernel` contains a separate `core/` standalone security-monitor prototype. Treat this as an experimental security reference implementation to evaluate for integration into COXVBN; do not count it as a third maintained kernel.

## Migration rules
1. Preserve all source branches and exact commit IDs.
2. Use the refactor branch as the starting layout for COXVBN, subject to full diff and CI verification.
3. Move/merge the bare driver's, filesystem, tests, and userspace assets into a consistent COXVBN directory layout without dropping unique files.
4. Compare the 10 changed monolithic-kernel files before selecting versions; do not blindly take either side.
5. Review the early `kernels/coxvbn` code for reusable modules (FDT, GIC, timer, allocator, recovery, key vault) and port via explicit interfaces.
6. Keep OpenKernel independent with its own build target and tests.
7. Keep RedLab outside the kernel count as a library/component.
8. Correct public README and build matrix to show two kernels only, while clearly documenting historical/experimental source material without promoting it to a third kernel.
9. Do not merge into `main` until builds, QEMU tests, and branch-level provenance checks pass.

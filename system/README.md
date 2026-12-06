# COXVBN-OS 系统层 (`system/`)

本目录定义运行在 **COXVBN-Kernel** 之上的最小操作系统根文件系统骨架（`rootfs/`），构建 `kernel/build/disk.img` 时会自动打包进 ext2 镜像。

## 根文件系统布局

- `/etc/os-release`：系统版本与架构元数据
- `/etc/motd`：开机欢迎信息与目录速查
- `/etc/hostname`：主机名（`coxvbn-os`）
- `/etc/fstab`：文件系统挂载说明
- `/etc/init.conf`：init 与默认 Shell 配置
- `/home/README.txt`：用户主目录说明
- `/hello.txt`：ext2 挂载与读取自检文件

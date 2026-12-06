# COXVBN-OS & COXVBN-Kernel Reproducible Runtime Environment
# Matches the verified CI baseline: Ubuntu 24.04 + QEMU 8.2.2 + GCC 13.3
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
    build-essential \
    gcc-aarch64-linux-gnu \
    binutils-aarch64-linux-gnu \
    qemu-system-arm \
    e2fsprogs \
    openjdk-17-jdk-headless \
    python3 \
    bash \
    ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY . /workspace

RUN make kernel

EXPOSE 8080 8081 8082

CMD ["bash", "env/run-os.sh"]

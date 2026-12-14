# HPU System-test · CKKS 自举与 PIR / PSI

本分支 `feature/ckks-bootstrap-real` 在翠湖 System-test 的 Linux Runtime 上提供 **CKKS Q43 完整实数自举**、独立 ModRaise 和 PIR / PSI Small、Medium 测试。每个用例在两个 lane 上各执行一次，读取 HPU 写回的 DDR 数据并逐字核对 Golden。

- [Q43 完整自举上板](#q43-board) · [参数与精度](#q43-profile) · [PIR / PSI 与独立升模](#other-tests)
- [固定数据下载](https://github.com/adamsir32/System-test/releases/tag/q43-real-fixture-v1) · [Producer 与软件验证](https://github.com/adamsir32/inline-asm/tree/feature/ckks-bootstrap-real/experiments/q43) · [Nexus-AM 裸机用例](https://github.com/adamsir32/nexus-am/tree/feature/ckks-bootstrap-real/tests/hputest/src/09_ckks)

<a id="q43-board"></a>
## Q43 完整实数自举

### 1. 准备环境

构建机需要 Linux、Python 3（支持 `tarfile` 的 `filter="data"`）、GNU Make、RISC-V Linux 交叉工具链，以及 `curl`、`gzip`、`tar`、`timeout` 和 SSH/SCP。准备有权限使用的原 System-test 工程，保留其中的 `src/` 和 `scripts/`。使用固定数据上板无需安装 Producer、Poseidon、SEAL、CUDA 或 Nexus-AM，也无需准备私钥。

```sh
git clone -b feature/ckks-bootstrap-real https://github.com/adamsir32/System-test.git
cd System-test
export SYSTEM_TEST=/path/to/authorized/System-test-main
export CROSS_COMPILE=riscv64-linux-gnu-
```

将 `SYSTEM_TEST` 和工具链前缀换成本机实际路径。板卡需运行 RISC-V Linux，支持原 Runtime 的 `/dev/mem`、HPU 指令、缓存维护和预留 DDR，具备 `tar`、`timeout -k`，并允许通过 SSH 密钥登录和 SCP 传输。

### 2. 构建完整自举

```sh
make st09_02_ckks_q43 check-q43-no-v
```

首次构建由 [fetch_q43.sh](scripts/fetch_q43.sh) 从 `q43-real-fixture-v1` 下载清单、26 个压缩数据分片和程序包，合计约 5.06 GB。已准备好的 `build/q43/` 可直接复用。`make clean` 会删除该目录，下次构建需要重新下载。`q43-native.tar.gz` 仅供 Nexus-AM 两个独立阶段测试使用。

| 构建文件 | 用途 |
| --- | --- |
| `build/q43/issue.inc` | 编译进 ELF 的 HPU 指令分派表 |
| `build/q43/tiles.bin` | 分块次序、指令、DMA 区间及 Golden 检查点 |
| `build/q43/objects.bin` | 固定数据和跨块临时数据的存放位置 |
| `build/q43/data.bin` | 输入密文、评估密钥、常量和 Golden，共 6,750,370,560 字节 |

### 3. 部署并运行

将 `BOARD_IP` 换成板卡地址。建议构建机工作目录及板端 `TARGET_DIR` 各预留至少 **16 GiB** 可用磁盘空间。部署脚本会保留传输归档，板端还要解包，每个 lane 的临时文件最高占 374,865,920 字节。

```sh
TARGET_HOST=BOARD_IP TARGET_USER=root BINARY=st09_02_ckks_q43 \
  ST_DUAL_TIMEOUT_MS=3600000 sh scripts/deploy_run.sh
```

[部署脚本](scripts/deploy_run.sh) 将 ELF 和上表的三个 `.bin` 文件一并打包，保留相对路径，上传到板端并回收结果。默认 SSH 端口为 `22`，板端目录为 `/root/pir-psi-st`，可用 `TARGET_PORT` 和 `TARGET_DIR` 指定。请确认 Linux CPU 与 HPU lane 的硬件路由。`ST_CPU0` 和 `ST_CPU1` 默认分别为 `0`、`1`。

原 Runtime 为整个双 lane 用例默认预留 5 分钟。上面的命令将 `ST_DUAL_TIMEOUT_MS` 设为该版本支持的上限 **1 小时**。该值也用于发令屏障。单次 IRQ 等待默认 120 秒（`ST_HPU_TIMEOUT_MS`）。外层 `RUN_TIMEOUT` 默认 24 小时，`TRANSFER_TIMEOUT` 默认 4 小时，均以秒计。单独提高外层超时无法延长 Runtime 的整例时限。真实板卡耗时待测。

### 4. 查看结果

每次运行使用独立的 `output/run-*/`。板端检查每块的只读区、Guard、IRQ 和状态，在 12 个检查点比较密文两分量。主机端 [verify_results.py](scripts/verify_results.py) 要求 `results/board.exit` 为 0，`results/board.log` 包含以下双 hart 汇总，且两份最终密文长度正确。

```text
[DUAL][hart=0] [PASS] both_harts_checked=1 case=09_02_ckks_q43
```

`results/q43-lane0.u32.bin` 和 `results/q43-lane1.u32.bin` 各为 12,582,912 字节（2 分量 × 24 个模数 × 65,536 系数 × 4 字节）。成功时 `verification.log` 输出 `[ACCEPT][PASS]`。板端执行失败或超时后，脚本会尝试回收已有结果。可先查看 `transport.log` 和 `results/board.log` 中最后一个检查点。

<a id="q43-profile"></a>
## Q43 参数与验证结果

| 参数 | `st09_02_ckks_q43` |
| --- | --- |
| Poseidon 配置 | `s2c-first-degree22-da3-q43-dnum4-real-only`，Q43/P22，模数均不超过 32 位 |
| 多项式次数与槽数 | N=65,536，32,768 个实数槽，主密钥权重 32,768，稀疏密钥权重 32 |
| 固定明文 | `0.3 sin(0.07i) + 0.2 cos(0.17i)`，`i = 0 … 32767` |
| 输入与输出 | Q6 → Q24，输入和输出 scale 均为 `2^40` |
| StC、切钥与升模 | Q6 → Q5 → Q4 → Q2，切换到稀疏密钥，有符号升模到 Q43，再切回主密钥 |
| CtS、EvalMod 与投影 | Q43 → Q42 → Q41 → Q39，提取实部，K=12、22 阶完整系数、3 次倍角，最终实数投影得到 Q24 |
| 每 lane 指令流 | 160 个子程序，2,100 个分块，含跨块保存与恢复共 2,728,720 条指令 |
| DDR 使用 | 固定数据实测单块峰值含 Guard 为 28,365,568 字节，两个 lane 的间距为 64 MiB |

HPU 执行自举运算，板端 CPU 逐块发令，将实际写回值传给后续分块并核对 Golden。固定波形的指令模型与同输入、同密钥的 Poseidon CPU 参考逐字匹配，分块回放通过 12 个检查点。CPU 参考解密全部槽的最大复数误差为 **0.000861259**，满足 `1e-3`。全 1、单位脉冲和交替 ±1 在同参数 CPU 参考中超过该门限。板端只比对密文，**Q43 真实 HPU 验收为 NOT RUN**。[逐项精度与软件结果](https://github.com/adamsir32/inline-asm/blob/feature/ckks-bootstrap-real/experiments/q43/RESULTS.md)

<a id="other-tests"></a>
## PIR / PSI 与独立升模

沿用上面的环境设置。默认 `make` 构建下表 7 个静态 RISC-V ELF，使用仓库内 `packages/` 的固定包。完整自举使用前文的单独目标。

```sh
make
make check-no-v
```

| 用例 | 单项入口 | 联合入口 |
| --- | --- | --- |
| PSI、PIR Small | `st08_01_psi_small`、`st08_02_pir_small` | `group_08` |
| PSI、PIR Medium | `st08_03_psi_medium`、`st08_04_pir_medium` | `group_08_medium` |
| CKKS 独立升模 | `st09_01_ckks_modraise` | — |

```sh
TARGET_HOST=BOARD_IP TARGET_USER=root BINARY=group_08 sh scripts/deploy_run.sh
TARGET_HOST=BOARD_IP TARGET_USER=root BINARY=group_08_medium sh scripts/deploy_run.sh
TARGET_HOST=BOARD_IP TARGET_USER=root BINARY=st08_03_psi_medium sh scripts/deploy_run.sh
TARGET_HOST=BOARD_IP TARGET_USER=root BINARY=st08_04_pir_medium sh scripts/deploy_run.sh
TARGET_HOST=BOARD_IP TARGET_USER=root BINARY=st09_01_ckks_modraise sh scripts/deploy_run.sh
```

HPU 执行 PSI，板端 CPU 核对 Golden。PIR 由 HPU 执行 Stage0，CPU 读取 DDR 输出，分解密文并编码动态输入，随后复用 Stage1 的固定 HPU 指令。CPU 交接代码适用于下列两套固定布局。两个联合入口都要求 PSI、PIR 双 lane 成功，且回收 PSI、Stage0、Stage1 共六份完整 DDR 快照。接收方已反馈 Small、Medium 在真实 HPU 上通过。

Small 使用原交付包，Medium 来自 [inline-asm `d7413fa`](https://github.com/adamsir32/inline-asm/tree/d7413fa)。PIR CPU 代码来自 [Nexus-AM](https://github.com/adamsir32/nexus-am/tree/feature/pir-psi-medium)，Small 基于 `61baacec`。

### Small

| 参数 | PSI Small | PIR Small |
| --- | --- | --- |
| BFV 多项式次数 N | 8192 | 4096 |
| 明文模数 | 65537 | 2056193 |
| 密钥系数模数链 | 2146713601、2146959361、2147074049、2147205121、2147352577 | 2147205121、2147295233、2147352577、2147377153 |
| 数据模数链 | 上列前 4 个，逐级去掉末项 | 上列前 3 个，逐级去掉末项 |
| 数据集 | 发送方 1–10；接收方 1、101、102、103、104 | 128 条记录，每条 1024 字节，4×4 布局 |
| 查询结果 | 预期交集 `{1}` | 查询记录索引 `8` |
| 固定测试种子 | `[0x41505349434f4e43, 1, 2, 3, 4, 5, 6, 7]` | `[0x5345414c50495232, 1, 2, 3, 4, 5, 6, 7]`；数据库种子 `0x5345414c50495232` |

以上参数用于固定测试数据，Golden 比较检查密文输出。

| 应用包 | HPU 指令数 | DDR 镜像大小（含 guard） | Golden 大小 |
| --- | ---: | ---: | ---: |
| PSI | 2,891 | 5,910,784 字节 | 262,144 字节 |
| PIR Stage0 | 17,740 | 7,875,840 字节 | 262,144 字节 |
| PIR Stage1 | 26,700 | 11,676,928 字节 | 524,288 字节 |

PIR Stage0 输出经 CPU 处理后生成 **96 个动态输入 limb**，每个 4096 个 32 位字；它们的 DDR 位置根据应用包布局生成。Golden 用于逐项检查 HPU 输出。

### Medium

| 参数 | PSI Medium | PIR Medium |
| --- | --- | --- |
| BFV 多项式次数 N | 4096 | 4096 |
| 明文模数 | 188417 | 2056193 |
| 密钥系数模数链 | 2147196929、2147205121、2147295233、2147352577、2147377153 | 2147205121、2147295233、2147352577、2147377153 |
| 数据模数链 | 上列前 4 个，逐级去掉末项 | 上列前 3 个，逐级去掉末项 |
| 数据集 | 发送方 1–8192；接收方 1–32、1000032–1001023 | 1024 条记录，每条 1024 字节，11×11 布局 |
| 查询结果 | 预期交集 `{1, 2, …, 32}` | 查询记录索引 `1023` |
| 固定测试种子 | `[0x41505349434f4e43, 1, 2, 3, 4, 5, 6, 7]` | `[0x5345414c50495232, 1, 2, 3, 4, 5, 6, 7]`；数据库种子 `0x5345414c50495232` |

以上参数用于固定测试数据，Golden 比较检查密文输出。

| 应用包 | HPU 指令数 | DDR 镜像大小（含 guard） | Golden 大小 |
| --- | ---: | ---: | ---: |
| PSI | 107,094 | 30,486,784 字节 | 65,536 字节 |
| PIR Stage0 | 98,002 | 39,438,592 字节 | 720,896 字节 |
| PIR Stage1 | 79,942 | 31,721,728 字节 | 524,288 字节 |

PIR Stage0 的 11 份密文输出经 CPU 分解为 88 个明文，并编码生成 **264 个动态输入 limb**，每个 4096 个 32 位字；它们的 DDR 位置根据应用包布局生成。Golden 用于逐项检查 HPU 输出。

### CKKS 独立 ModRaise

`st09_01_ckks_modraise` 只检查两分量的 q0 → 20 个 Q 模数升模。固定输入为加密常量 1，N=65,536、32,768 槽、H=5、scale=`2^25`。每 lane 使用 11,193,344 字节镜像和 16,384 字节 Guard，检查 40 个 limb，回收 11,209,728 字节快照。此独立阶段的硬件验证待测。[早期实验记录](https://github.com/adamsir32/inline-asm/tree/feature/ckks-bootstrap-real/experiments/ckks-bootstrap-real)

## 原 Runtime 的构建适配

[prepare_runtime.py](tools/prepare_runtime.py) 从 `SYSTEM_TEST/src/` 复制所需文件到 `build/runtime/`，仅调整构建副本。

- 按导入的应用包将映射窗口从 512 行扩大到 154,057 行，每行 256 字节，容纳镜像和 Guard。
- 保留 MMIO、缓存维护、IRQ、状态及故障检查，将固定轮询次数改为单调时钟计时。
- 将双 lane 发令屏障的固定 5 秒超时调整为双 lane 用例预算，覆盖 PIR 的 CPU 交接和 Q43 的分块同步。

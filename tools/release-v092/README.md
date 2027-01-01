# Graphite v0.9.2 · 构建来源与再现说明

公开源码快照对应实际构建所用的用户态运行源码，保留实际源码及固件字节，并整理了文档；非 Markdown 的原始用户态源码清单 SHA-256 见 native-bases.json。发行源可由 graphite-v0.9.2 标签取得。两目标使用独立匹配的内核及软件包闭包。

## 固定输入与来源

- 上游 PonWrt：[c2dec6dfb81255ba739eec13f186573318316fb8](https://github.com/pbs05/ponwrt/tree/c2dec6dfb81255ba739eec13f186573318316fb8)；Linux 6.18.67，PON 驱动 `2f248394e62648800ef8d03ded623eb6d6059597`、PON 用户态 `cce9d756742487b378749c606b30e13ee9b0f093`。feeds 固定提交见 [native-bases.json](native-bases.json)；构建显式指定 PonWrt PIN，不使用 sources.lock.json 的旧历史基准字段。
- 两 SoC 独立构建，使用本目录所列实际内核补丁、配置及目标专用签名软件包。
- [configs](configs)：本次实际 Linux 配置、70 项实际准备覆盖配置和本地可自定的 CCACHE_DIR（合计 71 项）；AN7581 扩展到 15 个原生 profile，AN7583 原生四个 profile。需要分别匹配 target SDK、DTB、模块及源。
- 用户态包、签名源及资源由仓库各 `tools/*/inputs.json`、`sources.lock.json`、`package/*` 及许可证锁定（例如 DAE、Doona、SmartDNS、完整 GeoData、PWA）。

| Native base | APK / kmod 数 | ABI | Base 证明 SHA-256 |
| --- | --- | --- | --- |
| AN7581（15 Profile） | 356 / 132 | 6.18.67~a7ba5e8c1427561d4cc57a3e3f936705-r2 | bf618b63a3f02939cea7264a25c4cf882b1c8a567d6450ff184a1ca2a033c4ad |
| AN7583（4 Profile） | 346 / 123 | 6.18.67~16385a62b0a7ce9e9ac0faa64e1155b0-r2 | 19d1c66a671b4bdca38b6de1de5529b06ebf30904956cd80607c61a2839fdf06 |

[native-bases.json](native-bases.json) 保存两目标的真实内核 Image、配置、BTF、Module.symvers、ImageBuilder、19 个 per-profile native kernel / DTB 及引导资源的 SHA-256。重新签名或更换构建环境可能产生不同归档字节；哈希是本次产物记录，不承诺任意环境均可逐字节复现签名归档。

## 内核 / 打包修正对应源码

- [kernel](kernel)：本次实际放入上游 `target/linux/airoha/patches-6.18/` 的补丁文件（文件名和内容保持原样）。包含 OpenONU 953 的多 PPE MTU/SMAC UPDMEM 同步、特定 SkyHigh SPI NAND 的双就绪读取确认，以及 XG-PON MBI 只读观察/实验候选。[详细来源](kernel/README.md)
- [pon/pinned-xpon-r68-overlay.patch](pon/pinned-xpon-r68-overlay.patch)：实际编译的 PON r68 驱动对固定上游提交的完整有效源码差异，包含新增 MBI policy header；实验恢复在保留能力未获验证时硬阻塞，默认关闭。只读诊断不代表 XG-PON 缺陷已解决。[诊断说明](pon/README.md)
- [pon/paged-bosa-an7583-packaging.patch](pon/paged-bosa-an7583-packaging.patch)：AN7583 专用的一行包目标依赖更正。HG5380A/HG5580A 的 DTB 和设备软件包要求 paged-BOSA，但上游锁定包元数据仅允许 AN7581，defconfig 删除该包。AN7583 原生驱动已生成，修正后只新增匹配 ABI 的签名 APK，其余包 ADB、Image、BTF、Module.symvers、DTB 不变。
- [build/ponwrt-native-recipes.patch](build/ponwrt-native-recipes.patch)：有效原生 Makefile 差异；内核包 release r2、libffi 串行构建及定制 APK 依赖/版本。共享代理 APK 补丁本身在仓库原维护代码中。
- [build/rust-host-fallback.patch](build/rust-host-fallback.patch)：使用固定 Rust 源码版本本地编译 LLVM（AArch64/X86）。Rust 源码包 SHA-256 见 native-bases.json。
- [build/apk-postinstall-filter.py](build/apk-postinstall-filter.py)、[build/patch-ib-apk-tar.py](build/patch-ib-apk-tar.py)：实际 ImageBuilder 的 APK 维护脚本归档修复。以原始 tar record 过滤方式移除已确认执行且内容逐字节一致的 post-install，保留其他全部记录。最终镜像独立验证签名 APK 的安装、升级及卸载事务，原生基础归档保持不变。

这些变动保留上游许可/作者署名。校准数据来源、驱动恢复候选边界、精确硬件验证状态见相应模块文档；本目录不含专有原厂固件、设备标识、校准数据、账户、签名私钥或用户配置。

## 重建步骤 / 当前限制

1. 在独立 Linux/WSL2 构建目录获取固定 PonWrt 和 feeds，使用对应 target 原始配置与准备覆盖项；在未应用过相同更改的源码树中先运行 `git apply --check` 再应用上述原生 recipe/feeds 差异，并复制 4 个 kernel patch 到指定目录。AN7583 另应用 paged-BOSA 包元数据补丁。原用户态构建流程已经提供的 APK 代理/包源码等不要重复应用。
2. 使用原构建工具生成完整 target `defconfig`；编译 toolchain、kernel、完整 package closure、签名索引，再由原生 image rule 生成每个 profile 的 kernel/DTB 和 ImageBuilder。AN7581 与 AN7583 不共享 kmods；Nokia MF 原厂布局由原生 LZMA FIT（8 MiB 内）与原生 TAR/sysupgrade 打包，而不是 UBI ITB。
3. 从对应已验证 base 派生组装目录，使用固定用户态包与资源；应用 raw script tar 修正。辅助脚本 `patch-ib-apk-tar.py BASE IB DERIVED LOG` 先比对 BASE/ib-check/include/rootfs.mk 与 IB/include/rootfs.mk，再只替换精确原生片段，并从 DERIVED/tools/apk-postinstall-filter.py 复制 helper。调用前将本目录中的 helper 原样复制到该路径。保持签名校验，使用自己的构建签名密钥。
4. 使用 `verify-native-base.py BASE --proof-sha256 SHA --ib IB` 验证独立 native base（需相应完整 base 及证明附件）。组装后可加 `--image ROOTFS MANIFEST` 检查实际模块字节和 SMB 依赖。校准映射回归可运行 `tests/test-pon-calibration-dtb.py --matrix BASE_PARENT --rootfs ROOTFS`；其他隔离 ARM64/浏览器用例见仓库 tests。
5. 本次发行采用独立 native base 和锁定用户态组装。仓库现有 GitHub Actions 不包含完整的一键重建入口；重建时应校验目标 ABI、签名、包闭包及镜像容量。

原始运行源码清单计算：按 Git 树顺序输出 NUL 分隔的 `git ls-tree -rz HEAD` 记录，排除 Markdown 后缀及发行时补充的 docs/assets/graphite-v092、tools/release-v092 目录，对完整 NUL 分隔记录求 SHA-256。

当前 18 款 UBI 为 ITB，MF 原厂为 TAR/bin 及匹配 factory kernel/rootfs，MF UBI 另有 preloader 救援资产。完整对应源码、许可证及 SHA-256 按发行资产核对。

# Graphite 1.0 内核来源与构建

请按 [Graphite 1.0 内核与构建来源](../../../docs/build/GRAPHITE-1.0-NATIVE.md) 选择对应的固定基础源码及准确补丁顺序，结合 [内核补丁明细](../../../docs/build/kernel-patch-selection-r11.json) 核对实际源码和补丁 SHA-256。

AN7581、AN7583 分别构建各自内核、匹配 ABI 的签名模块和 19 款 Profile 的设备树与镜像。硬件终端计量仅标准 Nokia XG-040G-MD UBI 的设备树支持启用；默认关闭，其余机型沿用正常转发路径。

上游代码和补丁保留对应 GPL 许可及原作者署名。独立验证脚本位于 `tools/release-v1/tests`，适用于指定固定版本的源树；它们不构成其他机型实机认证。

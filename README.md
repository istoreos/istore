# iStore

## 介绍

iStore 是一个[开源](https://github.com/linkease/istore)且标准的 OpenWRT 软件中心实现。

是属于易有云团队的固件 [iStoreOS](https://github.com/istoreos) 的一部分。

iStore 的设计目标：

1. 方便用户安装插件
2. 每个插件都有教程，方便初学者入门使用插件
3. 适配所有的 OpenWRT 主题，以及移动端
4. 全部基于 OpenWRT 的标准接口开发

iStore 的无法弥补的缺陷：

1. 因为 OpenWRT 版本特别多，导致不同平台的插件依赖不一样。所以即使你的系统能安装 iStore，iStore 里面的插件不一定能安装
2. 我们需要固件开发者自主集成 iStore，并解决 iStore 里面的各种插件的依赖。原版 OpenWRT 通常不会有依赖问题

我们建议固件开发者集成 iStore，这样固件开发者只需要发布一个精简固件，用户可以按需安装自己喜欢的插件。还能共享插件的教程，独立更新某个插件版本。

> 19.07 及以上版本的固件安装 iStore 需要依赖 `luci-compat`

## 安装 iStore 到 OpenWRT 官方固件
只支持 x86_64 和 arm64 设备。

```
apk update || opkg update || exit 1
cd /tmp
wget https://github.com/linkease/openwrt-app-actions/raw/main/applications/luci-app-systools/root/usr/share/systools/istore-reinstall.run
chmod 755 istore-reinstall.run
./istore-reinstall.run
```

## 集成到自己编译的固件中
iStore 官方的软件仓库支持 `x86_64`，`arm64` 两个架构，这两个架构的基于 **OpenWRT** 固件都可以直接集成 iStore

只需在固件编译目录下执行：
```shell
echo >> feeds.conf.default
echo 'src-git istore https://github.com/linkease/istore;main' >> feeds.conf.default
./scripts/feeds update istore
./scripts/feeds install -d y -p istore luci-app-store
```

> 19.07 及以上版本的固件还需要在 `make menuconfig` 中选中 `luci-compat`

然后正常编译固件即可

## 功能预览

![istore-preview.png](./preview/istore-preview.png)
## ChangeGuard 独立修复（iStoreOS 24 / 25）

市场 0.2.1-r2 对已安装设备保护组件的设备显示“修复设备保护组件”按钮。它是显式
POST 操作，经已有认证、CSRF 和任务日志通道启动固定救援命令；不会在页面加载时
执行修复，也不会成为其他应用安装、升级、卸载或市场自身更新的前置条件。

市场命令和可上传的 .run 使用同一份迁移代码：先验证 JSON，备份到原文件旁的私有
*.repair.<时间>.<PID>/ 目录，再原子移除已知废弃 http 字段。旧 recoveryConfig
定位器和真实配置都处理，所有者、权限、JSON 类型和其他字段保留。损坏或不可读配置
明确报错，不以清空文件来恢复默认值。

```sh
python3 scripts/build-changeguard-rescue.py --apphub ../istoreos-app-hub \
  --installed-helper luci/luci-app-store/root/usr/libexec/istore/repair-changeguard \
  build/istore-changeguard-repair.run
python3 -B tests/test_changeguard_rescue.py
```

旧市场无法自我更新时，在其手动安装入口上传 .run 即可。救援按实际包管理器恢复：
OPKG 重装异常状态组件并逐包 configure；APK 使用市场的软件源执行 fix --reinstall。
不重装 KAIPlus，不把失效恢复材料用于普通后台版本选择。最后验证服务状态；新版后台
若只是诊断状态（controlConfigurationAvailable=false），不会显示修复成功。

维护人员可用 --config-only [配置路径] 只处理废弃字段。旧设备回归脚本
 tests/changeguard-repair-device.sh 适用于仍严格拒绝 http 的旧运行时；0.3.6 的完整
生命周期矩阵见 istore-ai-helper/scripts/changeguard/verify_lifecycle_device.py。

同时发布 ChangeGuard 0.3.6-1、Linkspace 0.3.3-4 和 KAIPlus 的包/元包修订。
单独重发 ChangeGuard 的 postinst 覆盖不了旧包在解包前失败的情况。

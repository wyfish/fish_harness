> 历史文档：Swift 签名/公证流水线随 Swift 实现于 r57 移除；Electron 打包签名请使用 electron-builder 配置（apps/desktop/electron-builder.config.cjs）。

# Fish Harness 签名与公证发布指南

## 前置条件

1. Apple Developer 账号并创建 `Developer ID Application` 证书（导入登录钥匙串）。
2. 配置 notarization 凭据（二选一）：
   - keychain profile：`xcrun notarytool store-credentials "$NOTARY_PROFILE" --apple-id ... --team-id ... --password ...`
   - App Store Connect API Key：设置 `NOTARY_KEY_ID`、`NOTARY_ISSUER_ID`、`NOTARY_KEY_PATH`。
3. 使用自包含运行时构建：
   ```sh
   FISH_EMBED_PYTHON=/path/to/standalone/python bash scripts/build_desktop_app.sh
   ```

## 执行

```sh
export DEVELOPER_ID_APPLICATION="Developer ID Application: Your Name (TEAMID)"
export NOTARY_PROFILE="fish-harness-notary"
bash scripts/sign_notarize.sh --preflight
bash scripts/sign_notarize.sh                 # sign + notarize + staple + spctl assess
```

也可以分步：

```sh
bash scripts/sign_notarize.sh --sign-only
bash scripts/sign_notarize.sh --notarize-only
```

## 流水线做了什么

- 对 `Contents/Resources/python` 内 `.dylib`/`.so`/可执行文件逐个 `codesign --force --timestamp --options runtime`。
- 对 `Contents/Resources/bin/cua_helper` 和主 App 使用 `--options runtime --timestamp --entitlements desktop/FishHarness.entitlements` 签名。
- `codesign --verify --deep --strict --verbose=2` 校验。
- 生成 zip 并 `xcrun notarytool submit --wait`；成功后 `xcrun stapler staple` / `validate` 与 `spctl --assess`。

## 当前限制

本机钥匙串当前没有有效 `Developer ID Application` 身份，也没有配置 notary 凭据，因此 preflight 会明确阻塞并输出：

- `DEVELOPER_ID_MISSING`
- `NOTARY_CREDENTIALS_MISSING`

脚本不会打印密钥、不会伪造签名或公证通过状态；在具备 Apple 证书与凭据的机器上可直接运行。

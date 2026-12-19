import SwiftUI
import AppKit

final class ConnectorOAuthPresenter: ObservableObject {
    @Published var show = false
}

final class ConnectorOAuthState: ObservableObject {
    @Published var connector = "linear"
    @Published var authorizationURL = ""
    @Published var stateToken = ""
    @Published var callbackCode = ""
    @Published var callbackState = ""
    @Published var statusMessage = ""
    @Published var busy = false
}

struct ConnectorOAuthSheet: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.dismiss) private var dismiss
    @StateObject private var state = ConnectorOAuthState()

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("连接器 OAuth 授权").font(FishFont.section)
                Spacer()
                Button("关闭") { dismiss() }
            }
            Text("配置环境变量（FISH_OAUTH_<ID>_CLIENT_ID / CLIENT_SECRET / AUTH_URL / TOKEN_URL）后开始授权；浏览器回调后把授权码粘贴回来完成回调。")
                .font(FishFont.meta).foregroundStyle(.secondary)
            Picker("连接器", selection: $state.connector) {
                Text("Linear").tag("linear")
                Text("Notion").tag("notion")
                Text("腾讯文档").tag("tencent_docs")
                Text("腾讯会议").tag("tencent_meeting")
            }
            .frame(width: 260)
            HStack {
                Button("开始 OAuth 授权") {
                    Task { await startOAuth() }
                }
                .buttonStyle(.borderedProminent)
                .disabled(state.busy)
                Button("复制授权地址") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(state.authorizationURL, forType: .string)
                }
                .disabled(state.authorizationURL.isEmpty)
            }
            if !state.authorizationURL.isEmpty {
                Text("授权地址").font(FishFont.meta).foregroundStyle(.secondary)
                Text(state.authorizationURL).font(FishFont.mono).textSelection(.enabled).lineLimit(3)
            }
            if !state.stateToken.isEmpty {
                Text("state").font(FishFont.meta).foregroundStyle(.secondary)
                Text(state.stateToken).font(FishFont.mono).textSelection(.enabled)
            }
            Divider()
            Text("授权回调").font(FishFont.section)
            TextField("回调地址 redirect_uri", text: .constant("http://127.0.0.1:8765/oauth/callback"))
                .textFieldStyle(.roundedBorder)
                .disabled(true)
            TextField("授权码", text: $state.callbackCode).textFieldStyle(.roundedBorder)
            TextField("state", text: $state.callbackState).textFieldStyle(.roundedBorder)
            HStack {
                Button("完成授权回调") {
                    Task { await finishOAuth() }
                }
                .buttonStyle(.borderedProminent)
                .disabled(state.busy || state.callbackCode.isEmpty || state.callbackState.isEmpty)
                if !state.statusMessage.isEmpty {
                    Text(state.statusMessage).font(FishFont.meta).foregroundStyle(.secondary)
                }
            }
            Spacer()
        }
        .padding(18)
        .frame(minWidth: 620, minHeight: 460)
    }

    private func startOAuth() async {
        state.busy = true
        defer { state.busy = false }
        do {
            let res = try await model.client.connectorOAuthStart(state.connector)
            state.authorizationURL = res.authorization_url ?? ""
            state.stateToken = res.state ?? ""
            state.callbackState = state.stateToken
            state.statusMessage = res.error ?? (state.authorizationURL.isEmpty ? "未返回授权地址" : "已生成一次性 state")
        } catch {
            state.statusMessage = error.localizedDescription
        }
    }

    private func finishOAuth() async {
        state.busy = true
        defer { state.busy = false }
        do {
            let res = try await model.client.connectorOAuthCallback(
                state.connector, code: state.callbackCode, state: state.callbackState)
            state.statusMessage = res.connected == true ? "授权成功，token 已以 0600 保存" : (res.error ?? "授权失败")
            state.callbackCode = ""
            await model.refreshAll()
        } catch {
            state.statusMessage = error.localizedDescription
        }
    }
}

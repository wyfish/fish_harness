import SwiftUI

final class ReviewsViewState: ObservableObject {
    @Published var reviews: JSONValue?
    @Published var worktrees: JSONValue?
    @Published var branch = ""
    @Published var path = ""
    @Published var loading = false
}

struct ReviewsView: View {
    @EnvironmentObject var model: AppModel
    @StateObject private var state = ReviewsViewState()

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("代码审阅", subtitle: "拉取请求 / 合并请求与 worktree 隔离") {
                HStack(spacing: 8) {
                    Button("刷新") { Task { await reload() } }
                    Button("创建 worktree") {
                        Task {
                            _ = try? await model.client.createWorktree(branch: state.branch, path: state.path)
                            await reload()
                        }
                    }
                    .disabled(state.branch.isEmpty || state.path.isEmpty)
                }
            }
            Divider()
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    GroupBox("拉取请求与合并请求") {
                        VStack(alignment: .leading, spacing: 6) {
                            if let reviews = state.reviews {
                                KeyValueRow(key: "Provider", value: reviews["provider"]?.stringValue ?? "—")
                                KeyValueRow(key: "可用", value: (reviews["available"]?.boolValue ?? false) ? "是" : "否")
                                if let error = reviews["error"]?.stringValue, !error.isEmpty {
                                    Text(error).font(FishFont.meta).foregroundStyle(.secondary)
                                }
                                if case .array(let items)? = reviews["items"] {
                                    ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                                        Text(item.display).font(FishFont.mono).textSelection(.enabled)
                                    }
                                }
                            } else {
                                Text("点击刷新加载当前仓库的拉取请求 / 合并请求。")
                                    .font(FishFont.meta).foregroundStyle(.secondary)
                            }
                        }.padding(6)
                    }
                    GroupBox("Worktree 隔离") {
                        VStack(alignment: .leading, spacing: 8) {
                            TextField("新分支名", text: $state.branch).textFieldStyle(.roundedBorder)
                            TextField("worktree 路径", text: $state.path).textFieldStyle(.roundedBorder)
                            if let wts = state.worktrees, case .array(let items)? = wts["worktrees"] {
                                ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                                    HStack {
                                        Text(item.display).font(FishFont.mono).lineLimit(2)
                                        Spacer()
                                        Button("移除") {
                                            if let pathValue = item["path"]?.stringValue {
                                                Task {
                                                    try? await model.client.removeWorktree(path: pathValue)
                                                    await reload()
                                                }
                                            }
                                        }
                                        .font(FishFont.meta)
                                    }
                                }
                            }
                            Text("Worktree 用于把任务隔离开，完成后可安全移除。")
                                .font(FishFont.meta).foregroundStyle(.secondary)
                        }.padding(6)
                    }
                }
                .padding(16)
                .frame(maxWidth: 1000, alignment: .leading)
            }
        }
        .task { await reload() }
    }

    private func reload() async {
        state.loading = true
        state.reviews = try? await model.client.reviews()
        state.worktrees = try? await model.client.worktrees()
        state.loading = false
    }
}

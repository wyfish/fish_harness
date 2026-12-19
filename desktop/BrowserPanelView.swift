import SwiftUI
import WebKit

final class BrowserPaneState: ObservableObject {
    @Published var urlText = "https://www.deepseek.com"
    @Published var reloadToken = 0
}

struct BrowserPanelView: NSViewRepresentable {
    let urlString: String
    let reloadToken: Int

    final class Coordinator: NSObject, WKNavigationDelegate {
        var lastURL = ""
        var lastToken = -1
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> WKWebView {
        let webView = WKWebView()
        webView.navigationDelegate = context.coordinator
        return webView
    }

    func updateNSView(_ webView: WKWebView, context: Context) {
        let raw = urlString.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !raw.isEmpty, let url = URL(string: raw) else { return }
        if context.coordinator.lastURL != raw || context.coordinator.lastToken != reloadToken {
            context.coordinator.lastURL = raw
            context.coordinator.lastToken = reloadToken
            webView.load(URLRequest(url: url))
        }
    }
}

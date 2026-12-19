import Foundation
import SwiftUI

// MARK: - Typography scale — mirrors Hermes Desktop CSS tokens
// (src/app/redesign/tokens/type.css: body/ui 0.875rem=14, meta/caption 0.75rem=12,
//  composer 0.9375rem=15, compact 0.8125rem=13, section 14 semibold, display 30).
enum FishFont {
    static var scale: CGFloat { CGFloat(AppearanceStore.shared.fontScale) }
    static var display: Font { Font.system(size: 30 * scale, weight: .semibold) }
    static var title: Font { Font.system(size: 20 * scale, weight: .semibold) }
    static var section: Font { Font.system(size: 14 * scale, weight: .semibold) }
    static var body: Font { Font.system(size: 14 * scale) }
    static var ui: Font { Font.system(size: 14 * scale) }
    static var compact: Font { Font.system(size: 13 * scale) }
    static var meta: Font { Font.system(size: 12 * scale) }
    static var metaBold: Font { Font.system(size: 12 * scale, weight: .semibold) }
    static var composer: Font { Font.system(size: 15 * scale) }
    static var mono: Font { Font.system(size: 12 * scale, design: .monospaced) }
}

// MARK: - Flexible JSON value

extension JSONValue {
    subscript(key: String) -> JSONValue? {
        if case .object(let dict) = self { return dict[key] }
        return nil
    }
}

enum JSONValue: Codable {
    case string(String)
    case number(Double)
    case bool(Bool)
    case array([JSONValue])
    case object([String: JSONValue])
    case null

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() {
            self = .null
        } else if let value = try? container.decode(Bool.self) {
            self = .bool(value)
        } else if let value = try? container.decode(Double.self) {
            self = .number(value)
        } else if let value = try? container.decode(String.self) {
            self = .string(value)
        } else if let value = try? container.decode([JSONValue].self) {
            self = .array(value)
        } else if let value = try? container.decode([String: JSONValue].self) {
            self = .object(value)
        } else {
            throw DecodingError.dataCorruptedError(in: container, debugDescription: "unsupported json value")
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .string(let value): try container.encode(value)
        case .number(let value): try container.encode(value)
        case .bool(let value): try container.encode(value)
        case .array(let value): try container.encode(value)
        case .object(let value): try container.encode(value)
        case .null: try container.encodeNil()
        }
    }

    var stringValue: String? {
        switch self {
        case .string(let value): return value
        case .number(let value): return value == value.rounded() ? String(Int(value)) : String(value)
        case .bool(let value): return value ? "true" : "false"
        default: return nil
        }
    }

    var intValue: Int? {
        switch self {
        case .number(let value): return Int(value)
        case .string(let value): return Int(value)
        default: return nil
        }
    }

    var objectValue: [String: JSONValue]? {
        if case .object(let value) = self { return value }
        return nil
    }

    var boolValue: Bool? {
        switch self {
        case .bool(let value): return value
        case .string(let value):
            let lower = value.lowercased()
            if ["true", "1", "yes", "on"].contains(lower) { return true }
            if ["false", "0", "no", "off"].contains(lower) { return false }
            return nil
        default: return nil
        }
    }

    var display: String {
        switch self {
        case .string(let value): return value
        case .number(let value): return value == value.rounded() ? String(Int(value)) : String(value)
        case .bool(let value): return value ? "true" : "false"
        case .null: return "null"
        case .array(let items): return "[" + items.map { $0.display }.joined(separator: ", ") + "]"
        case .object(let dict):
            let inner = dict.keys.sorted().map { "\"\($0)\": \(dict[$0]!.display)" }.joined(separator: ", ")
            return "{\(inner)}"
        }
    }
}

// MARK: - API models

struct Overview: Codable {
    var version: String?
    var home: String?
    var profile: String?
    var cwd: String?
    var model: String?
    var provider: String?
    var sessions: Int?
    var agents: Int?
    var workspaces: Int?
    var skills: Int?
    var plugins: Int?
    var cron_jobs: Int?
    var mcp_servers: Int?
    var gateway_routes: Int?
}

struct DoctorInfo: Codable {
    var fish_harness: String?
    var python: String?
    var platform: String?
    var sandbox: Bool?
    var home: String?
    var cwd: String?
    var model: String?
    var provider: String?
    var permission_mode: String?
    var approval_policy: String?
}

struct SessionRow: Codable, Identifiable, Hashable {
    var id: String
    var title: String?
    var source: String?
    var agent: String?
    var workspace_id: String?
    var model: String?
    var provider: String?
    var reasoning_effort: String?
    var cwd: String?
    var parent_id: String?
    var created_at: String?
    var updated_at: String?
    var message_count: Int?
    var pinned: Bool?
    var archived: Bool?
    var unread: Bool?
    var color: String?
}

struct SessionExportResponse: Codable {
    var session_id: String
    var title: String
    var filename: String
    var markdown: String
}

struct ArchiveAllResponse: Codable {
    var ok: Bool?
    var archived: Int?
}

struct TrajectoryItem: Codable, Identifiable, Hashable {
    var seq: Int?
    var ts: String?
    var type: String?
    var kind: String?
    var title: String?
    var detail: String?
    var id: Int { seq ?? 0 }
}

struct TrajectoryResponse: Codable {
    var session_id: String?
    var items: [TrajectoryItem]
    var count: Int?
}

struct CompactionSummary: Codable, Identifiable, Hashable {
    var seq: Int?
    var ts: String?
    var summary: String?
    var engine: String?
    var tokens_before: Int?
    var tokens_after: Int?
    var id: Int { seq ?? 0 }
}

struct CompactionResponse: Codable {
    var session_id: String?
    var summaries: [CompactionSummary]
    var count: Int?
}

struct PluginIndexRequest: Codable {
    var name: String?
    var location: String?
}

struct PluginDiscoverItem: Codable, Identifiable, Hashable {
    var name: String
    var title: String?
    var description: String?
    var version: String?
    var index: String?
    var id: String { name }
}

struct CreatorDraftResponse: Codable {
    var kind: String?
    var name: String?
    var description: String?
    var files: [String: String]?
    var written: Bool?
}

struct ConnectorItem: Codable, Identifiable, Hashable {
    var id: String
    var name: String?
    var description: String?
    var auth: String?
    var enabled: Bool?
}

struct McpImportResponse: Codable {
    var imported: [String]?
    var skipped: [String]?
    var count: Int?
}

struct PluginIndexesResponse: Codable {
    var indexes: [String: JSONValue]?
}

struct PluginDiscoverResponse: Codable {
    var plugins: [PluginDiscoverItem]?
    var count: Int?
}

struct ConnectorCatalogResponse: Codable {
    var connectors: [ConnectorItem]?
    var count: Int?
}

struct CUAAppPermission: Codable, Identifiable, Hashable {
    var app: String
    var allowed: Bool?
    var updated_at: String?
    var id: String { app }
}

struct CUAPermissions: Codable {
    var accessibility: Bool?
    var screen_recording: Bool?
    var known: Bool?
    var error: String?
}

struct CUAStatus: Codable {
    var enabled: Bool?
    var preferences: [String: Bool]?
    var saved_apps: [CUAAppPermission]?
    var native_helper: Bool?
    var helper_available: Bool?
    var permissions: CUAPermissions?
    var note: String?
}

struct CUAPlanResponse: Codable {
    var task: String?
    var app: String?
    var app_allowed: Bool?
    var requires_approval: Bool?
    var steps: [JSONValue]?
    var dry_run: Bool?
    var error: String?
}

struct VoiceConfig: Codable {
    var input_enabled: Bool?
    var output_enabled: Bool?
    var provider: String?
    var base_url: String?
    var model: String?
    var tts_model: String?
    var voice: String?
    var api_key_env: String?
}

struct VoiceTranscriptResponse: Codable {
    var text: String?
    var provider: String?
}

struct RemotePairStart: Codable {
    var code: String?
    var expires_in: Int?
    var name: String?
}

struct RemoteDevice: Codable, Identifiable, Hashable {
    var id: String
    var name: String?
    var created_at: String?
    var last_seen_at: String?
    var revoked: Bool?
}

struct RemoteClaimResponse: Codable {
    var device: RemoteDevice?
    var device_id: String?
    var token: String?
}

struct RemoteDevicesResponse: Codable {
    var devices: [RemoteDevice]?
    var count: Int?
}

struct RemoteMessage: Codable, Identifiable, Hashable {
    var id: String
    var device_id: String?
    var text: String?
    var created_at: String?
}

struct RemoteMessagesResponse: Codable {
    var messages: [RemoteMessage]?
    var count: Int?
}

struct RemoteClientStatusResponse: Codable {
    var device: RemoteDevice?
    var messages_pending: Int?
}

struct ConnectorOAuthStartResponse: Codable {
    var connector: String?
    var authorization_url: String?
    var state: String?
    var expires_in: Int?
    var redirect_uri: String?
    var error: String?
}

struct ConnectorOAuthCallbackResponse: Codable {
    var ok: Bool?
    var connected: Bool?
    var connector: String?
    var token_saved: Bool?
    var error: String?
}

struct BuiltinSubagentConfig: Codable, Hashable {
    var max_depth: Int?
    var max_parallel: Int?
    var default_model: String?
    var allow_model_choice: Bool?
}

struct BuiltinTerminalConfig: Codable, Hashable {
    var max_sessions: Int?
    var timeout_seconds: Int?
    var max_output_chars: Int?
}

struct BuiltinPluginsConfig: Codable, Hashable {
    var subagents: BuiltinSubagentConfig?
    var terminal: BuiltinTerminalConfig?
    var auto_approval_review: Bool?
}

struct RunHandle: Codable {
    var job_id: String
    var session_id: String?
}

struct RunApproval: Codable, Identifiable {
    var request_id: String
    var tool: String
    var arguments: [String: JSONValue]?
    var reason: String?
    var id: String { request_id }
}

struct RunStatusResponse: Codable {
    var job_id: String
    var session_id: String?
    var status: String
    var reply: String?
    var error: String?
    var events: [EventRow]
    var pending_approvals: [RunApproval]?
}

struct EventRow: Codable, Identifiable {
    var seq: Int
    var ts: String?
    var type: String
    var data: [String: JSONValue]?
    var id: Int { seq }
}

struct SessionDetail: Codable {
    var session: SessionRow
    var events: [EventRow]
}

struct SearchHit: Codable, Identifiable {
    var session_id: String
    var seq: Int
    var role: String?
    var title: String?
    var snippet: String
    var id: String { "\(session_id)-\(seq)" }
}

struct AgentSpec: Codable, Identifiable, Hashable {
    var name: String
    var display_name: String?
    var description: String?
    var model: String?
    var provider: String?
    var skills: [String]?
    var toolsets: [String]?
    var disabled_tools: [String]?
    var permission_mode: String?
    var workspace: String?
    var section_id: String?
    var avatar_color: String?
    var mcp_servers: [String]?
    var plugins: [String]?
    var persona: String?
    var created_at: String?
    var updated_at: String?
    var id: String { name }
    var label: String {
        let title = display_name?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        return title.isEmpty ? name : title
    }
}

struct ConnectorCategory: Codable, Identifiable, Hashable {
    var id: String
    var name: String
    var subtitle: String
    var preview_limit: Int?
    var limit: Int { preview_limit ?? 4 }
}

struct ConnectorApp: Codable, Identifiable, Hashable {
    var slug: String
    var name: String
    var category: String
    var aliases: [String]?
    var description: String
    var no_sign_in: Bool?
    var auth: String?
    var credential_label: String?
    var credential_hint: String?
    var id: String { slug }
    var isNoSignIn: Bool { no_sign_in ?? false }
}

struct ConnectorAccount: Codable, Identifiable, Hashable {
    var id: String
    var slug: String
    var name: String
    var alias: String
    var connected_at: String?
    var configured: Bool?
    var credential_fields: [String]?
}

struct ConnectionsAppsResponse: Codable {
    var categories: [ConnectorCategory]
    var apps: [ConnectorApp]
    var accounts: [ConnectorAccount]
}

struct MessagingField: Codable, Identifiable, Hashable {
    var key: String
    var label: String
    var prompt: String
    var help: String
    var required: Bool
    var advanced: Bool
    var secret: Bool
    var placeholder: String
    var saved: Bool
    var value: String
    var id: String { key }
}

struct MessagingUser: Codable, Identifiable, Hashable {
    var user_id: String
    var user_name: String?
    var request_id: String?
    var approved_at: String?
    var id: String { user_id }
    var label: String {
        let name = user_name ?? ""
        return name.isEmpty ? user_id : "\(name)（\(user_id)）"
    }
}

struct MessagingPlatform: Codable, Identifiable, Hashable {
    var id: String
    var name: String
    var description: String
    var intro: String
    var docs_url: String?
    var fields: [MessagingField]
    var enabled: Bool
    var configured: Bool
    var state: String
    var pending: [MessagingUser]
    var approved: [MessagingUser]
    var pending_count: Int?
    var pendingCount: Int { pending_count ?? pending.count }
}

struct MessagingPlatformsResponse: Codable {
    var platforms: [MessagingPlatform]
}

struct WeixinQRStart: Codable {
    var qrcode: String
    var url: String
    var base_url: String
}

struct WeixinQRStatus: Codable {
    var state: String
    var platform: MessagingPlatform?
    var base_url: String?
    var error: String?
    var redirect: Bool?
}

struct AgentSection: Codable, Identifiable, Hashable {
    var id: String
    var name: String
}

struct AgentSectionsResponse: Codable {
    var sections: [AgentSection]
}

struct AgentSectionDeleteResponse: Codable {
    var deleted: String
    var moved: Int
}

struct WorkspaceEntry: Codable, Identifiable, Hashable {
    var name: String
    var path: String
    var is_dir: Bool
    var size: Int?
    var ext: String?
    var id: String { path }
}

struct WorkspaceFilesResponse: Codable {
    var root: String?
    var path: String?
    var parent: String?
    var entries: [WorkspaceEntry]
    var truncated: Bool?
}

struct WorkspaceFileContent: Codable {
    var path: String
    var name: String?
    var size: Int?
    var ext: String?
    var modified: String?
    var kind: String?
    var content: String?
    var base64: String?
    var mime: String?
    var truncated: Bool?
    var too_large: Bool?
}

struct WorkspaceChange: Codable, Identifiable, Hashable {
    var path: String
    var status: String
    var index_status: String?
    var worktree_status: String?
    var staged: Bool?
    var unstaged: Bool?
    var untracked: Bool?
    var additions: Int?
    var deletions: Int?
    var id: String { path }
}

struct WorkspaceChangesResponse: Codable {
    var git: Bool?
    var root: String?
    var files: [WorkspaceChange]
}

struct WorkspaceDiffResponse: Codable {
    var path: String
    var diff: String
    var truncated: Bool?
}

struct TerminalSnapshot: Codable, Identifiable {
    var id: String
    var cwd: String?
    var shell: String?
    var alive: Bool?
    var exit_code: Int?
    var cols: Int?
    var rows: Int?
    var output: String?
    var cursor: Int?
    var styled: String?
    var styled_cursor: Int?
}

struct TerminalListResponse: Codable {
    var terminals: [TerminalSnapshot]
}

struct TerminalTab: Identifiable, Hashable {
    var id: String
    var title: String
    var output: String = ""
    var input: String = ""
    var cursor: Int = 0
    var alive: Bool = true
    var shell: String?
    var cwd: String?
    var styled: String = ""
    var styledCursor: Int = 0
}

struct TerminalLayoutEntry: Codable, Hashable {
    var title: String
    var cwd: String?
}

struct TerminalLayoutState: Codable, Hashable {
    var entries: [TerminalLayoutEntry]
    var activeIndex: Int
    var splitIndex: Int?
    var split: Bool
}

struct WorkspaceRow: Codable, Identifiable, Hashable {
    var id: String
    var slug: String
    var name: String
    var description: String?
    var primary_path: String
    var archived: Bool?
    var folders: [String]?
}

struct RepeatInfo: Codable, Hashable {
    var times: Int?
    var completed: Int?
}

struct CronJob: Codable, Identifiable, Hashable {
    var id: String
    var name: String?
    var prompt: String?
    var script: String?
    var schedule_display: String?
    var state: String?
    var enabled: Bool?
    var next_run_at: String?
    var last_run_at: String?
    var last_status: String?
    var last_error: String?
    var repeatInfo: RepeatInfo?
    var workdir: String?

    enum CodingKeys: String, CodingKey {
        case id, name, prompt, script, schedule_display, state, enabled
        case next_run_at, last_run_at, last_status, last_error, workdir
        case repeatInfo = "repeat"
    }
}

struct CronLog: Codable, Identifiable {
    var id: String
    var job_id: String?
    var started_at: String?
    var finished_at: String?
    var status: String?
    var exit_code: Int?
    var output: String?
    var error: String?
    var duration_ms: Int?
}

struct CronTemplate: Codable, Identifiable, Hashable {
    var id: String
    var name: String
    var description: String
    var category: String?
    var icon: String?
    var schedule: String
    var mode: String?
    var prompt: String?
    var script: String?
    var deliver: String?
    var tags: [String]?
}

struct CronTemplateListResponse: Codable {
    var templates: [CronTemplate]
}

struct CronRunResult: Codable {
    var execution_id: String?
    var job_id: String?
    var status: String?
    var exit_code: Int?
    var output: String?
    var error: String?
}

struct SkillEntry: Codable, Identifiable, Hashable {
    var name: String
    var description: String?
    var path: String?
    var source: String?
    var version: String?
    var install_source: String?
    var id: String { name }
}

struct SkillFileEntry: Codable, Identifiable, Hashable {
    var path: String
    var size: Int?
    var id: String { path }
}

struct SkillDetail: Codable, Identifiable {
    var name: String
    var description: String?
    var path: String?
    var root: String?
    var skill_md: String?
    var truncated: Bool?
    var files: [SkillFileEntry]?
    var source: String?
    var version: String?
    var installed_at: String?
    var installed: Bool?
    var id: String { name }
}

struct SkillFilePreview: Codable {
    var name: String?
    var path: String?
    var content: String?
    var truncated: Bool?
    var size: Int?
}

struct AuditReport: Codable {
    var ok: Bool
    var checked: Int?
    var mismatched: [String]?
    var missing_files: [String]?
    var missing_skill: [String]?
}

struct TapEntry: Codable, Hashable {
    var location: String?
    var kind: String?
    var added_at: String?
}

struct PluginRow: Codable, Identifiable, Hashable {
    var name: String
    var path: String?
    var enabled: Bool?
    var id: String { name }
}

struct PluginDetail: Codable {
    var manifest: [String: JSONValue]?
    var enabled: Bool?
    var path: String?
}

struct McpToolFilter: Codable, Hashable {
    var include: [String]?
    var exclude: [String]?
}

struct McpServer: Codable, Identifiable, Hashable {
    var name: String
    var enabled: Bool?
    var transport: String?
    var command: String?
    var url: String?
    var trust: String?
    var tool_filter: McpToolFilter?
    var id: String { name }
}

struct McpToolInfo: Codable, Identifiable, Hashable {
    var name: String
    var description: String?
    var allowed: Bool?
    var id: String { name }
}

struct McpServerTools: Codable {
    var name: String?
    var ok: Bool
    var error: String?
    var tools: [McpToolInfo]
    var count: Int?
    var allowed: Int?
    var filter: McpToolFilter?
}

struct McpLogEntry: Codable, Identifiable, Hashable {
    var id: String
    var ts: String?
    var kind: String?
    var server: String?
    var tool: String?
    var ok: Bool?
    var duration_ms: Int?
    var error: String?
    var detail: String?
    var count: Int?
}

struct McpLogsResponse: Codable {
    var logs: [McpLogEntry]
    var count: Int?
}

struct McpToolsUpdateResponse: Codable {
    var name: String?
    var tool_filter: McpToolFilter?
}

struct McpListResponse: Codable {
    var servers: [McpServer]
}

struct McpTestResult: Codable {
    var name: String?
    var ok: Bool
    var tools: [String]?
    var error: String?
}

struct ModelOption: Codable, Identifiable, Hashable {
    var id: String
    var name: String?
    var context: Int?
    var output: Int?
    var reasoning: Bool?
    var tool_call: Bool?
    var source: String?
    var configured: Bool?
}

struct ModelsInfo: Codable {
    var model: String?
    var provider: String?
    var list: [String]?
    var providers: [String]?
    var active_context_window: Int?
    var models_by_provider: [String: [ModelOption]]?
}

struct KeyStatus: Codable, Hashable {
    var key_env: String?
    var configured: Bool?
    var source: String?
}

struct ProviderEntry: Codable, Hashable {
    var base_url: String?
    var api: String?
    var key_env: String?
    var default_model: String?
    var models: [String]?
    var api_mode: String?
    var name: String?
    var key_status: KeyStatus?
    var transport: String?
    var doc: String?
    var models_count: Int?
}

struct ActiveRef: Codable, Hashable {
    var provider: String?
    var model: String?
}

struct ProvidersResponse: Codable {
    var providers: [String: ProviderEntry]
    var active: ActiveRef?
    var api_modes: [String]?
}

struct CatalogProvider: Codable, Identifiable, Hashable {
    var id: String
    var name: String
    var api: String?
    var doc: String?
    var env: [String]?
    var transport: String?
    var auth_type: String?
    var is_aggregator: Bool?
    var models_count: Int?
    var models_preview: [String]?
}

struct CatalogModel: Codable, Identifiable, Hashable {
    var id: String
    var provider: String?
    var name: String?
    var context: Int?
    var output: Int?
    var reasoning: Bool?
    var tool_call: Bool?
    var compositeId: String { (provider ?? "") + "/" + id }
}

struct CatalogResponse: Codable {
    var providers: [CatalogProvider]
    var models: [CatalogModel]
    var counts: [String: Int]?
    var query: String?
    var provider: String?
}

struct SyncModelsResult: Codable, Hashable {
    var ok: Bool?
    var provider: String?
    var models: [String]?
    var added: [String]?
    var remote_count: Int?
    var status: Int?
    var error: String?
}

struct ProviderTestResult: Codable, Hashable {
    var ok: Bool?
    var provider: String?
    var status: Int?
    var models: [String]?
    var error: String?
    var url: String?
    var builtin: Bool?
}

struct ImportSummary: Codable {
    var providers_imported: [String]?
    var providers_count: Int?
    var active_model: ActiveRef?
    var fallback_count: Int?
    var keys_imported: [String]?
    var keys_existing: [String]?
    var hermes_config: String?
    var fish_home: String?
    var catalog_counts: [String: Int]?
}

struct ConfigField: Codable, Identifiable {
    var key: String
    var label: String
    var description: String?
    var type: String
    var defaultValue: JSONValue?
    var value: JSONValue?
    var modified: Bool?
    var options: [String]?
    var group: String?
    enum CodingKeys: String, CodingKey {
        case key, label, description, type, value, modified, options, group
        case defaultValue = "default"
    }
    var id: String { key }
}

struct ConfigGroup: Codable, Identifiable {
    var id: String
    var title: String
    var description: String?
    var fields: [ConfigField]
}

struct ConfigSchemaResponse: Codable {
    var groups: [ConfigGroup]
    var values: [String: JSONValue]?
    var effective: [String: JSONValue]?
}

struct ProfileDetail: Codable, Identifiable {
    var name: String
    var home: String?
    var exists: Bool?
    var active: Bool?
    var config: Bool?
    var sessions: Int?
    var skills: Int?
    var plugins: Int?
    var agents: Int?
    var cron_jobs: Int?
    var id: String { name }
}

struct ProfilesInfo: Codable {
    var profiles: [String]
    var current: String
    var details: [ProfileDetail]?
}

struct ChatReply: Codable {
    var reply: String?
    var session_id: String?
    var error: String?
}

struct GatewayStatus: Codable {
    var adapters: [String: String]?
    var routes: Int?
    var pending: Int?
    var configured_adapters: [String]?
    var builtin_adapters: [String]?
}

struct OkResponse: Codable {
    var ok: Bool?
    var summary: String?
    var engine: String?
    var tokens_before: Int?
    var tokens_after: Int?
    var instructions: String?
    var removed: String?
    var deleted: String?
    var approved: Bool?
    var current: String?
    var state: String?
    var enabled: Bool?
    var execution_id: String?
    var output: String?
    var status: String?
    var error: String?
}

struct EmptyResponse: Codable {}

struct ChatToolCall: Identifiable, Equatable {
    let id: String
    var name: String
    var arguments: String
    var result: String?
    var isError: Bool?
    var running: Bool { result == nil }
}

struct ChatMessage: Identifiable, Equatable {
    let id = UUID()
    let role: String // "user" | "assistant" | "system"
    var text: String
    var reasoning: String? = nil
    var toolCalls: [ChatToolCall] = []
    var streaming: Bool = false
}

struct ComposerAttachment: Identifiable, Equatable {
    let id = UUID()
    var kind: String // image | file | folder | link
    var label: String
    var value: String
}

struct LibraryItem: Codable, Identifiable, Hashable {
    var id: String
    var kind: String?
    var label: String
    var value: String
    var path: String?
    var dir: String?
    var size: Int?
    var modified: String?
    var ext: String?
    var sessionTitle: String?
}

struct LibraryResponse: Codable {
    var root: String?
    var images: [LibraryItem]
    var files: [LibraryItem]
    var links: [LibraryItem]
    var query: String?
    var total: Int?
}

struct LibraryPreview: Codable, Identifiable {
    var path: String
    var name: String?
    var size: Int?
    var ext: String?
    var modified: String?
    var kind: String?
    var content: String?
    var base64: String?
    var mime: String?
    var truncated: Bool?
    var too_large: Bool?
    var id: String { path }
}

struct InboxItem: Codable, Identifiable, Hashable {
    var id: String
    var title: String?
    var status: String?
    var state: String?
    var schedule: String?
    var last_run_at: String?
    var last_error: String?
    var unread: Bool?
}

struct InboxResponse: Codable {
    var items: [InboxItem]
    var unread: Int?
}

enum ToolsetCatalog {
    static let toolsets: [(id: String, title: String)] = [
        ("file", "文件（读/写/编辑/补丁/glob/grep）"),
        ("shell", "终端"),
        ("skills", "技能（列出/查看/管理）"),
        ("memory", "记忆"),
        ("agent", "智能体（委派）"),
        ("mcp", "MCP 工具"),
    ]
    static let permissions = ["read-only", "workspace-write", "danger-full-access"]
}

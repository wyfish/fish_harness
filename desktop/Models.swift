import Foundation

// MARK: - Flexible JSON value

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
    var cwd: String?
    var parent_id: String?
    var created_at: String?
    var updated_at: String?
    var message_count: Int?
    var pinned: Bool?
    var archived: Bool?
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
    var description: String?
    var model: String?
    var provider: String?
    var skills: [String]?
    var toolsets: [String]?
    var disabled_tools: [String]?
    var permission_mode: String?
    var workspace: String?
    var persona: String?
    var updated_at: String?
    var id: String { name }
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
    var id: String { name + "|" + (source ?? "") }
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

struct McpServer: Codable, Identifiable, Hashable {
    var name: String
    var enabled: Bool?
    var transport: String?
    var command: String?
    var url: String?
    var trust: String?
    var id: String { name }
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

struct ModelsInfo: Codable {
    var model: String?
    var provider: String?
    var list: [String]?
    var providers: [String]?
}

struct ProviderEntry: Codable, Hashable {
    var base_url: String?
    var key_env: String?
    var default_model: String?
    var models: [String]?
    var api_mode: String?
    var name: String?
}

struct ProvidersResponse: Codable {
    var providers: [String: ProviderEntry]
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

struct ChatMessage: Identifiable, Equatable {
    let id = UUID()
    let role: String // "user" | "assistant" | "system"
    var text: String
}

enum ToolsetCatalog {
    static let toolsets: [(id: String, title: String)] = [
        ("file", "File (read/write/edit/patch/glob/grep)"),
        ("shell", "Shell"),
        ("skills", "Skills (list/view/manage)"),
        ("memory", "Memory"),
        ("agent", "Agent (delegate)"),
        ("mcp", "MCP tools"),
    ]
    static let permissions = ["read-only", "workspace-write", "danger-full-access"]
}

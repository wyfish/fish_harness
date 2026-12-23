# Archive Ledger Guide — final-verification

Migrated from SKILL.md Archive Step (2026-07-28).

## Publication contract

The independent final verifier writes the lawful exit verdict first. The controller then invokes archive_ledger as a separate transition; final verification does not archive itself. Current archive_precheck requires exact COMPLETE/SATISFIED, current candidate/lane, nonempty evidence, route gate success and actual Green replay via state-relative green_contract_inputs. Do not treat historical conditional/waiver prose as a supported archive status.

Receipt schema 2 binds route, candidate, lane and every evidence file's digest. Canonical project .hermes/archive/<entry> is excluded workflow evidence and the only location accepted by historical watchdog authorization. External archives remain records. Historical signature validation skips only TTL after receipt/path verification; it cannot renew live write authority. A pre-commit receipt can match a later scanned commit only through its actual exported candidate fingerprint; an explicit recorded commit must match exactly.

Read back the published receipt and validate evidence digests before claiming archival success. Local receipt integrity does not authenticate reviewers or platform execution. Legacy list/show-readable archives are not automatically verified receipts.

## Input processing boundaries / 输入处理边界

Archive/watchdog metadata reads are limited to 16 MiB. Evidence hashing/copying streams at most 64 KiB per chunk, with 256 MiB per evidence file, 1 GiB total per evidence tree and 10,000 files; watchdog separately caps scanned state artifacts and archive receipts at 10,000. Metadata JSON rejects nesting beyond depth 100 (and parser recursion failures). File reads require regular files and reject symlinks, including parent components; evidence directory symlinks and nonregular entries such as FIFOs/devices fail closed rather than being followed or read indefinitely. Watchdog reports corrupt/unsafe input through structured diagnostics, `clean=false` and nonzero CLI exit.

These are input-processing budgets, **not disk hard quotas**, inode immutability or isolation from same-user mutation. Pinning descriptors and checking digests does not authenticate an identity. 元数据上限 16 MiB；单证据 256 MiB、单树合计 1 GiB、最多 10,000 文件，流式块最多 64 KiB。深层 JSON（深度 >100）、非普通文件与含符号链接路径失败关闭；这些是处理预算，不是磁盘硬配额、inode 不变性、同用户隔离或身份认证。

**Archive record includes:**
- All evidence files from the verification step
- Change metadata (route, timestamp, file count)
- Human-readable `archive-record.md` summary

**Archive commands:**
```bash
# List all archived changes
python3 workflow-shared-references/scripts/archive_ledger.py list --archive .hermes/archive/

# Show a specific archive
python3 workflow-shared-references/scripts/archive_ledger.py show <change-id> --archive .hermes/archive/

# JSON output for CI/scripts
python3 workflow-shared-references/scripts/archive_ledger.py list --archive .hermes/archive/ --json
```


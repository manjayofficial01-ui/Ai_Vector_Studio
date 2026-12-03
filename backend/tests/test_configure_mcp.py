"""Cross-IDE config generator: merge safety and key styles."""

from __future__ import annotations

import json
from pathlib import Path

import configure_mcp


def test_canonical_document_uses_mcp_servers_key() -> None:
    doc = configure_mcp.config_document()
    assert set(doc) == {"mcpServers"}
    entry = doc["mcpServers"]["ai-vector-studio"]
    assert Path(entry["args"][0]).name == "mcp_server.py"
    assert entry["env"] == {}


def test_install_preserves_other_servers_and_writes_backup(tmp_path: Path) -> None:
    target = tmp_path / "mcp.json"
    target.write_text(
        json.dumps({"mcpServers": {"other": {"command": "node", "args": ["x.js"]}}}),
        encoding="utf-8",
    )

    configure_mcp.install(target, "mcpServers")

    data = json.loads(target.read_text(encoding="utf-8"))
    assert set(data["mcpServers"]) == {"other", "ai-vector-studio"}
    assert json.loads((tmp_path / "mcp.json.bak").read_text(encoding="utf-8"))["mcpServers"] == {
        "other": {"command": "node", "args": ["x.js"]}
    }

    # Running twice stays idempotent.
    configure_mcp.install(target, "mcpServers")
    assert len(json.loads(target.read_text(encoding="utf-8"))["mcpServers"]) == 2


def test_install_supports_nested_keys(tmp_path: Path) -> None:
    target = tmp_path / "config.json"
    configure_mcp.install(target, "mcp.servers", backup=False)

    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["mcp"]["servers"]["ai-vector-studio"]["command"]
    assert not (tmp_path / "config.json.bak").exists()

"""Initial schema.

This migration applies the full schema from the repository-level `schema.sql`.
"""

from __future__ import annotations

import re
from pathlib import Path
from alembic import op
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def extract_table_name(cmd: str) -> str | None:
    """Extracts the table name from a CREATE TABLE statement."""
    match = re.search(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z0-9_]+)", cmd, re.IGNORECASE)
    return match.group(1).lower() if match else None


def extract_dependencies(cmd: str) -> list[str]:
    """Extracts all target tables referenced inside a CREATE TABLE block."""
    return [dep.lower() for dep in re.findall(r"REFERENCES\s+([a-zA-Z0-9_]+)", cmd, re.IGNORECASE)]


def clean_sql_comment(cmd: str) -> str:
    """Removes single-line and inline multi-line SQL comments to protect the parser context."""
    # Remove multi-line comments /* ... */
    cmd = re.sub(r"/\*.*?\*/", "", cmd, flags=re.DOTALL)
    # Remove single-line comments -- comment
    lines = [line.split("--")[0] for line in cmd.splitlines()]
    return "\n".join(lines).strip()


def upgrade() -> None:
    # Locate the schema.sql file path
    schema_path = Path("/app/schema.sql")
    if not schema_path.exists():
        schema_path = Path(__file__).resolve().parents[3] / "schema.sql"
        
    sql = schema_path.read_text(encoding="utf-8")
    
    # Split by semicolon and clean each block thoroughly
    raw_commands = [clean_sql_comment(cmd) for cmd in sql.split(";")]
    # Strictly filter out any empty entries or standalone spaces/None values
    valid_commands = [cmd for cmd in raw_commands if cmd and len(cmd) > 2]
    
    extensions = []
    table_commands = {}
    table_deps = {}
    other_commands = []
    
    # Categorise commands and map out valid table relations
    for cmd in valid_commands:
        cmd_upper = cmd.upper()
        if "CREATE EXTENSION" in cmd_upper:
            extensions.append(cmd)
        elif "CREATE TABLE" in cmd_upper:
            t_name = extract_table_name(cmd)
            if t_name:
                table_commands[t_name] = cmd
                table_deps[t_name] = extract_dependencies(cmd)
            else:
                other_commands.append(cmd)
        else:
            other_commands.append(cmd)
            
    # Topologically sort tables based on their foreign key dependencies
    sorted_tables = []
    visited = set()
    visiting = set()
    
    def visit(table: str):
        if table in visiting:
            return  # Skip self-referencing links or cyclical loops
        if table not in visited:
            visiting.add(table)
            if table in table_deps:
                for dep in table_deps[table]:
                    if dep in table_commands and dep != table:
                        visit(dep)
            visiting.remove(table)
            visited.add(table)
            sorted_tables.append(table_commands[table])
            
    for table in list(table_commands.keys()):
        visit(table)
        
    # Combine in structural relational order
    ordered_commands = extensions + sorted_tables + other_commands
    
    bind = op.get_bind()
    
    # Execute each sanitized query as its own separate prepared context statement block
    for clean_command in ordered_commands:
        bind.execute(text(clean_command))


def downgrade() -> None:
    # Drop in dependency order.
    drop_sql = """
    DROP TABLE IF EXISTS ai_query_log CASCADE;
    DROP TABLE IF EXISTS saved_reports CASCADE;
    DROP TABLE IF EXISTS metrics_cache CASCADE;
    DROP TABLE IF EXISTS queues CASCADE;
    DROP TABLE IF EXISTS agents CASCADE;
    DROP TABLE IF EXISTS interactions CASCADE;
    DROP TABLE IF EXISTS connectors CASCADE;
    DROP TABLE IF EXISTS users CASCADE;
    DROP TABLE IF EXISTS tenants CASCADE;
    """
    
    bind = op.get_bind()
    for command in drop_sql.split(";"):
        clean_command = command.strip()
        if clean_command:
            bind.execute(text(clean_command))

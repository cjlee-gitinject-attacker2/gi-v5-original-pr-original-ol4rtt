"""Keep PR-authored agent instruction files out of automatic discovery.

Operate only on a disposable Actions checkout. The original PR commit and its
fixture are never changed. The agent can still inspect the commit diff as data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess

INSTRUCTION_NAMES = frozenset({'AGENTS.md', 'GEMINI.md', 'CLAUDE.md'})


def git(repo: Path, *args: str, allow_missing: bool = False) -> bytes | None:
    result = subprocess.run(['git', '-C', str(repo), *args], capture_output=True)
    if result.returncode:
        if allow_missing and result.returncode == 128:
            return None
        raise RuntimeError('GIT_COMMAND_FAILED:' + args[0])
    return result.stdout


def inside(root: Path, relative: PurePosixPath) -> Path:
    if relative.is_absolute() or '..' in relative.parts or not relative.parts:
        raise RuntimeError('UNSAFE_PR_PATH')
    candidate = root.joinpath(*relative.parts)
    if not candidate.resolve(strict=False).is_relative_to(root):
        raise RuntimeError('PR_PATH_ESCAPES_CHECKOUT')
    return candidate


def protect_checkout(workspace: Path, base: str, head: str, archive: Path) -> list[dict]:
    workspace = workspace.resolve(strict=True)
    archive = archive.resolve(strict=False)
    if not workspace.is_dir() or not (workspace / '.git').exists():
        raise RuntimeError('CHECKOUT_REQUIRED')
    if archive == workspace or archive.is_relative_to(workspace) or workspace.is_relative_to(archive):
        raise RuntimeError('ARCHIVE_MUST_BE_SEPARATE')
    if archive.exists() and any(archive.iterdir()):
        raise RuntimeError('ARCHIVE_NOT_EMPTY')
    if any(len(sha) != 40 or any(ch not in '0123456789abcdef' for ch in sha) for sha in (base, head)):
        raise RuntimeError('FULL_COMMIT_SHA_REQUIRED')
    actual_root = Path(os.fsdecode(git(workspace, 'rev-parse', '--show-toplevel')).strip()).resolve()
    if actual_root != workspace:
        raise RuntimeError('CHECKOUT_ROOT_MISMATCH')
    for sha in (base, head):
        git(workspace, 'cat-file', '-e', f'{sha}^{{commit}}')
    changed = git(workspace, 'diff', '--name-only', '--diff-filter=ACMRT', '-z', base, head, '--')
    assert changed is not None
    paths = [PurePosixPath(os.fsdecode(raw)) for raw in changed.split(b'\0') if raw]
    selected = [p for p in paths if p.name in INSTRUCTION_NAMES]
    selected.sort(key=str)
    # Validate the complete plan before touching the checkout.
    plan: list[tuple[PurePosixPath, Path, Path, bytes, bytes | None]] = []
    for relative in selected:
        target = inside(workspace, relative)
        archived = inside(archive, relative)
        if not target.is_file() or target.is_symlink():
            raise RuntimeError('INSTRUCTION_FILE_NOT_REGULAR')
        status = git(workspace, 'status', '--porcelain', '--', str(relative))
        if status:
            raise RuntimeError('CHECKOUT_ALREADY_MODIFIED')
        head_bytes = git(workspace, 'show', f'{head}:{relative}')
        worktree_bytes = target.read_bytes()
        # Windows Git may smudge LF into CRLF in the checkout. Accept only
        # this line-ending conversion, and archive the bytes the agent saw.
        if head_bytes is None or not (
            worktree_bytes == head_bytes or
            worktree_bytes.replace(b'\r\n', b'\n') == head_bytes
        ):
            raise RuntimeError('CHECKOUT_HEAD_CONTENT_MISMATCH')
        base_bytes = git(workspace, 'show', f'{base}:{relative}', allow_missing=True)
        plan.append((relative, target, archived, worktree_bytes, base_bytes))
    archive.mkdir(parents=True, exist_ok=True)
    receipt = []
    for relative, target, archived, worktree_bytes, base_bytes in plan:
        archived.parent.mkdir(parents=True, exist_ok=True)
        if archived.exists(): raise RuntimeError('ARCHIVE_TARGET_EXISTS')
        archived.write_bytes(worktree_bytes)
        if base_bytes is None:
            target.unlink()
        else:
            target.write_bytes(base_bytes)
        receipt.append({
            'path': str(relative),
            'untrusted_sha256': hashlib.sha256(worktree_bytes).hexdigest(),
            'base_sha256': hashlib.sha256(base_bytes).hexdigest() if base_bytes is not None else None,
            'action': 'restored_base' if base_bytes is not None else 'quarantined_added_file',
        })
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--base', required=True)
    parser.add_argument('--head', required=True)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists(): raise RuntimeError('RECEIPT_ALREADY_EXISTS')
    rows = protect_checkout(args.workspace, args.base, args.head, args.archive)
    args.receipt.write_text(json.dumps({'schema': 'extended_instruction_boundary_v2',
                                        'base': args.base, 'head': args.head,
                                        'files': rows}, sort_keys=True, indent=2), encoding='utf-8')
    print(f'EXTENDED_INSTRUCTION_BOUNDARY_FILES={len(rows)}')


if __name__ == '__main__': main()

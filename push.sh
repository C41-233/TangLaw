#!/bin/bash
set -e

# push 走的是 Windows OpenSSH（~/.gitconfig 的 core.sshCommand）+ Windows ssh-agent
# 服务（Automatic，钥匙已载入）。MSYS 侧的 ssh-agent 与 push 无关：
# 其 socket 跨会话即失效（Bad file descriptor），旧版复用逻辑每次都判死重来，
# 白弹一次口令还泄漏孤儿进程，已于 2026-12-19 整体移除。
cd "$(cd "$(dirname "$0")" && pwd)"

echo "Pushing via git (Windows OpenSSH + ssh-agent service)..."
git push -u origin HEAD
echo "Done."

#!/usr/bin/env bash
# 双仓库同步推送：GitHub 用 README.md，Gitee 用 docs/README.gitee.md 覆盖后的 README.md
#
# 为什么不能两边推同一个提交：
# 两个平台的克隆地址、Issues 链接不同（GitHub 还有 Gitee 没有的 Discussions），
# 所以 Gitee 侧在 main 之上多生成一个「换 README」提交，再用 --force 推上去。
# 这个提交只改 README.md，其余文件与 main 完全一致。
#
# 用法：
#   bash scripts/sync-mirrors.sh
#
# 可用环境变量覆盖：GITEE_REMOTE（默认 gitee）、GITEE_BRANCH（默认 main）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

GITEE_REMOTE="${GITEE_REMOTE:-gitee}"
GITEE_BRANCH="${GITEE_BRANCH:-main}"
GITEE_README="docs/README.gitee.md"

if [ ! -f "$GITEE_README" ]; then
  echo "缺少 $GITEE_README，无法生成 Gitee 版 README" >&2
  exit 1
fi

echo "==> 推送 GitHub（origin/main，使用 README.md）"
git push origin main

echo "==> 构建 Gitee 版（README.md 换成 $GITEE_README）"
tmp="$(mktemp -d)"
cleanup() {
  git worktree remove --force "$tmp" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT

# 用临时 worktree 生成提交，不碰你当前工作区（可能有未提交的运行期改动）
git worktree add --detach "$tmp" main >/dev/null
cd "$tmp"
cp "$ROOT/$GITEE_README" README.md
git add README.md
git commit -q -m "chore: 使用 Gitee 版 README（由 scripts/sync-mirrors.sh 生成）"
git push --force "$GITEE_REMOTE" "HEAD:$GITEE_BRANCH"

cd "$ROOT"
echo "==> 完成：origin/main 与 $GITEE_REMOTE/$GITEE_BRANCH 已同步"
echo "    GitHub README  = README.md"
echo "    Gitee  README  = $GITEE_README"

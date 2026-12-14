#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

outputs=(out/index.html out/details.json out/defense.json out/sitemap.xml)
message="chore: publish collected goalkeeper statistics"

if [[ "$(git branch --show-current)" != main ]]; then
  echo "main 브랜치에서 실행하세요." >&2
  exit 1
fi

remote_ref=$(git ls-remote --exit-code origin refs/heads/main)
read -r remote_commit _ <<< "$remote_ref"
commit=$(git rev-parse HEAD)

if [[ "$commit" == "$remote_commit" ]]; then
  if git diff --quiet HEAD -- "${outputs[@]}"; then
    echo "게시할 수집 결과 변경이 없습니다."
    exit 0
  fi
  for output in "${outputs[@]}"; do
    if [[ ! -f "$output" || ! -s "$output" || -L "$output" ]]; then
      echo "$output 파일을 확인하세요. build/export가 완료되어야 합니다." >&2
      exit 1
    fi
    if ! git diff --quiet -- "$output" && ! git diff --cached --quiet -- "$output"; then
      echo "$output 파일의 스테이징된 내용과 작업본이 다릅니다. 먼저 확인하세요." >&2
      exit 1
    fi
  done
  git diff --check HEAD -- "${outputs[@]}"
  git commit --only -m "$message" -- "${outputs[@]}"
  commit=$(git rev-parse HEAD)
fi

# 푸시 실패 후 재실행해도 원격 main 바로 위의 산출물 커밋 하나만 보낸다.
if [[ "$(git rev-list --parents -1 "$commit")" != "$commit $remote_commit" ||
      "$(git log -1 --format=%s "$commit")" != "$message" ]] ||
   ! git diff --quiet "$remote_commit" "$commit" -- . "${outputs[@]/#/:(exclude)}"; then
  echo "로컬 main과 origin/main 사이에 수집 결과 외의 커밋이 있거나 브랜치가 갈라졌습니다." >&2
  exit 1
fi

git push --no-follow-tags origin "$commit:refs/heads/main"
if ! git diff --quiet "$commit" -- "${outputs[@]}"; then
  echo "로컬에 추가 수집 결과 변경이 있습니다. publish.sh를 다시 실행하세요."
fi

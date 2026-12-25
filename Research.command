#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
if [[ ! -f corpus.db ]]; then
  python3 -m research_engine build corpus.db
fi
ulimit -c 0
if ! python3 -m research_engine desktop corpus.db; then
  python3 -m research_engine console corpus.db
fi

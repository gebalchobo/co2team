#!/bin/bash
# 촉매 결과를 공개키로 암호화 — 개인키를 가진 사람만 풀 수 있음. 사용법: ./encrypt.sh [갈래]
set -e; cd "$(dirname "$0")"; mkdir -p data_enc; L=${1:-${LANE:-all}}
if [ "$L" = all ]; then PAT="log.jsonl champions.jsonl team.log"; else PAT="log_$L.jsonl champions_$L.jsonl team_$L.log redteam_playbook_$L.md vault_$L.jsonl log2_$L.jsonl log3_$L.jsonl atom2_cache.json"; fi
FILES=$(cd data && ls $PAT 2>/dev/null || true); [ -z "$FILES" ] && exit 0
K=$(mktemp); openssl rand -hex 32 > "$K"
tar -C data -czf - $FILES | openssl enc -aes-256-cbc -pbkdf2 -salt -pass file:"$K" -out data_enc/results_$L.tar.enc
openssl pkeyutl -encrypt -pubin -inkey results_pub.pem -pkeyopt rsa_padding_mode:oaep -in "$K" -out data_enc/results_$L.key.enc
rm -f "$K"

#!/bin/bash
# 촉매 결과를 공개키로 암호화 — 개인키를 가진 사람(주인님·클로드)만 풀 수 있음
set -e; cd "$(dirname "$0")"; mkdir -p data_enc
FILES=$(cd data && ls log.jsonl champions.jsonl team.log 2>/dev/null || true)
[ -z "$FILES" ] && exit 0
K=$(mktemp); openssl rand -hex 32 > "$K"
tar -C data -czf - $FILES | openssl enc -aes-256-cbc -pbkdf2 -salt -pass file:"$K" -out data_enc/results.tar.enc
openssl pkeyutl -encrypt -pubin -inkey results_pub.pem -pkeyopt rsa_padding_mode:oaep -in "$K" -out data_enc/results.key.enc
rm -f "$K"

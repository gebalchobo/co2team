#!/bin/bash
# 사용법: ./decrypt.sh 개인키.pem 풀어놓을폴더
set -e; K=$(mktemp)
openssl pkeyutl -decrypt -inkey "$1" -pkeyopt rsa_padding_mode:oaep -in data_enc/results.key.enc -out "$K"
mkdir -p "$2"; openssl enc -d -aes-256-cbc -pbkdf2 -pass file:"$K" -in data_enc/results.tar.enc | tar -C "$2" -xzf -; rm -f "$K"

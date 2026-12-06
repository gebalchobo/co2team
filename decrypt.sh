#!/bin/bash
# 사용법: ./decrypt.sh 개인키.pem 풀어놓을폴더  (모든 갈래 결과를 풂)
set -e; mkdir -p "$2"
for E in data_enc/results*.tar.enc; do
  KE=${E%.tar.enc}.key.enc; [ -f "$KE" ] || KE=data_enc/results.key.enc
  K=$(mktemp); openssl pkeyutl -decrypt -inkey "$1" -pkeyopt rsa_padding_mode:oaep -in "$KE" -out "$K"
  openssl enc -d -aes-256-cbc -pbkdf2 -pass file:"$K" -in "$E" | tar -C "$2" -xzf -; rm -f "$K"
done

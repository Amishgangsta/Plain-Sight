#!/usr/bin/env bash
# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
# ============================================================
# A small tea shop: keeps the stock in a file and takes orders.

set -euo pipefail
source "lib/colors.sh"

readonly SHOP_NAME="Corner Tea"
STOCK_FILE="${STOCK_FILE:-$HOME/stock.txt}"
declare -A prices=([green]=4 [black]=3)
orders=()
total=0

# Writes one line about what happened.
log() {
    local message="$1"
    printf '%s %s\n' "$(date +%H:%M)" "$message" >> shop.log
}

die() {
    echo "error: $*" >&2
    exit 1
}

load_stock() {
    if [[ ! -f "$STOCK_FILE" ]]; then
        log "no stock file, starting a new one"
        : > "$STOCK_FILE"
        return 0
    fi
    while IFS=: read -r name count; do
        [[ -z "$name" ]] && continue
        echo "$name has $count left"
    done < "$STOCK_FILE"
}

price_of() {
    local tea=$1
    echo "${prices[$tea]:-0}"
}

add_order() {
    local tea="$1" amount="${2:-1}"
    local price
    price=$(price_of "$tea")
    if (( price == 0 )); then
        log "unknown tea: $tea"
        return 1
    elif (( amount > 10 )); then
        echo "That is a large order."
    else
        echo "Thank you."
    fi
    orders+=("$tea")
    total=$(( total + price * amount ))
}

show_orders() {
    for tea in "${orders[@]}"; do
        echo "- ${tea^}"
    done
    echo "Orders: ${#orders[@]}, total: $total"
}

cleanup() {
    rm -f "$tmp"
}

usage() {
    cat <<USAGE
Usage: $0 [-v] tea...
USAGE
}

main() {
    local verbose=0
    while getopts "vh" option; do
        case "$option" in
            v) verbose=1 ;;
            h) usage; exit 0 ;;
            *) die "unknown option" ;;
        esac
    done
    shift $(( OPTIND - 1 ))

    command -v curl >/dev/null 2>&1 || die "curl is needed"
    mkdir -p "$HOME/.teashop"
    tmp=$(mktemp)
    trap cleanup EXIT

    load_stock
    for tea in "$@"; do
        add_order "$tea" 2 || echo "Skipped $tea"
    done
    show_orders

    if ! grep -q "green" "$STOCK_FILE"; then
        echo "Green tea is out of stock." | tee -a shop.log
    fi
    local count
    count=$(wc -l < "$STOCK_FILE")
    [ "$count" -gt 0 ] && log "$count kinds of tea in $SHOP_NAME"
}

main "$@"

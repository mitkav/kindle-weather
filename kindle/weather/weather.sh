#!/bin/sh
# Kindle 4 standalone multi-page weather display script (Zgornje Gameljne, Ljubljana & Smucisca)
# Must have UNIX LF line endings.

BASE_URL="https://raw.githubusercontent.com/mitkav/kindle-weather/main/output"
TOTAL_PAGES=7
SLEEP_SECONDS=3600
IDLE_TIMEOUT=60
WORK_DIR="/mnt/us/weather"
CURL_BIN="/tmp/weather-curl"
CACERT="$WORK_DIR/cacert.pem"
LOG="$WORK_DIR/weather.log"

log_msg() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') $1" >> "$LOG"
}

trim_log() {
    if [ -f "$LOG" ]; then
        tail -n 200 "$LOG" > /tmp/weather.log.tmp 2>/dev/null && mv /tmp/weather.log.tmp "$LOG"
    fi
}

ensure_curl() {
    if [ ! -x "$CURL_BIN" ]; then
        if [ ! -f "$WORK_DIR/curl" ]; then
            log_msg "ERROR: missing $WORK_DIR/curl"
            eips 2 38 "ERR: manjka $WORK_DIR/curl"
            return 1
        fi
        cp "$WORK_DIR/curl" "$CURL_BIN"
        chmod 755 "$CURL_BIN"
    fi
    return 0
}

has_route() {
    route -n 2>/dev/null | grep -q '^0\.0\.0\.0' && return 0
    ip route 2>/dev/null | grep -q '^default' && return 0
    return 1
}

wait_for_route() {
    SECS="$1"
    i=0
    while [ "$i" -lt "$SECS" ]; do
        has_route && return 0
        sleep 1
        i=$((i + 1))
    done
    return 1
}

wifi_up() {
    lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null || true
    lipc-set-prop com.lab126.wifid enable 1 2>/dev/null || true
    wait_for_route 20 && return 0

    log_msg "WARN: Wi-Fi retry via wpa_cli/wifid"
    wpa_cli -i wlan0 reconnect >/dev/null 2>&1 || true
    wait_for_route 10 && return 0

    /etc/init.d/wifid restart >/dev/null 2>&1 || true
    sleep 3
    lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null || true
    lipc-set-prop com.lab126.wifid enable 1 2>/dev/null || true
    wait_for_route 25 && return 0

    return 1
}

wifi_down() {
    lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null || true
    lipc-set-prop com.lab126.wifid enable 0 2>/dev/null || true
    sleep 5
}

show_battery_if_low() {
    BAT=$(gasgauge-info -s 2>/dev/null | tr -dc '0-9')
    if [ -n "$BAT" ] && [ "$BAT" -lt 15 ]; then
        eips 34 38 "BAT NIZKA: ${BAT}%"
    fi
}

page_remote_name() {
    if [ "$1" -eq 1 ]; then
        echo "weather.png"
    else
        echo "page-${1}.png"
    fi
}

page_local_path() {
    echo "/tmp/weather_p${1}.png"
}

fetch_all_pages() {
    ensure_curl || return 1
    if [ ! -f "$CACERT" ]; then
        log_msg "ERROR: missing $CACERT"
        eips 2 38 "ERR: manjka cacert.pem"
        return 1
    fi

    TS=$(date +%s)
    OK_COUNT=0
    p=1
    while [ "$p" -le "$TOTAL_PAGES" ]; do
        RNAME=$(page_remote_name "$p")
        LPATH=$(page_local_path "$p")
        TMP_PATH="/tmp/weather_p${p}.tmp"
        FETCH_URL="${BASE_URL}/${RNAME}?t=${TS}"

        if "$CURL_BIN" -fsSL --connect-timeout 20 --max-time 45 --cacert "$CACERT" -o "$TMP_PATH" "$FETCH_URL" 2>>"$LOG"; then
            SIZE=$(wc -c < "$TMP_PATH" 2>/dev/null | tr -dc '0-9')
            if [ -n "$SIZE" ] && [ "$SIZE" -gt 1000 ]; then
                mv "$TMP_PATH" "$LPATH"
                OK_COUNT=$((OK_COUNT + 1))
            else
                rm -f "$TMP_PATH"
            fi
        else
            rm -f "$TMP_PATH"
        fi
        p=$((p + 1))
    done

    if [ "$OK_COUNT" -gt 0 ]; then
        log_msg "OK: fetched ${OK_COUNT}/${TOTAL_PAGES} pages"
        return 0
    fi

    log_msg "WARN: fetch failed (0/${TOTAL_PAGES} pages)"
    eips 2 38 "Napaka prenosa ($(date '+%H:%M')) - poskusim znova"
    return 1
}

draw_page() {
    PAGE="$1"
    FULL_CLEAR="${2:-0}"
    IMG=$(page_local_path "$PAGE")
    if [ ! -f "$IMG" ]; then
        IMG=$(page_local_path 1)
    fi
    if [ -f "$IMG" ]; then
        eips -c
        if [ "$FULL_CLEAR" = "1" ]; then
            eips -c
        fi
        eips -f -g "$IMG"
        show_battery_if_low
        return 0
    fi
    eips 2 38 "Stran ${PAGE} ni na voljo"
    return 1
}

enable_button_wakeup() {
    for wf in \
        /sys/class/input/input*/device/power/wakeup \
        /sys/devices/platform/*keypad*/power/wakeup \
        /sys/devices/platform/*fiveway*/power/wakeup \
        /sys/devices/platform/*button*/power/wakeup; do
        [ -w "$wf" ] && echo enabled > "$wf" 2>/dev/null || true
    done
}

read_key_with_timeout() {
    SECS="$1"
    OUT_FILE="/tmp/weather_key_out"
    rm -f "$OUT_FILE"

    /usr/bin/waitforkey > "$OUT_FILE" 2>/dev/null &
    WK_PID=$!

    (
        trap 'kill "$S_PID" 2>/dev/null; exit 0' TERM INT
        sleep "$SECS" &
        S_PID=$!
        wait "$S_PID" 2>/dev/null
        kill "$WK_PID" 2>/dev/null || true
    ) &
    WATCHDOG_PID=$!

    wait "$WK_PID" 2>/dev/null
    RC=$?

    kill "$WATCHDOG_PID" 2>/dev/null || true
    wait "$WATCHDOG_PID" 2>/dev/null || true

    if [ "$RC" -eq 0 ] && [ -s "$OUT_FILE" ]; then
        cat "$OUT_FILE"
        rm -f "$OUT_FILE"
        return 0
    fi
    rm -f "$OUT_FILE"
    return 1
}

rtc_sleep() {
    SECS="$1"
    sync

    if command -v rtcwake >/dev/null 2>&1 && [ -e /dev/rtc1 ]; then
        log_msg "Sleep: rtcwake rtc1 ${SECS}s"
        if rtcwake -d /dev/rtc1 -m mem -s "$SECS" >>"$LOG" 2>&1; then
            log_msg "Woke up from rtcwake"
            return 0
        fi
        log_msg "WARN: rtcwake failed, trying sysfs wakealarm"
    fi

    RTC_DIR=""
    if [ -w /sys/class/rtc/rtc1/wakealarm ]; then
        RTC_DIR="/sys/class/rtc/rtc1"
    elif [ -w /sys/class/rtc/rtc0/wakealarm ]; then
        RTC_DIR="/sys/class/rtc/rtc0"
    fi

    if [ -n "$RTC_DIR" ]; then
        echo enabled > "$RTC_DIR/device/power/wakeup" 2>/dev/null || true
        echo enabled > /sys/devices/platform/mxc_rtc.0/power/wakeup 2>/dev/null || true

        RTC_NOW=$(cat "$RTC_DIR/since_epoch" 2>/dev/null | tr -dc '0-9')
        [ -z "$RTC_NOW" ] && RTC_NOW=$(date +%s)
        TARGET=$((RTC_NOW + SECS))

        echo 0 > "$RTC_DIR/wakealarm"
        echo "$TARGET" > "$RTC_DIR/wakealarm"
        ARMED=$(cat "$RTC_DIR/wakealarm" 2>/dev/null | tr -dc '0-9')
        log_msg "Sleep: $RTC_DIR now=$RTC_NOW target=$TARGET armed=$ARMED"

        sync
        sleep 1
        echo mem > /sys/power/state
        log_msg "Woke up from mem sleep"
        return 0
    fi

    log_msg "WARN: rtcwake/wakealarm unavailable, falling back to sleep"
    sleep "$SECS"
}

run_once() {
    log_msg "Mode: once"
    if ! wifi_up; then
        log_msg "WARN: Wi-Fi did not connect"
        eips 2 38 "Wi-Fi ni povezan - preveri omrezje"
        return 1
    fi
    sleep 2
    if fetch_all_pages; then
        draw_page 1 1
        return 0
    fi
    return 1
}

run_start() {
    trim_log
    log_msg "Mode: start standalone 7-page loop"
    eips -c
    eips 2 2 "Zaganjam Vreme (7 strani)..."
    eips 2 4 "Povezujem Wi-Fi..."

    /etc/init.d/framework stop >/dev/null 2>&1 || true
    /etc/init.d/powerd stop >/dev/null 2>&1 || true

    CURRENT_PAGE=1
    NEXT_FETCH_TS=0

    while true; do
        if [ -f "$WORK_DIR/STOP" ]; then
            rm -f "$WORK_DIR/STOP"
            log_msg "STOP flag detected, rebooting"
            reboot
            exit 0
        fi

        NOW=$(date +%s)
        if [ "$NOW" -ge "$NEXT_FETCH_TS" ]; then
            if wifi_up; then
                sleep 2
                if fetch_all_pages; then
                    CURRENT_PAGE=1
                    draw_page 1 1
                fi
            else
                log_msg "WARN: Wi-Fi timeout"
                eips 2 38 "Wi-Fi brez povezave ($(date '+%H:%M'))"
            fi
            wifi_down
            NEXT_FETCH_TS=$(( $(date +%s) + SLEEP_SECONDS ))
        fi

        if [ -x /usr/bin/waitforkey ]; then
            while true; do
                if [ -f "$WORK_DIR/STOP" ]; then
                    break
                fi
                KEYLINE=$(read_key_with_timeout "$IDLE_TIMEOUT") || break
                set -- $KEYLINE
                CODE="$1"
                STATE="${2:-1}"
                if [ "$STATE" = "0" ] || [ "$STATE" = "2" ]; then
                    continue
                fi
                case "$CODE" in
                    104|191|106|108)
                        CURRENT_PAGE=$(( (CURRENT_PAGE % TOTAL_PAGES) + 1 ))
                        draw_page "$CURRENT_PAGE" 0
                        ;;
                    193|109|105|103)
                        CURRENT_PAGE=$(( ((CURRENT_PAGE + TOTAL_PAGES - 2) % TOTAL_PAGES) + 1 ))
                        draw_page "$CURRENT_PAGE" 0
                        ;;
                    102|158)
                        CURRENT_PAGE=1
                        draw_page 1 1
                        ;;
                    194|139)
                        eips 2 38 "Osvezujem vse strani..."
                        if wifi_up; then
                            sleep 2
                            fetch_all_pages
                        fi
                        wifi_down
                        NEXT_FETCH_TS=$(( $(date +%s) + SLEEP_SECONDS ))
                        draw_page "$CURRENT_PAGE" 1
                        ;;
                esac
            done
        fi

        REMAIN=$((NEXT_FETCH_TS - $(date +%s)))
        if [ "$REMAIN" -gt 15 ]; then
            enable_button_wakeup
            rtc_sleep "$REMAIN"
            sleep 1
        fi
    done
}

run_diag() {
    log_msg "Mode: diag"
    eips -c
    eips 2 2 "=== VREME DIAGNOSTIKA ==="
    ensure_curl
    if [ -x "$CURL_BIN" ]; then
        CVER=$("$CURL_BIN" --version 2>/dev/null | head -n 1 | cut -c1-42)
        eips 2 4 "curl: OK ($CVER)"
    else
        eips 2 4 "curl: NAPAKA"
    fi

    if [ -x /usr/bin/waitforkey ]; then
        eips 2 6 "waitforkey: OK"
    else
        eips 2 6 "waitforkey: MANJKA"
    fi

    BAT=$(gasgauge-info -s 2>/dev/null || echo "?")
    eips 2 8 "Baterija: $BAT"

    RTC1_EP=$(cat /sys/class/rtc/rtc1/since_epoch 2>/dev/null || echo "-")
    SYS_EP=$(date +%s)
    eips 2 10 "rtc1=$RTC1_EP sys=$SYS_EP"

    eips 2 12 "Testiram Wi-Fi..."
    if wifi_up; then
        IP=$(ifconfig wlan0 2>/dev/null | awk '/inet addr/{print $2}' | cut -d: -f2)
        eips 2 14 "Wi-Fi: OK ($IP)"
        if "$CURL_BIN" -fsSL --connect-timeout 15 --cacert "$CACERT" -o /tmp/weather_diag.png "${BASE_URL}/weather.png?t=$(date +%s)" 2>>"$LOG" \
           && "$CURL_BIN" -fsSL --connect-timeout 15 --cacert "$CACERT" -o /tmp/weather_diag2.png "${BASE_URL}/page-2.png?t=$(date +%s)" 2>>"$LOG"; then
            SZ=$(wc -c < /tmp/weather_diag.png | tr -dc '0-9')
            SZ2=$(wc -c < /tmp/weather_diag2.png | tr -dc '0-9')
            eips 2 16 "GitHub PNG: OK (p1=${SZ}B, p2=${SZ2}B)"
            rm -f /tmp/weather_diag.png /tmp/weather_diag2.png
        else
            eips 2 16 "GitHub PNG: NAPAKA (glej weather.log)"
        fi
    else
        eips 2 14 "Wi-Fi: NI POVEZAN"
    fi
    eips 2 19 "Pritisni Home ali tipko za nazaj."
}

case "${1:-once}" in
    once)
        run_once
        ;;
    start)
        run_start
        ;;
    diag)
        run_diag
        ;;
    *)
        echo "Usage: $0 {once|start|diag}"
        exit 1
        ;;
esac

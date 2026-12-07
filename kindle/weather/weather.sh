#!/bin/sh
# Kindle 4 standalone weather display script (Zgornje Gameljne & Smucisca)
# Must have UNIX LF line endings.

IMAGE_URL="https://raw.githubusercontent.com/mitkav/kindle-weather/main/output/weather.png"
SLEEP_SECONDS=3600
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

fetch_and_draw() {
    ensure_curl || return 1
    if [ ! -f "$CACERT" ]; then
        log_msg "ERROR: missing $CACERT"
        eips 2 38 "ERR: manjka cacert.pem"
        return 1
    fi

    FETCH_URL="${IMAGE_URL}?t=$(date +%s)"
    if "$CURL_BIN" -fsSL --connect-timeout 20 --max-time 45 --cacert "$CACERT" -o /tmp/weather_new.png "$FETCH_URL" 2>>"$LOG"; then
        SIZE=$(wc -c < /tmp/weather_new.png 2>/dev/null | tr -dc '0-9')
        if [ -n "$SIZE" ] && [ "$SIZE" -gt 1000 ]; then
            mv /tmp/weather_new.png /tmp/weather.png
            eips -c
            eips -c
            eips -f -g /tmp/weather.png
            show_battery_if_low
            log_msg "OK: rendered ${SIZE} bytes"
            return 0
        fi
    fi

    log_msg "WARN: fetch failed"
    eips 2 38 "Napaka prenosa ($(date '+%H:%M')) - poskusim znova"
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
    fetch_and_draw
}

run_start() {
    trim_log
    log_msg "Mode: start standalone loop"
    eips -c
    eips 2 2 "Zaganjam Vreme (Zg. Gameljne)..."
    eips 2 4 "Povezujem Wi-Fi..."

    /etc/init.d/framework stop >/dev/null 2>&1 || true
    /etc/init.d/powerd stop >/dev/null 2>&1 || true

    while true; do
        if [ -f "$WORK_DIR/STOP" ]; then
            rm -f "$WORK_DIR/STOP"
            log_msg "STOP flag detected, rebooting"
            reboot
            exit 0
        fi

        if wifi_up; then
            sleep 2
            fetch_and_draw
        else
            log_msg "WARN: Wi-Fi timeout"
            eips 2 38 "Wi-Fi brez povezave ($(date '+%H:%M'))"
        fi

        wifi_down
        rtc_sleep "$SLEEP_SECONDS"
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

    BAT=$(gasgauge-info -s 2>/dev/null || echo "?")
    eips 2 6 "Baterija: $BAT"

    RTC1_EP=$(cat /sys/class/rtc/rtc1/since_epoch 2>/dev/null || echo "-")
    SYS_EP=$(date +%s)
    eips 2 8 "rtc1=$RTC1_EP sys=$SYS_EP"

    eips 2 10 "Testiram Wi-Fi..."
    if wifi_up; then
        IP=$(ifconfig wlan0 2>/dev/null | awk '/inet addr/{print $2}' | cut -d: -f2)
        eips 2 12 "Wi-Fi: OK ($IP)"
        if "$CURL_BIN" -fsSL --connect-timeout 15 --cacert "$CACERT" -o /tmp/weather_diag.png "${IMAGE_URL}?t=$(date +%s)" 2>>"$LOG"; then
            SZ=$(wc -c < /tmp/weather_diag.png | tr -dc '0-9')
            eips 2 14 "GitHub PNG: OK (${SZ} B)"
            rm -f /tmp/weather_diag.png
        else
            eips 2 14 "GitHub PNG: NAPAKA (glej weather.log)"
        fi
    else
        eips 2 12 "Wi-Fi: NI POVEZAN"
    fi
    eips 2 17 "Pritisni Home ali tipko za nazaj."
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

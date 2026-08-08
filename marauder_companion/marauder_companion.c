#include <furi.h>
#include <furi_hal.h>
#include <furi_hal_serial.h>
#include <gui/gui.h>
#include <gui/view_dispatcher.h>
#include <gui/scene_manager.h>
#include <gui/modules/submenu.h>
#include <gui/modules/text_box.h>
#include <gui/modules/popup.h>
#include <input/input.h>
#include <notification/notification_messages.h>
#include <string.h>
#include <stdlib.h>

/*
 * marauder_companion.c — Warfare Survival Suite
 * ──────────────────────────────────────────────
 * Full Flipper Zero control interface for ESP32 Marauder via UART.
 * Sends commands, parses output, displays results.
 *
 * Marauder project: github.com/justcallmekoko/ESP32Marauder
 * UART: 115200 baud, TX→pin1, RX→pin3 (dev board header)
 *
 * Commands supported:
 *   scanap       — Scan WiFi Access Points
 *   scansta      — Scan WiFi Stations (clients)
 *   sniffdeauth  — Sniff deauth frames passively
 *   deauth       — Send deauth to selected AP
 *   scanbt       — Scan Bluetooth devices
 *   sniffpmkid   — Sniff PMKID handshakes
 *   channel <n>  — Set WiFi channel (1-13)
 *   wardrive     — GPS wardrive mode (if GPS attached)
 *   clearap      — Clear AP list
 *   select ap <n>— Select AP by index
 *   stopscan     — Stop current scan
 */

#define UART_BAUD       115200
#define RX_BUF_SIZE     512
#define OUTPUT_SIZE     2048
#define MAX_APS         32
#define MAX_CMD_LEN     64

// ── Scenes ────────────────────────────────────────────────────
typedef enum {
    SceneMain,
    SceneWiFiScan,
    SceneDeauth,
    SceneBTScan,
    SceneSniff,
    SceneOutput,
    SceneCount,
} MarauderScene;

// ── Menu items ────────────────────────────────────────────────
typedef enum {
    MenuWiFiScan = 0,
    MenuDeauth,
    MenuBTScan,
    MenuSniffDeauth,
    MenuSniffPMKID,
    MenuWardrive,
    MenuStopScan,
    MenuClear,
    MenuCount,
} MainMenuItem;

// ── AP entry ──────────────────────────────────────────────────
typedef struct {
    char ssid[33];
    char bssid[18];
    int8_t rssi;
    uint8_t channel;
    bool selected;
} APEntry;

// ── App state ─────────────────────────────────────────────────
typedef struct {
    // UART
    FuriHalSerialHandle* serial;
    char rx_buf[RX_BUF_SIZE];
    uint16_t rx_idx;
    FuriMutex* mutex;

    // Output display
    char output[OUTPUT_SIZE];
    uint16_t output_len;

    // AP list
    APEntry aps[MAX_APS];
    uint8_t ap_count;
    uint8_t selected_ap;

    // State
    bool scanning;
    bool running;
    MarauderScene current_scene;

    // GUI
    ViewDispatcher* view_dispatcher;
    SceneManager* scene_manager;
    Submenu* submenu;
    TextBox* text_box;
    Popup* popup;

    NotificationApp* notifications;
} MarauderApp;

// ── Forward declarations ───────────────────────────────────────
static void marauder_send(MarauderApp* app, const char* cmd);
static void marauder_parse_ap_line(MarauderApp* app, const char* line);
static void marauder_update_output(MarauderApp* app, const char* line);

// ── UART RX callback ──────────────────────────────────────────
static void uart_rx_callback(FuriHalSerialHandle* handle,
                              FuriHalSerialRxEvent event, void* ctx) {
    MarauderApp* app = (MarauderApp*)ctx;
    if(event != FuriHalSerialRxEventData) return;

    uint8_t byte = furi_hal_serial_rx(handle);

    furi_mutex_acquire(app->mutex, FuriWaitForever);

    if(byte == '\n' || byte == '\r') {
        if(app->rx_idx > 0) {
            app->rx_buf[app->rx_idx] = '\0';
            // Parse AP entries
            if(strstr(app->rx_buf, "BSSID") || strstr(app->rx_buf, ":")) {
                marauder_parse_ap_line(app, app->rx_buf);
            }
            marauder_update_output(app, app->rx_buf);
            app->rx_idx = 0;
        }
    } else if(app->rx_idx < RX_BUF_SIZE - 1) {
        app->rx_buf[app->rx_idx++] = (char)byte;
    }

    furi_mutex_release(app->mutex);
}

// ── Send command to Marauder ──────────────────────────────────
static void marauder_send(MarauderApp* app, const char* cmd) {
    size_t len = strlen(cmd);
    furi_hal_serial_tx(app->serial, (const uint8_t*)cmd, len);
    furi_hal_serial_tx(app->serial, (const uint8_t*)"\n", 1);
    // Echo to output
    marauder_update_output(app, cmd);
}

// ── Parse AP scan result line ─────────────────────────────────
// Marauder output format: "AP: <ssid> | <bssid> | CH<ch> | <rssi>"
static void marauder_parse_ap_line(MarauderApp* app, const char* line) {
    if(app->ap_count >= MAX_APS) return;

    // Look for typical Marauder AP line patterns
    // Example: "1: MySSID (AA:BB:CC:DD:EE:FF) Ch:6 Rssi:-72"
    const char* ssid_start = strchr(line, ' ');
    if(!ssid_start) return;

    APEntry* ap = &app->aps[app->ap_count];
    memset(ap, 0, sizeof(APEntry));

    // Try to extract SSID (between first space and '(')
    const char* paren = strchr(line, '(');
    if(paren && ssid_start < paren) {
        size_t ssid_len = (size_t)(paren - ssid_start - 1);
        if(ssid_len > 0 && ssid_len < sizeof(ap->ssid)) {
            strncpy(ap->ssid, ssid_start + 1, ssid_len);
            ap->ssid[ssid_len] = '\0';
        }
    }

    // Extract BSSID (after '(')
    if(paren) {
        const char* paren_end = strchr(paren, ')');
        if(paren_end) {
            size_t blen = (size_t)(paren_end - paren - 1);
            if(blen > 0 && blen < sizeof(ap->bssid)) {
                strncpy(ap->bssid, paren + 1, blen);
                ap->bssid[blen] = '\0';
            }
        }
    }

    // Extract channel
    const char* ch_ptr = strstr(line, "Ch:");
    if(ch_ptr) ap->channel = (uint8_t)atoi(ch_ptr + 3);

    // Extract RSSI
    const char* rssi_ptr = strstr(line, "Rssi:");
    if(rssi_ptr) ap->rssi = (int8_t)atoi(rssi_ptr + 5);

    if(ap->ssid[0] != '\0' || ap->bssid[0] != '\0') {
        app->ap_count++;
    }
}

// ── Append to output text ─────────────────────────────────────
static void marauder_update_output(MarauderApp* app, const char* line) {
    size_t line_len = strlen(line);
    if(app->output_len + line_len + 2 >= OUTPUT_SIZE) {
        // Scroll: drop first half
        uint16_t half = OUTPUT_SIZE / 2;
        memmove(app->output, app->output + half, OUTPUT_SIZE - half);
        app->output_len = OUTPUT_SIZE - half - 1;
    }
    strncat(app->output + app->output_len, line, OUTPUT_SIZE - app->output_len - 2);
    app->output_len += line_len;
    app->output[app->output_len++] = '\n';
    app->output[app->output_len]   = '\0';
}

// ── Main menu callback ────────────────────────────────────────
static void main_menu_callback(void* ctx, uint32_t index) {
    MarauderApp* app = (MarauderApp*)ctx;

    switch(index) {
    case MenuWiFiScan:
        app->ap_count  = 0;
        app->scanning  = true;
        marauder_send(app, "scanap");
        notification_message(app->notifications, &sequence_blink_blue_10);
        break;

    case MenuDeauth:
        if(app->ap_count > 0) {
            char cmd[MAX_CMD_LEN];
            // Select the currently highlighted AP
            snprintf(cmd, sizeof(cmd), "select ap %d", app->selected_ap);
            marauder_send(app, cmd);
            furi_delay_ms(200);
            marauder_send(app, "deauth");
            notification_message(app->notifications, &sequence_blink_red_100);
        } else {
            marauder_update_output(app, "[!] Run WiFi Scan first");
        }
        break;

    case MenuBTScan:
        app->scanning = true;
        marauder_send(app, "scanbt");
        notification_message(app->notifications, &sequence_blink_blue_10);
        break;

    case MenuSniffDeauth:
        marauder_send(app, "sniffdeauth");
        app->scanning = true;
        break;

    case MenuSniffPMKID:
        marauder_send(app, "sniffpmkid");
        app->scanning = true;
        break;

    case MenuWardrive:
        marauder_send(app, "wardrive");
        app->scanning = true;
        break;

    case MenuStopScan:
        marauder_send(app, "stopscan");
        app->scanning = false;
        notification_message(app->notifications, &sequence_reset_blue);
        break;

    case MenuClear:
        marauder_send(app, "clearap");
        app->ap_count = 0;
        memset(app->output, 0, OUTPUT_SIZE);
        app->output_len = 0;
        break;

    default:
        break;
    }
}

// ── Draw callback for custom AP list view ─────────────────────
static void draw_callback(Canvas* canvas, void* ctx) {
    MarauderApp* app = (MarauderApp*)ctx;
    furi_mutex_acquire(app->mutex, FuriWaitForever);

    canvas_clear(canvas);
    canvas_set_font(canvas, FontPrimary);
    canvas_draw_str(canvas, 2, 10, "Marauder");

    if(app->scanning) {
        canvas_draw_str(canvas, 80, 10, "[SCAN]");
    }

    canvas_set_font(canvas, FontSecondary);
    char info[32];
    snprintf(info, sizeof(info), "APs: %d", app->ap_count);
    canvas_draw_str(canvas, 2, 22, info);

    // Show last 4 APs
    int y = 34;
    int start = (int)app->ap_count - 4;
    if(start < 0) start = 0;
    for(int i = start; i < (int)app->ap_count && y < 62; i++) {
        char line[42];
        snprintf(line, sizeof(line), "%d: %.18s [%d]",
                 i, app->aps[i].ssid[0] ? app->aps[i].ssid : "Hidden",
                 app->aps[i].rssi);
        if(i == (int)app->selected_ap) {
            canvas_draw_box(canvas, 0, y - 8, 128, 10);
            canvas_invert_color(canvas);
        }
        canvas_draw_str(canvas, 2, y, line);
        if(i == (int)app->selected_ap) {
            canvas_invert_color(canvas);
        }
        y += 10;
    }

    furi_mutex_release(app->mutex);
}

static void input_callback(InputEvent* ev, void* ctx) {
    FuriMessageQueue* q = ctx;
    furi_message_queue_put(q, ev, FuriWaitForever);
}

// ── Main entry ────────────────────────────────────────────────
int32_t marauder_companion_app(void* p) {
    UNUSED(p);

    MarauderApp* app = malloc(sizeof(MarauderApp));
    memset(app, 0, sizeof(MarauderApp));
    app->running  = true;
    app->mutex    = furi_mutex_alloc(FuriMutexTypeNormal);

    // Init UART
    app->serial = furi_hal_serial_control_acquire(FuriHalSerialIdUsart);
    furi_hal_serial_init(app->serial, UART_BAUD);
    furi_hal_serial_async_rx_start(app->serial, uart_rx_callback, app, false);

    // Probe Marauder
    furi_delay_ms(300);
    marauder_send(app, "help");

    FuriMessageQueue* event_queue = furi_message_queue_alloc(8, sizeof(InputEvent));

    ViewPort* vp = view_port_alloc();
    view_port_draw_callback_set(vp, draw_callback, app);
    view_port_input_callback_set(vp, input_callback, event_queue);

    Gui* gui = furi_record_open(RECORD_GUI);
    gui_add_view_port(gui, vp, GuiLayerFullscreen);

    app->notifications = furi_record_open(RECORD_NOTIFICATION);

    InputEvent event;
    while(app->running) {
        if(furi_message_queue_get(event_queue, &event, 50) == FuriStatusOk) {
            if(event.type == InputTypePress || event.type == InputTypeRepeat) {
                switch(event.key) {
                case InputKeyBack:
                    if(app->scanning) {
                        marauder_send(app, "stopscan");
                        app->scanning = false;
                    } else {
                        app->running = false;
                    }
                    break;
                case InputKeyOk:
                    // Quick: scan APs
                    app->ap_count = 0;
                    app->scanning = true;
                    marauder_send(app, "scanap");
                    break;
                case InputKeyUp:
                    if(app->selected_ap > 0) app->selected_ap--;
                    break;
                case InputKeyDown:
                    if(app->selected_ap < app->ap_count - 1) app->selected_ap++;
                    break;
                case InputKeyRight:
                    // Deauth selected AP
                    if(app->ap_count > 0) {
                        char cmd[MAX_CMD_LEN];
                        snprintf(cmd, sizeof(cmd), "select ap %d", app->selected_ap);
                        marauder_send(app, cmd);
                        furi_delay_ms(100);
                        marauder_send(app, "deauth");
                        notification_message(app->notifications, &sequence_blink_red_100);
                    }
                    break;
                case InputKeyLeft:
                    // Stop scan
                    marauder_send(app, "stopscan");
                    app->scanning = false;
                    break;
                default:
                    break;
                }
            }
        }
        view_port_update(vp);
    }

    // Cleanup
    marauder_send(app, "stopscan");
    furi_hal_serial_async_rx_stop(app->serial);
    furi_hal_serial_deinit(app->serial);
    furi_hal_serial_control_release(app->serial);

    gui_remove_view_port(gui, vp);
    view_port_free(vp);
    furi_message_queue_free(event_queue);
    furi_record_close(RECORD_GUI);
    furi_record_close(RECORD_NOTIFICATION);
    furi_mutex_free(app->mutex);
    free(app);

    return 0;
}
